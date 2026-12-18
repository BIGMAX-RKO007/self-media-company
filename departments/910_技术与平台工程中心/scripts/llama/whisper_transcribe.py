"""whisper_transcribe.py

使用 faster-whisper 对输入音频进行语音识别，输出带时间戳的分段 JSON。
供 n8n P0-5 工作流 N3 节点调用。

用法:
    python whisper_transcribe.py --audio <input.wav|mp3> --out <output.json> --lang <en|zh|auto>
"""

import argparse
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

try:
    from faster_whisper import WhisperModel
except ImportError as exc:
    print("ERROR: faster-whisper 未安装，请先 pip install faster-whisper", file=sys.stderr)
    sys.exit(1)


def transcribe(audio_path: str, out_path: str, lang: str = "auto") -> int:
    model_size = "small"  # CPU ECO 档，平衡速度与准确率
    compute_type = "int8"  # CPU 推理，低资源占用

    print(f"Loading faster-whisper model: {model_size} ({compute_type}) ...")
    model = WhisperModel(model_size, device="cpu", compute_type=compute_type)

    lang_opt = None if lang == "auto" else lang
    print(f"Transcribing: {audio_path} (lang={lang or 'auto'}) ...")
    segments, info = model.transcribe(audio_path, language=lang_opt, beam_size=5, vad_filter=True)

    result = {
        "audio_path": str(audio_path),
        "language": info.language,
        "language_probability": round(info.language_probability, 4),
        "duration": round(info.duration, 3),
        "segments": [
            {
                "id": i,
                "start": round(seg.start, 3),
                "end": round(seg.end, 3),
                "text": seg.text.strip(),
            }
            for i, seg in enumerate(segments, start=1)
        ],
    }

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Transcription done: {len(result['segments'])} segments -> {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="faster-whisper 转录工具（n8n P0-5 N3 节点）")
    ap.add_argument("--audio", required=True, help="输入音频文件路径")
    ap.add_argument("--out", required=True, help="输出 segments.json 路径")
    ap.add_argument("--lang", default="auto", help="源语言代码（auto=en 自动检测）")
    args = ap.parse_args()
    return transcribe(args.audio, args.out, args.lang)


if __name__ == "__main__":
    sys.exit(main())
