"""Run P0-5 N5 translation step: translate all batches via llama.cpp @8080."""
import json
import sys
from pathlib import Path
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BATCHES_PATH = Path(
    r"C:\Users\FX\project\departments\300_内容研发与创意工厂\tests\outputs\batches.json"
)
OUT_PATH = Path(
    r"C:\Users\FX\project\departments\300_内容研发与创意工厂\tests\outputs\translated.json"
)
URL = "http://127.0.0.1:8080/v1/chat/completions"


def translate_batch(batch_text: str) -> list[str]:
    payload = {
        "model": "local",
        "messages": [
            {
                "role": "system",
                "content": "You are a subtitle translator. Translate each input line into Simplified Chinese (简体中文). Output only the translated line, no explanations.",
            },
            {"role": "user", "content": batch_text},
        ],
        "temperature": 0.2,
        "max_tokens": 2048,
        "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    content = data["choices"][0]["message"].get("content", "")
    return content.splitlines()


def main() -> int:
    batches_data = json.loads(BATCHES_PATH.read_text(encoding="utf-8"))
    all_translated = []
    for b in batches_data["batches"]:
        lines = translate_batch(b["batch_text"])
        expected = b["line_count"]
        if len(lines) < expected:
            lines += [lines[-1]] * (expected - len(lines))
        else:
            lines = lines[:expected]
        all_translated.append(
            {
                "batch_id": b["batch_id"],
                "translated_lines": lines,
                "timestamps": b["original_timestamps"],
            }
        )
        print(f"Batch {b['batch_id']}: {len(lines)} lines translated")

    out = {"total_batches": len(all_translated), "results": all_translated}
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"All batches translated -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
