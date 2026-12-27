from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import os
import subprocess
import sys
import urllib.request
import shutil

from prefect import flow, task, get_run_logger

from .config import settings
from .jobs import append_log, update_job
from . import llamacpp_omni


def _log(job_id: str, msg: str) -> None:
    append_log(job_id, msg)
    try:
        get_run_logger().info(msg)
    except Exception:
        pass


def _run_cmd(cmd: list[str], job_id: str, cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    _log(job_id, f"$ {' '.join(cmd)}")
    p = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if p.stdout:
        append_log(job_id, "[stdout]\n" + p.stdout[-8000:])
    if p.stderr:
        append_log(job_id, "[stderr]\n" + p.stderr[-8000:])
    if p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(cmd)}\n{(p.stderr or p.stdout)[-2000:]}")
    return p


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _normalize_lang(lang: str | None) -> str:
    if not lang:
        return "auto"
    v = lang.strip().lower()
    if v in ("", "und", "unknown", "auto"):
        return "auto"
    mapping = {
        "eng": "en", "en": "en",
        "zho": "zh", "chi": "zh", "zh": "zh", "zh-cn": "zh", "zh-tw": "zh",
        "jpn": "ja", "ja": "ja",
        "kor": "ko", "ko": "ko",
        "fra": "fr", "fre": "fr", "fr": "fr",
        "deu": "de", "ger": "de", "de": "de",
        "spa": "es", "es": "es",
        "rus": "ru", "ru": "ru",
    }
    return mapping.get(v, v)


def _target_lang_for(source_lang: str) -> str:
    if source_lang.startswith("zh"):
        return "en"
    # For auto/unknown, default to zh subtitles (common case in this project)
    if source_lang == "auto":
        return "zh"
    return "zh"


@task(name="p05-resolve-and-download", retries=1, retry_delay_seconds=5)
def resolve_and_download(video_path: str, job_dir: Path, job_id: str) -> dict[str, Any]:
    _log(job_id, "Stage: resolve/download")
    update_job(job_id, status="running", stage="resolve_download")
    script = settings.download_script
    if not script.exists():
        raise FileNotFoundError(f"download_video.py not found: {script}")
    cmd = [settings.python_exe, str(script), video_path]
    p = _run_cmd(cmd, job_id)
    # download_video.py prints JSON on last line
    line = (p.stdout or "").strip().splitlines()[-1]
    data = json.loads(line)
    if not data.get("ok"):
        raise RuntimeError(f"download/resolve failed: {data}")
    local_video = Path(data["local_video_path"])
    if not local_video.exists():
        raise FileNotFoundError(f"Local video not found after download: {local_video}")
    data["source_lang"] = _normalize_lang(data.get("detected_lang"))
    data["target_lang"] = _target_lang_for(data["source_lang"])
    _write_json(job_dir / "source.json", data)
    _log(job_id, f"Resolved video: type={data.get('video_type')} local={local_video} source_lang={data['source_lang']} target_lang={data['target_lang']}")
    return data


@task(name="p05-extract-audio")
def extract_audio(local_video: Path, job_dir: Path, job_id: str) -> Path:
    _log(job_id, "Stage: extract audio")
    update_job(job_id, status="running", stage="extract_audio")
    audio_path = job_dir / "audio.wav"
    cmd = [
        "ffmpeg", "-y", "-i", str(local_video),
        "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        str(audio_path),
    ]
    _run_cmd(cmd, job_id)
    if not audio_path.exists() or audio_path.stat().st_size == 0:
        raise RuntimeError("audio.wav was not created")
    _log(job_id, f"Audio extracted: {audio_path} ({audio_path.stat().st_size} bytes)")
    return audio_path


