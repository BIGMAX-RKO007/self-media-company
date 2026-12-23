"""Omni audio-window transcription for P0-5.

Runs with the dedicated GPU venv python (torch/transformers/gptqmodel),
NOT the pipeline python. The Prefect transcribe task shells out to this
script, so the whole job stays one command: run_p05 --url ...

Design (perception layer, audio-only):
- Input is audio only (16kHz wav from the extract-audio stage). No video frames.
- Audio is sliced into fixed time windows; window boundaries serve as
  segment timestamps (the omni chat API returns plain text, no timestamps).
- One chat call per window: verbatim transcription in the original spoken
  language, no translation, no commentary.
- Output matches the Whisper segments.json contract consumed downstream:
  {"language": ..., "segments": [{"id", "start", "end", "text"}, ...]}
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _detect_language(texts: list[str]) -> str:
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


def main() -> int:
    ap = argparse.ArgumentParser(description="MiniCPM-o audio-window transcription")
    ap.add_argument("--audio", required=True, help="16kHz mono wav file")
    ap.add_argument("--out", required=True, help="output segments.json path")
    ap.add_argument("--window", type=float, default=10.0, help="window seconds (default 10)")
    ap.add_argument("--model", default=os.getenv("P05_OMNI_MODEL", r"C:\Users\FX\Models\MiniCPM-o-4_5-GPTQ"))
    ap.add_argument("--max-new-tokens", type=int, default=256)
    args = ap.parse_args()

    import torch
    # Windows has no Triton: gptqmodel's torch backend must run eager,
    # otherwise torch.compile in its dequantize path fails (TritonMissing).
    torch._dynamo.config.disable = True
    from transformers import AutoModel, AutoTokenizer, GPTQConfig
    import optimum.gptq.utils as _ogu
    import soundfile as sf

    # optimum 1.25 doesn't know MiniCPM-o's "llm.model.layers" block prefix.
    if "llm.model.layers" not in _ogu.BLOCK_PATTERNS:
        _ogu.BLOCK_PATTERNS.insert(0, "llm.model.layers")

    data, sr = sf.read(args.audio)
    if data.ndim > 1:
        data = data[:, 0]
    total = len(data) / sr
    win = float(args.window)

    quant_cfg = GPTQConfig(bits=4, group_size=128, desc_act=False, sym=True,
                           block_name_to_quantize="llm.model.layers")
    model = AutoModel.from_pretrained(
        args.model,
        trust_remote_code=True,
        attn_implementation="sdpa",
        torch_dtype=torch.bfloat16,
        device_map="auto",
        quantization_config=quant_cfg,
        init_vision=False,
        init_audio=True,
        init_tts=False,
    )
    model.eval()
    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)

    prompt = ("Output ONLY the verbatim transcription of the speech in this audio, "
              "in the original spoken language, line by line. Do not translate. "
              "If there is no speech, output nothing.")

    import tempfile
    from pathlib import Path
    tmpdir = Path(tempfile.mkdtemp(prefix="p05-omni-win-"))
    segments: list[dict] = []
    start = 0.0
    idx = 1
    while start < total:
        end = min(start + win, total)
        seg_audio = data[int(start * sr):int(end * sr)]
        wav_path = tmpdir / f"win_{idx:04d}.wav"
        sf.write(str(wav_path), seg_audio, sr)
        t0 = time.time()
        try:
            msgs = [{"role": "user", "content": [
                {"type": "audio_url", "audio_url": {"url": str(wav_path)}},
                {"type": "text", "text": prompt},
            ]}]
            res = model.chat(msgs=msgs, tokenizer=tokenizer,
                             max_new_tokens=args.max_new_tokens,
                             do_sample=False, num_beams=1)
            text = " ".join(str(res or "").split()).strip()
        except Exception:
            traceback.print_exc()
            text = ""
        print(f"[window {idx} {start:.1f}-{end:.1f}s {time.time()-t0:.1f}s] {text}", flush=True)
        if text:
            segments.append({"id": idx, "start": round(start, 3), "end": round(end, 3), "text": text})
        idx += 1
        start = end

    out = {
        "language": _detect_language([s["text"] for s in segments]),
        "language_probability": None,
        "engine": "minicpm-o-4_5-gptq-audio-windows",
        "window_sec": win,
        "segments": segments,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {args.out}: {len(segments)} segments lang={out['language']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
