"""P0 benchmark: frozen subtitle testset via local llama-server (OpenAI-compatible)."""
import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def http_json(method: str, url: str, payload: dict | None = None, timeout: float = 30):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8080")
    ap.add_argument("--testset", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    testset = json.loads(Path(args.testset).read_text(encoding="utf-8"))
    segments = testset["segments"]

    deadline = time.time() + 90
    while time.time() < deadline:
        try:
            http_json("GET", args.base_url + "/health", timeout=5)
            break
        except Exception:
            time.sleep(2)
    else:
        print("health timeout")
        return 1

    lines = [f"{s['id']}. {s['text']}" for s in segments]
    prompt = (
        "你是一个专业的影视剧字幕翻译大师。请将以下英文字幕逐句翻译成地道、流畅、传神的【中文】。\n"
        "严格要求：必须逐行输出，保持原本的数字序号，格式为'编号. 翻译文本'，不要输出任何其他说明解释、问候语或多余标签。\n\n"
        + "\n".join(lines)
    )
    payload = {
        "model": "local",
        "messages": [
            {"role": "system", "content": "你是字幕翻译助手，只输出编号译文行。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "stream": False,
        "max_tokens": 2048,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    t0 = time.time()
    resp = http_json("POST", args.base_url + "/v1/chat/completions", payload, timeout=300)
    elapsed = time.time() - t0
    text = resp["choices"][0]["message"]["content"]

    trans = {}
    for line in text.splitlines():
        m = re.match(r"^\s*(\d+)[\.、:\s]+(.*)$", line.strip())
        if m:
            trans[int(m.group(1))] = m.group(2).strip()

    expected = {s["id"]: s for s in segments}
    missing = sorted(set(expected) - set(trans))
    extra = sorted(set(trans) - set(expected))
    term_hits, term_total = 0, 0
    per_line = []
    for s in segments:
        got = trans.get(s["id"], "")
        hits = [t for t in s.get("key_terms", []) if t in got]
        term_hits += len(hits)
        term_total += len(s.get("key_terms", []))
        per_line.append({"id": s["id"], "source": s["text"], "reference_zh": s["reference_zh"],
                         "got_zh": got, "key_terms": s.get("key_terms", []), "key_hits": hits})
    usage = resp.get("usage", {})
    report = {
        "model_base_url": args.base_url,
        "testset": testset["testset"],
        "elapsed_sec": round(elapsed, 2),
        "segments": len(segments),
        "completeness": f"{len(trans)}/{len(segments)}",
        "missing_ids": missing,
        "extra_ids": extra,
        "key_terms": f"{term_hits}/{term_total}",
        "usage": usage,
        "lines": per_line,
        "raw_response": text,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"elapsed={elapsed:.1f}s completeness={report['completeness']} key_terms={report['key_terms']} usage={usage}")
    for l in per_line:
        print(f"{l['id']}. got={l['got_zh']} | ref={l['reference_zh']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
