"""910 weekly learning scan (DB-20261217-05 pilot carrier).

Scans Hugging Face Hub metadata for configured authors + llama.cpp latest
release, compares against a local state file, and writes a markdown
candidate report. Metadata only: this script NEVER downloads model files.

Master copy lives in the org repo (departments/910/scripts/learning-scan/).
Runtime copy: C:\\Users\\FX\\Projects\\910-learning-scan\\scripts\\
"""
import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

AUTHORS = ["ggml-org", "Qwen", "deepseek-ai"]
LIMIT = 20


def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "FX-910-LearningScan/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def scan() -> dict:
    seen_now = {}
    rows = []
    for author in AUTHORS:
        url = (
            "https://huggingface.co/api/models"
            f"?author={author}&pipeline_tag=text-generation&sort=lastModified&direction=-1&limit={LIMIT}"
        )
        try:
            models = fetch_json(url)
        except Exception as e:
            rows.append((author, f"FETCH-ERROR: {e}", "", "", ""))
            continue
        for m in models:
            mid = m.get("id", "")
            mod = str(m.get("lastModified", ""))[:10]
            seen_now[mid] = mod
            rows.append((author, mid, mod, m.get("downloads", ""), m.get("likes", "")))
    release_tag = ""
    try:
        rel = fetch_json("https://api.github.com/repos/ggml-org/llama.cpp/releases/latest")
        release_tag = rel.get("tag_name", "")
    except Exception as e:
        release_tag = f"FETCH-ERROR: {e}"
    return {"rows": rows, "seen_now": seen_now, "release_tag": release_tag}


def load_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"seen": {}, "llama_release": ""}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="910 weekly HF learning scan")
    ap.add_argument("--state-path", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--seed", action="store_true", help="record baseline, report no new items")
    ap.add_argument("--json-output", help="also write contract-v1 JSON report to this path")
    ap.add_argument("--json-stdout", action="store_true", help="print contract-v1 JSON to stdout")
    args = ap.parse_args()

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    result = scan()
    state = load_state(Path(args.state_path))
    old_seen = state.get("seen", {})

    if args.seed:
        new_items = []
    else:
        new_items = [
            r for r in result["rows"]
            if r[1] in result["seen_now"] and (r[1] not in old_seen or old_seen[r[1]] != r[2])
        ]

    prev_release = state.get("llama_release", "")
    release_changed = bool(result["release_tag"]) and result["release_tag"] != prev_release and bool(prev_release)
    state["seen"] = {**old_seen, **result["seen_now"]}
    state["llama_release"] = result["release_tag"] or state.get("llama_release", "")
    state["last_run"] = datetime.now(timezone.utc).isoformat()
    save_state(Path(args.state_path), state)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = "基线种子" if args.seed else "周扫"
    out_file = out_dir / f"{today}-HF{suffix}.md"
    lines = [
        f"# 情报日志：HF{suffix}（定时任务自动生成，待910复核）",
        "",
        f"> **日期**：{today}（UTC）",
        f"> **方式**：元数据扫描（作者 {', '.join(AUTHORS)}，按最后修改降序各 {LIMIT} 条；llama.cpp 最新发行 {result['release_tag']}）",
        "> **红线**：本报告只列候选，不自动下载任何模型；入选须走筛选→测试→入账流程（DB-20261217-05）。",
        "",
        "## 新条目（与上次状态对比）",
        "",
    ]
    if args.seed:
        lines.append("（种子模式：本次只记录基线，下次运行起报告新条目）")
    elif not new_items and not release_changed:
        lines.append("无新条目。")
    else:
        if release_changed:
            lines.append(f"- llama.cpp 发行变化：`{state.get('llama_release','')}`（上一状态已更新）")
        for author, mid, mod, dl, likes in new_items:
            lines.append(f"- [{author}] {mid}（{mod}，下载 {dl}，赞 {likes}）")
    lines += ["", "## 全量扫描快照（按作者）", ""]
    current = None
    for author, mid, mod, dl, likes in result["rows"]:
        if author != current:
            current = author
            lines += [f"### {author}", "", "| 模型仓 | 最后修改 | 下载量 | 点赞 |", "| :--- | :--- | :--- | :--- |"]
        lines.append(f"| {mid} | {mod} | {dl} | {likes} |")
        lines.append("")
    out_file.write_text("\n".join(lines), encoding="utf-8")

    contract = {
        "contract_version": 1,
        "department": "910",
        "run_at": datetime.now(timezone.utc).isoformat(),
        "source": "weekly_hf_scan.py",
        "items": [],
        "summary": {"new_items": len(new_items), "seed": args.seed},
    }
    if release_changed:
        contract["items"].append({
            "asset": "llama.cpp", "category": "software",
            "current_version": prev_release,
            "latest_version": result["release_tag"],
            "source_url": "https://github.com/ggml-org/llama.cpp/releases",
            "checked_at": today, "recommendation": "upgrade",
            "reason": "llama.cpp 发行更新", "est_cost": "工时待估", "risk": "需回归验证",
        })
    for author, mid, mod, dl, likes in new_items:
        contract["items"].append({
            "asset": mid, "category": "model-candidate",
            "current_version": "未安装", "latest_version": mod,
            "source_url": f"https://huggingface.co/{mid}",
            "checked_at": today, "recommendation": "watch",
            "reason": "HF 新条目，待初筛", "est_cost": "未评估", "risk": "未评估",
        })
    if args.json_output:
        jp = Path(args.json_output)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(contract, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.json_stdout:
        print(json.dumps(contract, ensure_ascii=False))
    print(f"scan done: new={len(new_items)} release_changed={release_changed} seed={args.seed} -> {out_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
