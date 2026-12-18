"""preprocess_segments.py

对 Whisper 转录结果做清洗与分批，输出 batches.json 供 llama.cpp 翻译节点消费。
供 n8n P0-5 工作流 N4 节点调用。

用法:
    python preprocess_segments.py --input <segments.json> --batch-size 20 --out <batches.json>
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def clean_text(text: str) -> str:
    """基础清洗：合并多余空白、去除不可见控制字符。"""
    text = re.sub(r"\s+", " ", text).strip()
    return text


def preprocess(input_path: str, out_path: str, batch_size: int = 20) -> int:
    inp = Path(input_path)
    data = json.loads(inp.read_text(encoding="utf-8"))

    raw_segments = data.get("segments", [])
    # 清洗并保留时间戳
    cleaned = [
        {
            "id": seg["id"],
            "start": seg["start"],
            "end": seg["end"],
            "text": clean_text(seg.get("text", "")),
        }
        for seg in raw_segments
        if clean_text(seg.get("text", ""))  # 丢弃空行
    ]

    # 按 batch_size 分组
    batches = []
    for i in range(0, len(cleaned), batch_size):
        group = cleaned[i : i + batch_size]
        batches.append(
            {
                "batch_id": i // batch_size + 1,
                "line_count": len(group),
                "segments": group,
                "batch_text": "\n".join(seg["text"] for seg in group),
                "original_timestamps": [
                    {"id": seg["id"], "start": seg["start"], "end": seg["end"]}
                    for seg in group
                ],
            }
        )

    result = {
        "source_file": str(inp),
        "total_segments": len(cleaned),
        "batch_size": batch_size,
        "total_batches": len(batches),
        "batches": batches,
    }

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Preprocessed {len(cleaned)} segments into {len(batches)} batches -> {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="字幕分段清洗与分批工具（n8n P0-5 N4 节点）")
    ap.add_argument("--input", required=True, help="输入 segments.json 路径")
    ap.add_argument("--batch-size", type=int, default=20, help="每批行数（默认 20）")
    ap.add_argument("--out", required=True, help="输出 batches.json 路径")
    args = ap.parse_args()
    return preprocess(args.input, args.out, args.batch_size)


if __name__ == "__main__":
    sys.exit(main())
