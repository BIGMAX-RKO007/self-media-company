from __future__ import annotations

from datetime import datetime
from pathlib import Path
import threading
import traceback
import uuid

from .config import settings
from .jobs import append_log, create_job, update_job
from .pipeline import p05_pipeline


def _new_job_id() -> str:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"p05_{ts}_{uuid.uuid4().hex[:8]}"


def launch_job(video_path: str, output_dir: str | None = None, transcribe_engine: str | None = None) -> dict:
    video_path = (video_path or "").strip()
    if not video_path:
        raise ValueError("video_path is required")

    out_dir = str(Path(output_dir).expanduser()) if output_dir else str(settings.default_output_dir)
    job_id = _new_job_id()
    job = create_job(job_id=job_id, video_path=video_path, output_dir=out_dir)

    def _runner() -> None:
        append_log(job_id, "Background worker started")
        update_job(job_id, status="running", stage="starting", started_at=datetime.now().astimezone().isoformat(timespec="seconds"))
        try:
            result = p05_pipeline(
                video_path=video_path,
                output_dir=out_dir,
                job_id=job_id,
                job_work_dir=str(settings.jobs_dir / job_id),
                transcribe_engine=transcribe_engine,
            )
            append_log(job_id, "Background worker finished successfully")
            update_job(job_id, status="succeeded", stage="completed", result=result, error=None, finished_at=datetime.now().astimezone().isoformat(timespec="seconds"))
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            tb = traceback.format_exc()
            append_log(job_id, "ERROR: " + err)
            append_log(job_id, tb)
            update_job(job_id, status="failed", stage="failed", error=err, finished_at=datetime.now().astimezone().isoformat(timespec="seconds"))

    t = threading.Thread(target=_runner, name=f"p05-{job_id}", daemon=True)
    t.start()
    return job


def run_job_sync(video_path: str, output_dir: str | None = None, transcribe_engine: str | None = None) -> dict:
    """CLI helper: run in foreground (still records job)."""
    video_path = (video_path or "").strip()
    if not video_path:
        raise ValueError("video_path is required")
    out_dir = str(Path(output_dir).expanduser()) if output_dir else str(settings.default_output_dir)
    job_id = _new_job_id()
    create_job(job_id=job_id, video_path=video_path, output_dir=out_dir)
    update_job(job_id, status="running", stage="starting", started_at=datetime.now().astimezone().isoformat(timespec="seconds"))
    try:
        result = p05_pipeline(video_path=video_path, output_dir=out_dir, job_id=job_id, job_work_dir=str(settings.jobs_dir / job_id), transcribe_engine=transcribe_engine)
        update_job(job_id, status="succeeded", stage="completed", result=result, error=None, finished_at=datetime.now().astimezone().isoformat(timespec="seconds"))
        return {"job_id": job_id, "status": "succeeded", "result": result}
    except Exception as e:
        err = f"{type(e).__name__}: {e}"
        append_log(job_id, traceback.format_exc())
        update_job(job_id, status="failed", stage="failed", error=err, finished_at=datetime.now().astimezone().isoformat(timespec="seconds"))
        raise
