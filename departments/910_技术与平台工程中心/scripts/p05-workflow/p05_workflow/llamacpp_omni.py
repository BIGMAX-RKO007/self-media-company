"""MiniCPM-o 4.5 full-omni HTTP client for P0-5 (llama.cpp CUDA server, port 19080).

Why omni stream for both transcription AND translation:
- Standard /v1/chat/completions does not support audio on the Comni fork (500).
- Mixing standard chat and omni-stream on the same process corrupts KV state
  (server.cpp:3821 assert); switching modes requires a full process restart.
- Therefore every request goes through /v1/stream/* with the verified default
  prompts and use_tts=True. Never toggle use_tts inside one process (the fork
  crashes on TTS reload); pin use_tts=True for the lifetime of the server.

Reference: departments/910_技术与平台工程中心/skills/minicpm-o-llamacpp-deploy/SKILL.md
and 2026-12-24-阶段3全模态实测记录.md.
"""
from __future__ import annotations

import json
import re
import struct
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

from .config import settings

VOICE_CLONE_PROMPT = (
    "<|im_start|>system\nClone the voice in the provided audio prompt.\n<|audio_start|>"
)
ASSISTANT_PROMPT = (
    "<|audio_end|>Please assist users while maintaining this voice style. "
    "Please answer the user's questions seriously and in a high quality. "
    "Please chat with the user in a highly human-like and oral style. "
    "You are a helpful assistant developed by ModelBest: MiniCPM-Omni."
    "<|im_end|>\n<|im_start|>user\n"
)

TRANSCRIBE_INSTRUCTION = (
    "Output ONLY the verbatim transcription of the speech in this audio, "
    "in the original spoken language. Do not translate. No commentary."
)