@task(name="p05-transcribe")
def transcribe(audio_path: Path, job_dir: Path, source_lang: str, job_id: str, engine: str | None = None) -> Path:
    """Perception layer: audio -> segments.json. Engine is pluggable via settings.

    - llamacpp (default): MiniCPM-o full-omni HTTP service (same service does
      transcription and translation, no PyTorch subprocess).
    - omni: MiniCPM-o audio-only time-window transcription via GPU venv (fallback).
    - whisper: legacy faster-whisper script (kept as fallback, not in main chain).
    """
    engine = (engine or settings.transcribe_engine or "llamacpp").strip().lower()
    out_path = job_dir / "segments.json"
    if engine == "llamacpp":
        _log(job_id, f"Stage: llamacpp omni audio transcribe (window={settings.omni_window}s, {settings.llamacpp_base_url})")
        update_job(job_id, status="running", stage="llamacpp_transcribe")
        _ensure_llamacpp_service(job_id)
        llamacpp_omni.transcribe_audio(
            audio_path, out_path, settings.omni_window, job_id,
            log=lambda msg: _log(job_id, msg))
        if not out_path.exists():
            raise RuntimeError("segments.json not created by llamacpp_omni")
        data = _read_json(out_path)
        segs = data.get("segments", [])
        detected = data.get("language") or source_lang or "auto"
        norm = _normalize_lang(detected)
        if source_lang in (None, "", "auto", "und") and norm != "auto":
            data["_detected_language_normalized"] = norm
            _write_json(out_path, data)
        _log(job_id, f"Transcribed segments: {len(segs)} (lang={detected}, engine={engine})")
        if len(segs) == 0:
            raise RuntimeError(f"{engine} produced 0 segments")
        return out_path
    elif engine == "omni":
        _log(job_id, f"Stage: omni audio transcribe (window={settings.omni_window}s, audio-only)")
        update_job(job_id, status="running", stage="omni_transcribe")
        script = settings.omni_script
        if not script.exists():
            raise FileNotFoundError(f"omni_transcribe.py not found: {script}")
        cmd = [
            settings.omni_python, str(script),
            "--audio", str(audio_path), "--out", str(out_path),
            "--window", str(settings.omni_window), "--model", str(settings.omni_model),
        ]
    elif engine == "whisper":
        _log(job_id, "Stage: whisper transcribe")
        update_job(job_id, status="running", stage="whisper_transcribe")
        script = settings.whisper_script
        if not script.exists():
            raise FileNotFoundError(f"whisper_transcribe.py not found: {script}")
        whisper_lang = "auto" if (not source_lang or source_lang == "auto" or source_lang == "und") else source_lang
        cmd = [settings.python_exe, str(script), "--audio", str(audio_path), "--out", str(out_path), "--lang", whisper_lang]
    else:
        raise RuntimeError(f"Unknown transcribe engine: {engine} (expected 'llamacpp', 'omni' or 'whisper')")
    _run_cmd(cmd, job_id)
    if not out_path.exists():
        raise RuntimeError("segments.json not created")
    data = _read_json(out_path)
    segs = data.get("segments", [])
    detected = data.get("language") or source_lang or "auto"
    # If source was auto, adopt engine-detected language for translation direction
    if source_lang in (None, "", "auto", "und"):
        norm = _normalize_lang(detected)
        # but keep auto only if detection missing
        if norm != "auto":
            # write back into a sidecar for pipeline to read via return? handled by caller
            data["_detected_language_normalized"] = norm
            _write_json(out_path, data)
    _log(job_id, f"Transcribed segments: {len(segs)} (lang={detected}, engine={engine})")
    if len(segs) == 0:
        raise RuntimeError(f"{engine} produced 0 segments")
    return out_path


@task(name="p05-preprocess-segments")
def preprocess_segments(segments_path: Path, job_dir: Path, job_id: str) -> Path:
    _log(job_id, "Stage: preprocess segments")
    update_job(job_id, status="running", stage="preprocess_segments")
    script = settings.preprocess_script
    if not script.exists():
        raise FileNotFoundError(f"preprocess_segments.py not found: {script}")
    out_path = job_dir / "batches.json"
    cmd = [
        settings.python_exe, str(script),
        "--input", str(segments_path),
        "--batch-size", str(settings.batch_size),
        "--out", str(out_path),
    ]
    _run_cmd(cmd, job_id)
    data = _read_json(out_path)
    _log(job_id, f"Batches prepared: {data.get('total_batches')} (segments={data.get('total_segments')})")
    return out_path


