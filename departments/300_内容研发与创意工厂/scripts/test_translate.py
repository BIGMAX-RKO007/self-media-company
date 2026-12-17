"""test_translate.py

Unit test script for `translate_segments_llama`.

Reads the frozen subtitle testset (v1), extracts the English source text, passes it through
`translate_segments_llama()`, and writes out the translation along with timing metrics.
It prints a brief summary to stdout.
"""

import json
import time
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from translate_llama import translate_segments_llama

FROZEN_TESTSET = Path(
    r"project/departments/300_内容研发与创意工厂/skills/video-subtitler/tests/frozen-subtitle-testset-v1.json"
)
OUTPUT_FILE = Path(
    r"project/departments/300_内容研发与创意工厂/tests/translation_test_output.json"
)


def run_test():
    if not FROZEN_TESTSET.exists():
        print(f"Error: Frozen testset file does not exist at {FROZEN_TESTSET}")
        return 1

    print(f"Loading test dataset from {FROZEN_TESTSET}...")
    with open(FROZEN_TESTSET, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Extract source lines from segments key
    if isinstance(data, dict) and "segments" in data:
        items = data["segments"]
    elif isinstance(data, list):
        items = data
    elif isinstance(data, dict) and "items" in data:
        items = data["items"]
    else:
        items = []

    # Extract source lines
    source_lines = []
    for item in items:
        if isinstance(item, dict):
            source_lines.append(item.get("text") or item.get("en") or item.get("source") or str(item))
        else:
            source_lines.append(str(item))

    print(f"Extracted {len(source_lines)} lines for translation.")

    t0 = time.time()
    translated_lines = translate_segments_llama(source_lines, batch_size=20)
    elapsed = round(time.time() - t0, 2)

    print(f"Translation completed in {elapsed} seconds.")

    # Pair sources with translations
    results = []
    for orig, trans in zip(source_lines, translated_lines):
        results.append({"source": orig, "translated": trans})

    # Save outputs
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(
            {
                "elapsed_sec": elapsed,
                "count": len(results),
                "pairs": results,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    print(f"Saved test output to {OUTPUT_FILE}")
    print("\nSample Translation Output (First 3 items):")
    for r in results[:3]:
        print(f"  EN: {r['source']}\n  ZH: {r['translated']}\n")

    return 0


if __name__ == "__main__":
    import sys

    sys.exit(run_test())