def _post(path: str, body: dict[str, Any], timeout: int = 240) -> str:
    url = settings.llamacpp_base_url.rstrip("/") + path
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:1000]
        raise RuntimeError(f"llamacpp {path} failed ({e.code}): {detail}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"llamacpp {path} unreachable: {e}") from e


def is_healthy() -> bool:
    try:
        with urllib.request.urlopen(settings.llamacpp_health_url, timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False


def wait_healthy(timeout: int = 150) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if is_healthy():
            return True
        time.sleep(2)
    return False


def _run_ps(script: Path, log) -> None:
    if not script.exists():
        raise RuntimeError(f"Service script not found: {script}")
    proc = subprocess.run(
        ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(script)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    if proc.stdout:
        log(proc.stdout.strip()[-2000:])
    if proc.returncode != 0:
        raise RuntimeError(f"{script.name} failed ({proc.returncode}): {(proc.stderr or proc.stdout)[-1000:]}")


def restart_service(log=print) -> None:
    """Full process restart: required when the fork's omni_init state is exhausted."""
    log("llamacpp full-omni service restart requested (stop + start)")
    try:
        _run_ps(settings.llamacpp_stop_script, log)
    except Exception as e:
        log(f"stop script best-effort: {e}")
    _run_ps(settings.llamacpp_start_script, log)
    if not wait_healthy(150):
        raise RuntimeError("llamacpp service still unhealthy after restart")


def _parse_sse(text: str) -> str:
    pieces: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("data: "):
            continue
        ds = line[6:]
        if ds == "[DONE]":
            break
        try:
            ev = json.loads(ds)
        except ValueError:
            continue
        c = ev.get("content") or ev.get("text") or ""
        if c:
            pieces.append(c)
        if ev.get("stop"):
            break
    content = "".join(pieces)
    # Strip <think>...</think> reasoning blocks if the template emits them.
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    return content


def _parse_numbered(content: str, expected: int) -> list[str]:
    out: list[str] = []
    for raw in str(content).splitlines():
        s = raw.strip()
        if not s:
            continue
        m = re.match(r"^\s*\d+[\.)]\s*(.*)$", s)
        out.append((m.group(1) if m else s).strip())
    return out[:expected]


def _detect_language(texts: list[str]) -> str:
    """Same heuristic as omni_transcribe.py to preserve segments.json contract."""
    kana = hangul = han = latin = 0
    for t in texts:
        for ch in t:
            o = ord(ch)
            if 0x3040 <= o <= 0x30FF:
                kana += 1
            elif 0xAC00 <= o <= 0xD7A3:
                hangul += 1
            elif 0x4E00 <= o <= 0x9FFF:
                han += 1
            elif ch.isascii() and ch.isalpha():
                latin += 1
    if kana > 0:
        return "ja"
    if hangul > 0:
        return "ko"
    if han >= latin and han > 0:
        return "zh"
    return "en"


def _write_silence_wav(path: Path, seconds: float = 1.0, sr: int = 16000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(struct.pack("<h", 0) * int(sr * seconds))
    return path


class OmniClient:
    """One initialized omni session with use_tts=True pinned."""

    def __init__(self, output_dir: Path, log=print):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        body = {
            "media_type": 2,
            "use_tts": True,
            "duplex_mode": False,
            "model_dir": settings.llamacpp_model_dir,
            "tts_bin_dir": str(Path(settings.llamacpp_model_dir) / "tts"),
            "tts_gpu_layers": 100,
            "token2wav_device": "gpu:0",
            "output_dir": str(self.output_dir),
            "voice_clone_prompt": VOICE_CLONE_PROMPT,
            "assistant_prompt": ASSISTANT_PROMPT,
        }
        try:
            _post("/v1/stream/omni_init", body, timeout=240)
        except RuntimeError as e:
            # Repeated omni_init on this fork eventually exhausts TTS state (500 / conn reset).
            # A full process restart is the only reliable recovery (same as Comni worker).
            log(f"omni_init failed ({e}); recovering via full service restart")
            restart_service(log)
            _post("/v1/stream/omni_init", body, timeout=240)

    def new_turn(self) -> None:
        _post("/v1/stream/break", {"reason": "session_config_change"}, timeout=30)
        _post("/v1/stream/update_session_config", {
            "media_type": 2,
            "duplex_mode": False,
            "voice_clone_prompt": VOICE_CLONE_PROMPT,
            "assistant_prompt": ASSISTANT_PROMPT,
        }, timeout=120)

    def run_turn(self, items: list[dict[str, Any]], length_penalty: float = 1.1) -> str:
        """Prefill each item in order (cnt from 0), then decode once."""
        for cnt, item in enumerate(items):
            body = {"audio_path_prefix": "", "img_path_prefix": "", "cnt": cnt}
            body.update(item)
            _post("/v1/stream/prefill", body, timeout=180)
        raw = _post("/v1/stream/decode", {
            "stream": True, "round_idx": 0, "length_penalty": length_penalty,
        }, timeout=300)
        return _parse_sse(raw)


def transcribe_audio(audio_path: Path, out_path: Path, window: float,
                     job_id: str, log=print) -> Path:
    """Slice 16kHz wav into windows and call the omni server; write segments.json."""
    with wave.open(str(audio_path), "rb") as w:
        sr = w.getframerate()
        nch = w.getnchannels()
        sw = w.getsampwidth()
        frames = w.readframes(w.getnframes())
    if sr != 16000 or nch != 1 or sw != 2:
        raise RuntimeError(f"Expected 16kHz mono PCM16 wav, got sr={sr} ch={nch} width={sw}")
    frame_bytes = nch * sw
    total = len(frames) / (frame_bytes * sr)
    win = float(window)

    work = Path(tempfile.mkdtemp(prefix="p05-llamacpp-", dir=str(audio_path.parent)))
    segments: list[dict[str, Any]] = []
    idx = 1
    start = 0.0
    while start < total:
        end = min(start + win, total)
        a = int(start * sr) * frame_bytes
        b = int(end * sr) * frame_bytes
        wav_path = work / f"win_{idx:04d}.wav"
        with wave.open(str(wav_path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(frames[a:b])
        t0 = time.time()
        # Fresh omni_init per window: verified accurate; reusing a turn across
        # windows on this fork corrupts KV state and produces hallucinations.
        client = OmniClient(work / f"tts_out_{idx:04d}", log=log)
        client.new_turn()
        text = client.run_turn([
            {"audio_path_prefix": str(wav_path)},
            {"text": TRANSCRIBE_INSTRUCTION},
        ])
        text = " ".join(str(text or "").split()).strip()
        log(f"[llamacpp window {idx} {start:.1f}-{end:.1f}s {time.time()-t0:.1f}s] {text}")
        if text:
            segments.append({"id": idx, "start": round(start, 3), "end": round(end, 3), "text": text})
        idx += 1
        start = end

    out = {
        "language": _detect_language([s["text"] for s in segments]),
        "language_probability": None,
        "engine": "minicpm-o-4_5-llamacpp-omni",
        "window_sec": win,
        "segments": segments,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"wrote {out_path}: {len(segments)} segments lang={out['language']}")
    return out_path


def translate_batches(batches_path: Path, out_path: Path,
                      source_lang: str, target_lang: str,
                      job_id: str, log=print) -> Path:
    """Translate batches.json through the same omni service; write translated.json."""
    data = json.loads(batches_path.read_text(encoding="utf-8"))
    items = data.get("batches", [])
    work = Path(tempfile.mkdtemp(prefix="p05-llamacpp-tr-", dir=str(batches_path.parent)))
    silence = _write_silence_wav(work / "silence_1s.wav")

    src_name = {"en": "English", "zh": "Simplified Chinese", "ja": "Japanese", "ko": "Korean"}.get(source_lang, source_lang)
    tgt_name = {"en": "English", "zh": "Simplified Chinese", "ja": "Japanese", "ko": "Korean"}.get(target_lang, target_lang)
    results: list[dict[str, Any]] = []
    for batch in items:
        lines = [s.get("text", "") for s in batch.get("segments", [])]
        numbered = "\n".join(f"{i+1}. {line}" for i, line in enumerate(lines))
        instruction = (
            f"Translate each numbered line from {src_name} to {tgt_name}. "
            "Return ONLY the translated lines in the same numbered format. "
            f"Keep line count identical ({len(lines)} lines). No explanations, no markdown.\n\n"
            f"{numbered}"
        )
        client.new_turn()
        content = client.run_turn([
            {"audio_path_prefix": str(silence)},
            {"text": instruction},
        ])
        translated = _parse_numbered(content, len(lines))
        if len(translated) < len(lines):
            translated.extend(lines[len(translated):])
        log(f"[llamacpp batch {batch.get('batch_id')}] {len(lines)} lines translated")
        results.append({
            "batch_id": batch.get("batch_id"),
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

    out = {
        "results": results,
        "source_lang": source_lang,
        "target_lang": target_lang,
        "batch_count": len(results),
        "engine": "minicpm-o-4_5-llamacpp-omni",
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"wrote {out_path}: {len(results)} batches")
    return out_path