def _ensure_service(job_id: str, health_url: str, start_script: Path, label: str) -> None:
    """Ensure a local llama.cpp service is healthy; else auto-start via its
    production start script so one command stays one command."""
    try:
        with urllib.request.urlopen(health_url, timeout=3) as resp:
            if resp.status == 200:
                _log(job_id, f"{label} already healthy at {health_url}")
                return
    except Exception:
        pass
    _log(job_id, f"{label} not healthy; auto-starting via {start_script.name}")
    if not start_script.exists():
        raise RuntimeError(f"{label} is down and start script not found: {start_script}")
    _run_cmd(["powershell", "-ExecutionPolicy", "Bypass", "-File", str(start_script)], job_id)
    try:
        with urllib.request.urlopen(health_url, timeout=5) as resp:
            if resp.status != 200:
                raise RuntimeError(f"{label} health check failed after start: {health_url}")
    except Exception as e:
        if isinstance(e, RuntimeError):
            raise
        raise RuntimeError(f"{label} still unreachable after auto-start: {e}") from e
    _log(job_id, f"{label} healthy")


def _ensure_llamacpp_service(job_id: str) -> None:
    _ensure_service(job_id, settings.llamacpp_health_url,
                    settings.llamacpp_start_script, "llamacpp full-omni service")


def _ensure_llama_server(job_id: str) -> None:
    """Legacy translation service (:8080), used only by the whisper fallback path."""
    health_url = settings.llama_url.split("/v1/chat/completions")[0] + "/health"
    _ensure_service(job_id, health_url, settings.llama_start_script, "llama.cpp (:8080)")


