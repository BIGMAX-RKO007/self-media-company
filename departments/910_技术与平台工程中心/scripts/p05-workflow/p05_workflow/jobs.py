from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
import json
import threading
from typing import Any

from .config import settings

_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _jobs_root() -> Path:
    settings.jobs_dir.mkdir(parents=True, exist_ok=True)
    return settings.jobs_dir


def job_dir(job_id: str) -> Path:
    p = _jobs_root() / job_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def job_json_path(job_id: str) -> Path:
    return job_dir(job_id) / "job.json"


def log_path(job_id: str) -> Path:
    return job_dir(job_id) / "pipeline.log"


def append_log(job_id: str, message: str) -> None:
    line = f"[{_now()}] {message}\n"
    p = log_path(job_id)
    with _lock:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(line)


def write_job(job: dict[str, Any]) -> dict[str, Any]:
    job.setdefault("updated_at", _now())
    p = job_json_path(job["job_id"])
    tmp = p.with_suffix(".json.tmp")
    with _lock:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(p)
    return job


def read_job(job_id: str) -> dict[str, Any] | None:
    p = job_json_path(job_id)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def list_jobs(limit: int = 20) -> list[dict[str, Any]]:
    root = _jobs_root()
    items: list[dict[str, Any]] = []
    for p in root.glob("*/job.json"):
        try:
            items.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return items[:limit]


def create_job(*, job_id: str, video_path: str, output_dir: str) -> dict[str, Any]:
    now = _now()
    job = {
        "job_id": job_id,
        "video_path": video_path,
        "output_dir": output_dir,
        "status": "queued",
        "stage": "queued",
        "created_at": now,
        "updated_at": now,
        "started_at": None,
        "finished_at": None,
        "error": None,
        "result": None,
    }
    write_job(job)
    append_log(job_id, f"Job created. video_path={video_path}")
    return job


def update_job(job_id: str, **fields: Any) -> dict[str, Any]:
    job = read_job(job_id) or {"job_id": job_id}
    job.update(fields)
    job["updated_at"] = _now()
    return write_job(job)
