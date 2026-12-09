import os
import re

def parse_blueprint(bp_path):
    with open(bp_path, 'r', encoding='utf-8') as f:
        content = f.read()

    pattern = r'(###\s+\d+\.\s+`(\d{3})`[^\n]+)'
    parts = re.split(pattern, content)
    
    depts = {}
    i = 1
    while i < len(parts):
        header = parts[i]
        code = parts[i+1]
        body = parts[i+2] if i+2 < len(parts) else ''
        
        superior = ''
        collabs = ''
        targets = ''
        responsibilities = ''
        deliverables = ''
        
        for line in body.split('\n'):
            line_str = line.strip()
            if '直属上级' in line_str:
                superior = re.sub(r'^[*\-]\s*\*\*直属上级\*\*：?', '', line_str).strip()
            elif '下级/协同部门' in line_str or '下级/平行协同部门' in line_str:
                collabs = re.sub(r'^[*\-]\s*\*\*(下级/协同部门|下级/平行协同部门)\*\*：?', '', line_str).strip()
            elif '上级目标与支援' in line_str:
                targets = re.sub(r'^[*\-]\s*\*\*上级目标与支援\*\*：?', '', line_str).strip()
            elif '本部门职责' in line_str:
                responsibilities = re.sub(r'^[*\-]\s*\*\*本部门职责\*\*：?', '', line_str).strip()
            elif '交付物' in line_str or '下游契约' in line_str:
                deliverables = re.sub(r'^[*\-]\s*\*\*(交付物|下游契约|交付物（下游契约）)\*\*：?', '', line_str).strip()
                
        depts[code] = {
            'header': header,
            'superior': superior,
            'collabs': collabs,
            'targets': targets,
            'responsibilities': responsibilities,
            'deliverables': deliverables,
            'body': body
        }
        i += 3
        
    return depts

def find_duty_file(code):
    mapping = {
        '000': '000_Governance_Matrix/000_Total_President_Office/duty.md',
        '010': '000_Governance_Matrix/010_Audit_Integrity/duty.md',
        '020': '000_Governance_Matrix/020_Press_Crisis/duty.md',
        '030': '000_Governance_Matrix/030_Content_Moderation/duty.md',
        '040': '000_Governance_Matrix/040_Data_Security/duty.md',
        '100': '100_800_Frontline_Groups/100_Intelligence_AI_Center/duty.md',
        '200': '100_800_Frontline_Groups/200_Traffic_Buying_Group/duty.md',
        '300': '100_800_Frontline_Groups/300_Content_Factory/duty.md',
        '400': '100_800_Frontline_Groups/400_Persona_Talent/duty.md',
        '500': '100_800_Frontline_Groups/500_Monetization_Ecommerce/duty.md',
        '600': '100_800_Frontline_Groups/600_Private_User_Ops/duty.md',
        '700': '100_800_Frontline_Groups/700_Global_Expansion/duty.md',
        '800': '100_800_Frontline_Groups/800_Supply_Chain_Delivery/duty.md',
        '910': '900_Middle_Back_Infra/910_Tech_Engineering/duty.md',
        '920': '900_Middle_Back_Infra/920_HR/duty.md',
        '930': '900_Middle_Back_Infra/930_Finance/duty.md',
        '940': '900_Middle_Back_Infra/940_Strategic_Investment/duty.md',
    }
    return mapping.get(code)

def update_duty_files(bp_path):
    depts = parse_blueprint(bp_path)
    print(f"Parsed {len(depts)} departments from blueprint.")
    
    for code, info in depts.items():
        rel_path = find_duty_file(code)
        if not rel_path:
            print(f"[WARN] No mapping for code {code}")
            continue
        duty_path = os.path.join(os.path.dirname(bp_path), rel_path)
        if not os.path.exists(duty_path):
            print(f"[WARN] Duty file not found at {duty_path}")
            continue
            
        with open(duty_path, 'r', encoding='utf-8') as f:
            duty_content = f.read()
            
        lines = duty_content.split('\n')
        header_clean = re.sub(r'###\s+\d+\.\s+', '', info['header']).strip()
        
        replacement_section = f"""# 职责说明书：{header_clean}

> **上位编号**：`{code}`
> **所属战区**：帝国核心战略网

---

## 一、 组织层级与上下级契约
* **直属上级**：{info['superior'] if info['superior'] else '`000` 总裁办'}
* **下级/平行协同部门**：{info['collabs'] if info['collabs'] else '无'}
* **上级目标与支援**：{info['targets'] if info['targets'] else '服从集团最高战略规划，落实各项业务指标。'}
* **本部门职责**：{info['responsibilities'] if info['responsibilities'] else '依法合规履行本部门核心职能。'}
* **交付物（下游契约）**：{info['deliverables'] if info['deliverables'] else '向指定下游部门交付高质量工作成果。'}"""

        sec2_idx = -1
        for idx, line in enumerate(lines):
            if '## 二' in line or '## 2' in line:
                sec2_idx = idx
                break
                
        if sec2_idx != -1:
            rest_content = '\n'.join(lines[sec2_idx:])
            new_full_content = replacement_section + "\n\n---\n\n" + rest_content
        else:
            new_full_content = replacement_section
            
        with open(duty_path, 'w', encoding='utf-8') as f:
            f.write(new_full_content)
            
        print(f"[OK] Synchronized duty file for {code} -> {duty_path}")

if __name__ == '__main__':
    bp = 'project/department_hierarchy_blueprint.md'
    if os.path.exists(bp):
        update_duty_files(bp)
    else:
        print(f"Blueprint not found at {bp}")
