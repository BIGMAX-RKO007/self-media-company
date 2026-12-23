"""Omni text translation for P0-5 (language layer).

Runs with the dedicated GPU venv python (same env/model as omni_transcribe.py).
Reads batches.json produced by preprocess_segments.py and writes
translated.json in the exact format the pipeline's assemble-SRT task expects.
This replaces the external llama.cpp (:8080) translation dependency when the
transcribe engine is "omni": one model (MiniCPM-o) does audio + language.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

LANG_NAME = {"en": "English", "zh": "Simplified Chinese", "ja": "Japanese", "ko": "Korean"}


def _parse_numbered(content: str, expected: int) -> list[str]:
    out: list[str] = []
    for raw in str(content).splitlines():
        s = raw.strip()
        if not s:
            continue
        m = re.match(r"^\s*\d+[\.)]\s*(.*)$", s)
        out.append((m.group(1) if m else s).strip())
    return out[:expected]


def main() -> int:
    ap = argparse.ArgumentParser(description="MiniCPM-o batch translation")
    ap.add_argument("--batches", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--source-lang", required=True)
    ap.add_argument("--target-lang", required=True)
    ap.add_argument("--model", default=os.getenv("P05_OMNI_MODEL", r"C:\Users\FX\Models\MiniCPM-o-4_5-GPTQ"))
    args = ap.parse_args()

    import torch
    torch._dynamo.config.disable = True  # no Triton on Windows; eager GPTQ backend
    from transformers import AutoModel, AutoTokenizer, GPTQConfig
    import optimum.gptq.utils as _ogu

    if "llm.model.layers" not in _ogu.BLOCK_PATTERNS:
        _ogu.BLOCK_PATTERNS.insert(0, "llm.model.layers")

    batches_data = json.loads(open(args.batches, encoding="utf-8").read())
    items = batches_data.get("batches", [])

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
        init_audio=False,
        init_tts=False,
    )
    model.eval()
    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)

    src_name = LANG_NAME.get(args.source_lang, args.source_lang)
    tgt_name = LANG_NAME.get(args.target_lang, args.target_lang)
    results = []
    for batch in items:
        lines = [s.get("text", "") for s in batch.get("segments", [])]
        numbered = "\n".join(f"{i+1}. {line}" for i, line in enumerate(lines))
        user = (
            f"Translate each numbered line from {src_name} to {tgt_name}. "
            "Return ONLY the translated lines in the same numbered format. "
            f"Keep line count identical ({len(lines)} lines). No explanations, no markdown.\n\n{numbered}"
        )
        msgs = [{"role": "user", "content": user}]
        res = model.chat(msgs=msgs, tokenizer=tokenizer, max_new_tokens=2048,
                         do_sample=False, num_beams=1)
        translated = _parse_numbered(str(res or ""), len(lines))
        if len(translated) < len(lines):
            translated.extend(lines[len(translated):])
        print(f"[batch {batch.get('batch_id')}] {len(lines)} lines translated", flush=True)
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

    out = {"results": results, "source_lang": args.source_lang,
           "target_lang": args.target_lang, "batch_count": len(results),
           "engine": "minicpm-o-4_5-gptq-text"}
    from pathlib import Path
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {args.out}: {len(results)} batches", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)
