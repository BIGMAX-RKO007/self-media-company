"""000 global upgrade-exploration orchestrator (DB-20261217-07 pilot).

Collects per-department contract-v1 JSON reports (from each department's
own explorer script output files, optionally live-running commands),
validates them, and merges one global report for 000 to decide on.
Exploration only: this script NEVER upgrades anything.

Master copy: departments/910/scripts/learning-scan/
Runtime copy: C:\\Users\\FX\\Projects\\910-learning-scan\\scripts\\
"""
import argparse
import concurrent.futures
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

REQUIRED_ITEM_FIELDS = ["asset", "category", "current_version", "latest_version",
                        "source_url", "checked_at", "recommendation", "reason"]


def load_report(entry: dict, live: bool) -> dict:
    dept = entry.get("department", "?")
    report_path = entry.get("report_path")
    if report_path and Path(report_path).exists():
        try:
            data = json.loads(Path(report_path).read_text(encoding="utf-8"))
            return {"department": dept, "status": "ok(file)", "report": data}
        except Exception as e:
            return {"department": dept, "status": f"error(file): {e}", "report": None}
    cmd = entry.get("live_command")
    if live and cmd:
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=entry.get("timeout_sec", 600))
            if proc.returncode != 0:
                return {"department": dept, "status": f"error(exit {proc.returncode})", "report": None}
            json_line = next(l for l in reversed(proc.stdout.strip().splitlines()) if l.strip().startswith("{"))
            data = json.loads(json_line)
            return {"department": dept, "status": "ok(live)", "report": data}
        except Exception as e:
            return {"department": dept, "status": f"error(live): {e}", "report": None}
    if not entry.get("enabled", True):
        return {"department": dept, "status": "not-connected", "report": None}
    return {"department": dept, "status": "missing", "report": None}


def validate(result: dict) -> list:
    problems = []
    report = result.get("report")
    if not report:
        return problems
    if report.get("contract_version") != 1:
        problems.append("contract_version!=1")
    for i, item in enumerate(report.get("items", [])):
        for field in REQUIRED_ITEM_FIELDS:
            if field not in item:
                problems.append(f"item[{i}].{field} missing")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description="000 global upgrade exploration (collect + merge)")
    ap.add_argument("--registry", required=True, help="dept-explorers.json path")
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--live", action="store_true", help="run live_command for departments without fresh file")
    ap.add_argument("--max-age-days", type=int, default=8)
    args = ap.parse_args()

    registry = json.loads(Path(args.registry).read_text(encoding="utf-8"))
    entries = registry.get("departments", [])
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda e: load_report(e, args.live), entries))
    for r in results:
        r["validation"] = validate(r)

    run_at = datetime.now(timezone.utc).isoformat()
    today = run_at[:10]
    global_report = {
        "contract_version": 1,
        "run_at": run_at,
        "trigger": "000-global-exploration",
        "departments": [
            {
                "department": r["department"],
                "status": r["status"],
                "validation": r["validation"],
                "items": (r["report"] or {}).get("items", []),
                "decision": None,  # 000 fills: approved / deferred / rejected + window
            }
            for r in results
        ],
    }
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{today}-全局升级探索报告.json").write_text(
        json.dumps(global_report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"# 全局升级探索报告（{today}，待 000 裁决）",
        "",
        "> 自动汇总自各部门探索报告（契约 v1）。本报告只建议、不执行升级；请 000 在裁决栏填写批准/缓议/驳回与窗口。",
        "",
    ]
    for d in global_report["departments"]:
        lines.append(f"## {d['department']}（状态：{d['status']}）")
        if d["validation"]:
            lines.append(f"- 契约校验问题：{'; '.join(d['validation'])}")
        if not d["items"]:
            lines.append("- 无条目" if d["status"].startswith("ok") else "- 未交报告（未接入/缺失/超时）")
        else:
            lines.append("| 资产 | 类别 | 当前→最新 | 建议 | 理由 |")
            lines.append("| :--- | :--- | :--- | :--- | :--- |")
            for it in d["items"]:
                lines.append(
                    f"| {it.get('asset','')} | {it.get('category','')} | "
                    f"{it.get('current_version','')} → {it.get('latest_version','')} | "
                    f"{it.get('recommendation','')} | {it.get('reason','')} |")
        lines += ["", "- 裁决（000 填写）：__________", ""]
    (out_dir / f"{today}-全局升级探索报告.md").write_text("\n".join(lines), encoding="utf-8")
    ok = sum(1 for d in global_report["departments"] if d["status"].startswith("ok"))
    print(f"global exploration done: ok={ok}/{len(results)} -> {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