def _translate_batch_llama(lines: list[str], source_lang: str, target_lang: str) -> list[str]:
    src_name = {"en": "English", "zh": "Chinese", "ja": "Japanese", "ko": "Korean"}.get(source_lang, source_lang)
    tgt_name = {"en": "English", "zh": "Simplified Chinese", "ja": "Japanese", "ko": "Korean"}.get(target_lang, target_lang)
    numbered = "\n".join(f"{i+1}. {line}" for i, line in enumerate(lines))
    system = (
        f"You are a subtitle translator. Translate each numbered line from {src_name} to {tgt_name}. "
        "Return ONLY the translated lines in the same numbered format. Keep line count identical. "
        "No explanations, no markdown."
    )
    user = f"Translate these subtitle lines:\n{numbered}"
    payload = {
        "model": "local",
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
        "max_tokens": 2048,
        "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        settings.llama_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        body = json.loads(resp.read().decode("utf-8", errors="replace"))
    content = (((body.get("choices") or [{}])[0]).get("message") or {}).get("content", "")
    # Parse numbered lines; fallback to raw lines
    out: list[str] = []
    for raw in str(content).splitlines():
        s = raw.strip()
        if not s:
            continue
        # strip leading "1. " / "1) "
        import re
        m = re.match(r"^\s*\d+[\.)]\s*(.*)$", s)
        out.append((m.group(1) if m else s).strip())
    # If model returned fewer/more lines, pad/trim
    if len(out) < len(lines):
        out.extend(lines[len(out):])
    if len(out) > len(lines):
        out = out[:len(lines)]
    return out


@task(name="p05-translate-batches", retries=1, retry_delay_seconds=5)
def translate_batches(batches_path: Path, job_dir: Path, source_lang: str, target_lang: str, job_id: str, engine: str | None = None) -> Path:
    engine = (engine or settings.transcribe_engine or "llamacpp").strip().lower()
    out_path = job_dir / "translated.json"
    if engine == "llamacpp":
        _log(job_id, f"Stage: translate batches ({source_lang} -> {target_lang}) via llamacpp omni service")
        update_job(job_id, status="running", stage="translate_batches")
        _ensure_llamacpp_service(job_id)
        llamacpp_omni.translate_batches(
            batches_path, out_path, source_lang, target_lang, job_id,
            log=lambda msg: _log(job_id, msg))
        if not out_path.exists():
            raise RuntimeError("translated.json not created by llamacpp_omni")
        _log(job_id, "Translation complete (llamacpp omni)")
        return out_path
    if engine == "omni":
        # Same omni model does language too: no external llama.cpp dependency.
        _log(job_id, f"Stage: translate batches ({source_lang} -> {target_lang}) via omni model")
        update_job(job_id, status="running", stage="translate_batches")
        script = settings.omni_translate_script
        if not script.exists():
            raise FileNotFoundError(f"omni_translate.py not found: {script}")
        out_path = job_dir / "translated.json"
        cmd = [
            settings.omni_python, str(script),
            "--batches", str(batches_path), "--out", str(out_path),
            "--source-lang", source_lang, "--target-lang", target_lang,
            "--model", str(settings.omni_model),
        ]
        _run_cmd(cmd, job_id)
        if not out_path.exists():
            raise RuntimeError("translated.json not created by omni_translate")
        _log(job_id, "Translation complete (omni)")
        return out_path
    _log(job_id, f"Stage: translate batches ({source_lang} -> {target_lang}) via llama.cpp")
    update_job(job_id, status="running", stage="translate_batches")
    _ensure_llama_server(job_id)
    batches = _read_json(batches_path)
    items = batches.get("batches", [])
    results = []
    for batch in items:
        bid = batch.get("batch_id")
        lines = [s.get("text", "") for s in batch.get("segments", [])]
        _log(job_id, f"Translating batch {bid}/{len(items)} ({len(lines)} lines)")
        translated = _translate_batch_llama(lines, source_lang, target_lang)
        results.append({
            "batch_id": bid,
            "source_lines": lines,
            "translated_lines": translated,
            "segments": [
                {
                    **seg,
                    "source_text": seg.get("text", ""),
                    "text_zh": translated[i] if i < len(translated) else seg.get("text", ""),
                }
                for i, seg in enumerate(batch.get("segments", []))
            ],
        })
        _write_json(job_dir / "translated.partial.json", {"results": results, "source_lang": source_lang, "target_lang": target_lang})

    out_path = job_dir / "translated.json"
    _write_json(out_path, {"results": results, "source_lang": source_lang, "target_lang": target_lang, "batch_count": len(results)})
    _log(job_id, f"Translation complete: {len(results)} batches")
    return out_path


def _fmt_srt_time(seconds: float) -> str:
    ms_total = int(round(float(seconds) * 1000))
    h, rem = divmod(ms_total, 3600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


@task(name="p05-assemble-srt")
def assemble_srt(translated_path: Path, job_dir: Path, job_id: str) -> Path:
    _log(job_id, "Stage: assemble SRT")
    update_job(job_id, status="running", stage="assemble_srt")
    data = _read_json(translated_path)
    entries = []
    idx = 1
    for batch in data.get("results", []):
        for seg in batch.get("segments", []):
            text = (seg.get("text_zh") or seg.get("source_text") or "").strip()
            if not text:
                continue
            start = float(seg.get("start", 0.0))
            end = float(seg.get("end", start + 1.0))
            if end <= start:
                end = start + 0.5
            entries.append(f"{idx}\n{_fmt_srt_time(start)} --> {_fmt_srt_time(end)}\n{text}\n")
            idx += 1
    if not entries:
        raise RuntimeError("No subtitle entries to write")
    out_path = job_dir / "subtitles_zh.srt"
    out_path.write_text("\n".join(entries) + "\n", encoding="utf-8")
    _log(job_id, f"SRT assembled: {out_path} ({len(entries)} cues)")
    return out_path


@task(name="p05-burn-hardsub")
def burn_hardsub(local_video: Path, srt_path: Path, job_dir: Path, job_id: str) -> Path:
    _log(job_id, "Stage: burn hardsub")
    update_job(job_id, status="running", stage="burn_hardsub")
    script = settings.burn_script
    if not script.exists():
        raise FileNotFoundError(f"burn_hardsub.py not found: {script}")
    out_name = f"{local_video.stem}_zh_hardsub.mp4"
    out_path = job_dir / out_name
    cmd = [settings.python_exe, str(script), "--video", str(local_video), "--srt", str(srt_path), "--out", str(out_path)]
    _run_cmd(cmd, job_id)
    if not out_path.exists():
        raise RuntimeError("Hardsub output not created")
    _log(job_id, f"Hardsub created: {out_path} ({out_path.stat().st_size} bytes)")
    return out_path


def _export_to_output_dir(job_dir: Path, output_dir: Path, artifacts: dict[str, str], job_id: str) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    exported: dict[str, str] = {}
    for key, value in artifacts.items():
        p = Path(value)
        if p.exists() and p.is_file():
            dest = output_dir / p.name
            shutil.copy2(p, dest)
            exported[key] = str(dest)
        else:
            exported[key] = value
    # also copy main deliverables to stable names for convenience
    srt = Path(artifacts["srt_path"])
    video = Path(artifacts["hardsub_path"])
    if srt.exists():
        stable_srt = output_dir / "subtitles_zh.srt"
        shutil.copy2(srt, stable_srt)
        exported["stable_srt_path"] = str(stable_srt)
    if video.exists():
        stable_mp4 = output_dir / "p05_latest_zh_hardsub.mp4"
        shutil.copy2(video, stable_mp4)
        exported["stable_hardsub_path"] = str(stable_mp4)
    _log(job_id, f"Exported artifacts to {output_dir}")
    return exported


@flow(name="p05-subtitle-hardsub-pipeline", log_prints=True)
def p05_pipeline(video_path: str, output_dir: str, job_id: str, job_work_dir: str | None = None, transcribe_engine: str | None = None) -> dict[str, Any]:
    work_dir = Path(job_work_dir) if job_work_dir else (settings.jobs_dir / job_id)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    update_job(job_id, status="running", stage="starting", error=None)
    _log(job_id, f"Pipeline start. job_id={job_id}")
    _log(job_id, f"Input: {video_path}")
    _log(job_id, f"Output dir: {out_dir}")
    _log(job_id, f"Transcribe engine: {transcribe_engine or settings.transcribe_engine}")

    src = resolve_and_download(video_path, work_dir, job_id)
    local_video = Path(src["local_video_path"])
    source_lang = src.get("source_lang") or "en"
    target_lang = src.get("target_lang") or _target_lang_for(source_lang)

    audio = extract_audio(local_video, work_dir, job_id)
    segments = transcribe(audio, work_dir, source_lang, job_id, engine=transcribe_engine)

    # Prefer the language the transcribe engine actually detected over ffprobe metadata.
    seg_data = _read_json(segments)
    detected_lang = (
        seg_data.get("_detected_language_normalized")
        or seg_data.get("language")
        or seg_data.get("detected_language")
    )
    if detected_lang:
        detected_norm = _normalize_lang(str(detected_lang))
        if detected_norm != "auto":
            _log(job_id, f"Using detected language: {detected_norm} (previous: {source_lang})")
            source_lang = detected_norm
            target_lang = _target_lang_for(source_lang)

    batches = preprocess_segments(segments, work_dir, job_id)
    translated = translate_batches(batches, work_dir, source_lang, target_lang, job_id, engine=transcribe_engine)
    srt = assemble_srt(translated, work_dir, job_id)
    hardsub = burn_hardsub(local_video, srt, work_dir, job_id)

    artifacts = {
        "local_video_path": str(local_video),
        "audio_path": str(audio),
        "segments_path": str(segments),
        "batches_path": str(batches),
        "translated_path": str(translated),
        "srt_path": str(srt),
        "hardsub_path": str(hardsub),
        "source_json_path": str(work_dir / "source.json"),
        "job_dir": str(work_dir),
    }
    exported = _export_to_output_dir(work_dir, out_dir, artifacts, job_id)
    result = {
        "job_id": job_id,
        "status": "succeeded",
        "source_lang": source_lang,
        "target_lang": target_lang,
        "artifacts": artifacts,
        "exported": exported,
        "output_dir": str(out_dir),
    }
    _write_json(work_dir / "result.json", result)
    update_job(job_id, status="succeeded", stage="completed", result=result, error=None, finished_at=__import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"))
    _log(job_id, "Pipeline completed successfully")
    _log(job_id, f"SRT: {exported.get('stable_srt_path')}")
    _log(job_id, f"Video: {exported.get('stable_hardsub_path')}")
    return result
