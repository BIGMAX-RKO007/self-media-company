#!/usr/bin/env python3
"""Task-2026-001 markdown -> HTML 预览页生成器"""
import html
import re

FILES = [
    r"C:\Users\FX\project\000_Governance_Matrix\000_Total_President_Office\task\Task-2026-001_Market_Research.md",
    r"C:\Users\FX\project\000_Governance_Matrix\010_Audit_Integrity\task\subtask_05_compliance_audit.md",
    r"C:\Users\FX\project\100_800_Frontline_Groups\100_Intelligence_AI_Center\task\subtask_01_trend_scanning.md",
    r"C:\Users\FX\project\100_800_Frontline_Groups\200_Traffic_Buying_Group\task\subtask_03_traffic_cac.md",
    r"C:\Users\FX\project\100_800_Frontline_Groups\500_Monetization_Ecommerce\task\subtask_04_monetization_ltv.md",
    r"C:\Users\FX\project\900_Middle_Back_Infra\910_Tech_Engineering\task\subtask_02_tech_feasibility.md",
]


def esc(s):
    return html.escape(s)


def inline(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s


def convert(text):
    out = []
    body = text
    fm = ""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        fm = text[4:end]
        body = text[end + 4:]
    out.append(f'<pre class="frontmatter">{esc(fm)}</pre>')

    lines = body.replace("\r\n", "\n").split("\n")
    # 表格累计
    table = []
    table_block = False
    i = 0
    para = []
    headings = []

    def flush_para():
        nonlocal para
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para = []

    def flush_lists(kind, items):
        nonlocal para
        if kind == "ul":
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
        para = []

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("|") and re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", stripped) is None and "|" in line and re.match(r"^\s*\|", line):
            if not table_block:
                table = []
                table_block = True
            table.append(line.strip())
            i += 1
            continue
        if table_block and (not stripped or not stripped.startswith("|")):
            out.append("<table>")
            rows = []
            for tl in table:
                cells = [c.strip() for c in tl.strip().strip("|").split("|")]
                rows.append(cells)
            if rows:
                out.append("<thead><tr>")
                for c in rows[0]:
                    out.append(f"<th>{inline(c)}</th>")
                out.append("</tr></thead><tbody>")
                for r in rows[1:]:
                    out.append("<tr>")
                    for c in r:
                        out.append(f"<td>{inline(c)}</td>")
                    out.append("</tr>")
                out.append("</tbody></table>")
            table = []
            table_block = False
        m = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if m:
            flush_para()
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            i += 1
            continue
        if stripped.startswith(">"):
            items = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                items.append(lines[i].strip()[1:].strip())
                i += 1
            flush_para()
            out.append("<blockquote>" + "<br/>".join(inline(x) for x in items) + "</blockquote>")
            continue
        if re.match(r"^\s*(-{3,}|\*{3,})\s*$", line.strip()):
            flush_para()
            i += 1
            continue
        if re.match(r"^\s*[-*]\s+", line):
            kind = "ul"
            items = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[i]))
                i += 1
            flush_lists(kind, items)
            continue
        if stripped == "":
            flush_para()
            i += 1
            continue
        para.append(stripped)
        i += 1
    flush_para()
    if table_block:
        out.append("<table>")
        rows = [[c.strip() for c in tl.strip().strip("|").split("|")] for tl in table]
        if rows:
            out.append("<thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in rows[0]) + "</tr></thead><tbody>")
            for r in rows[1:]:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>")
            out.append("</tbody></table>")
    return "\n".join(out)


parts = []
for f in FILES:
    text = open(f, encoding="utf-8").read()
    parts.append(f'<section class="doc"><h2>{html.escape(f.split("project\\")[-1].split("project/")[-1].split("\\")[-1].split("/")[-1])}</h2>')
    parts.append(convert(text))
    parts.append("</section>")

doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<title>Task-2026-001 任务文档预览</title>
<style>
  body {{ font-family: Georgia, 'Times New Roman', serif; max-width: 900px; margin: 0 auto; padding: 24px; color: #222; background: #fafaf8; }}
  h1 {{ border-bottom: 3px solid #b8860b; padding-bottom: 8px; }}
  h2 {{ color: #8b6508; border-bottom: 1px solid #ddd; margin-top: 40px; }}
  pre.frontmatter {{ background: #f4f0e6; border: 1px solid #ddd; padding: 12px; white-space: pre-wrap; font-size: 13px; }}
  blockquote {{ border-left: 4px solid #b8860b; margin: 8px 0; padding: 4px 12px; background: #fff; }}
  code {{ background: #f0ece2; padding: 1px 4px; }}
  table {{ border-collapse: collapse; width: 100%; margin: 12px 0; }}
  th, td {{ border: 1px solid #ccc; padding: 6px; font-size: 13px; vertical-align: top; }}
  th {{ background: #f0ece2; }}
  p {{ line-height: 1.7; }}
</style>
</head>
<body>
<h1>Task-2026-001 · 全球商业测试平台与低CAC高LTV业务模式情报调研 — HTML 预览</h1>
{chr(10).join(parts)}
</body>
</html>"""

open(r"C:\Users\FX\project\task_preview.html", "w", encoding="utf-8").write(doc)
print("OK: task_preview.html generated")
