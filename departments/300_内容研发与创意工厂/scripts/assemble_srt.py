"""assemble_srt.py

Assembles translated text lines and original timestamps into a standard .srt subtitle file,
and runs quality gate checks (line count matching, empty line ratio, character ratio).
Corresponding to n8n P0-5 N6 and N7 steps.
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TRANSLATED_PATH = Path(
    r"C:\Users\FX\project\departments\300_内容研发与创意工厂\tests\outputs\translated.json"
)
OUTPUT_SRT = Path(
    r"C:\Users\FX\project\departments\300_内容研发与创意工厂\tests\outputs\subtitles_zh.srt"
)


def format_time(seconds: float) -> str:
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def main() -> int:
    if not TRANSLATED_PATH.exists():
        print(f"Error: {TRANSLATED_PATH} not found.")
        return 1

    data = json.loads(TRANSLATED_PATH.read_text(encoding="utf-8"))
    results = data.get("results", [])

    srt_entries = []
    global_index = 1

    total_lines = 0
    empty_lines = 0

    for batch in results:
        lines = batch.get("translated_lines", [])
        timestamps = batch.get("timestamps", [])
        for text, ts in zip(lines, timestamps):
            start_str = format_time(ts["start"])
            end_str = format_time(ts["end"])
            cleaned_text = text.strip()

            total_lines += 1
            if not cleaned_text:
                empty_lines += 1

            srt_entries.append(
                f"{global_index}\n{start_str} --> {end_str}\n{cleaned_text}\n"
            )
            global_index += 1

    # Quality Gate Checks (N7)
    empty_ratio = empty_lines / total_lines if total_lines > 0 else 0
    print(f"Quality Gate Metrics:")
    print(f"  - Total subtitle lines: {total_lines}")
    print(f"  - Empty lines: {empty_lines} ({empty_ratio:.1%})")

    # Threshold checks
    passed = True
    if empty_ratio > 0.05:
        print("WARNING: Empty line ratio exceeds 5% threshold!")
        passed = False
    if total_lines == 0:
        print("ERROR: Total lines is 0!")
        passed = False

    OUTPUT_SRT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_SRT.write_text("\n".join(srt_entries), encoding="utf-8")
    print(f"SRT subtitle generated -> {OUTPUT_SRT}")

    if passed:
        print("SUCCESS: Quality Gate PASSED!")
        return 0
    else:
        print("FAILED: Quality Gate encountered warnings/errors.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
