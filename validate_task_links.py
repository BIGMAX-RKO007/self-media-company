#!/usr/bin/env python3
"""Task-2026-001 双链闭环 / frontmatter / #tags 校验脚本"""
import os
import re
import glob
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"C:\Users\FX\project"

FILES = [
    r"C:\Users\FX\project\000_Governance_Matrix\000_Total_President_Office\task\Task-2026-001_Market_Research.md",
    r"C:\Users\FX\project\000_Governance_Matrix\010_Audit_Integrity\task\subtask_05_compliance_audit.md",
    r"C:\Users\FX\project\100_800_Frontline_Groups\100_Intelligence_AI_Center\task\subtask_01_trend_scanning.md",
    r"C:\Users\FX\project\100_800_Frontline_Groups\200_Traffic_Buying_Group\task\subtask_03_traffic_cac.md",
    r"C:\Users\FX\project\100_800_Frontline_Groups\500_Monetization_Ecommerce\task\subtask_04_monetization_ltv.md",
    r"C:\Users\FX\project\900_Middle_Back_Infra\910_Tech_Engineering\task\subtask_02_tech_feasibility.md",
]

REQUIRED_FRONTMATTER_KEYS = ["id", "title", "status"]
REQUIRED_TAGS = ["task", "mvp", "market-research", "ltv-cac", "global-trends"]

ALL_MD_NAMES = set()
for p in glob.glob(os.path.join(ROOT, "**", "*.md"), recursive=True):
    ALL_MD_NAMES.add(os.path.splitext(os.path.basename(p))[0])
for p in glob.glob(os.path.join(ROOT, "**", "*"), recursive=True):
    if os.path.isdir(p):
        ALL_MD_NAMES.add(os.path.basename(p))

TAG_RE = re.compile(r"#([A-Za-z0-9_\u00C0-\uFFFF][\w\u00C0-\uFFFF-]*)")
WIKI_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")


def check(path):
    text = open(path, encoding="utf-8").read()
    name = os.path.splitext(os.path.basename(path))[0]
    issues = []
    ok = True

    # 1. frontmatter
    if not text.startswith("---"):
        issues.append("❌ 缺少 YAML frontmatter 起始 '---'")
        ok = False
    else:
        parts = text.split("---")
        fm_lines = [l for l in parts[1].splitlines() if l.strip()]
        fm_text = "\n".join(fm_lines)
        keys = [l.split(":")[0].strip() for l in fm_lines if ":" in l]
        for k in REQUIRED_FRONTMATTER_KEYS:
            if k not in keys:
                issues.append(f"❌ frontmatter 缺少必需 key: {k}")
                ok = False
        if "tags" not in keys:
            issues.append("❌ frontmatter 缺少 tags 字段")
            ok = False
        if "parent_task" not in keys and not name.startswith("Task"):
            issues.append("❌ frontmatter 缺少 parent_task（子任务必须回链父任务）")
            ok = False

    # 2. inline #tags
    tags_found = TAG_RE.findall(text)
    uniq_tags = sorted(set(t.lower() for t in tags_found))
    if not uniq_tags:
        issues.append("❌ 正文中未检测到行内 #tags")
        ok = False
    else:
        print(f"   ✅ {name} 行内 #tags -> {uniq_tags}")

    # 3. wiki links + 闭环
    links = WIKI_RE.findall(text)
    bad_links = []
    for l in links:
        target = l.split("|")[0].strip()
        if not target:
            bad_links.append("空链接")
            continue
        if target not in ALL_MD_NAMES:
            bad_links.append(f"🔴 失效双链 -> [[{l}]]")
    if bad_links:
        issues.append("；".join(bad_links))
        ok = False

    # 4. 父子闭环
    parent_task = None
    if name.startswith("subtask"):
        fm = text.split("---")[1]
        m = re.search(r"parent_task:\s*[\"']?\[\[([^\]|]+)", fm)
        if m:
            parent_task = m.group(1).strip()
            if parent_task != "Task-2026-001_Market_Research":
                issues.append(f"❌ parent_task 指向异常: {parent_task}")
                ok = False
        if not re.search(r"\[\[Task-2026-001_Market_Research", text):
            issues.append("❌ 子任务正文缺少指向父任务的 [[Task-2026-001_Market_Research]] 双链")
            ok = False

    status = "✅ PASS" if ok else "❌ FAIL"
    print(f"{status} | {name} | links={len(links)}")
    if issues:
        for i in issues:
            print(f"      {i}")
    return ok


all_ok = True
print("=" * 70)
for f in FILES:
    print(f"\n--- {f}")
    if not check(f):
        all_ok = False

print("=" * 70)
print("OVERALL:", "ALL PASS ✅" if all_ok else "ISSUES FOUND ❌")
