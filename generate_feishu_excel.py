import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

def create_feishu_template():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "自媒体项目DAG运营中台"

    # Define styles
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
    
    stage1_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    stage2_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
    stage3_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    stage4_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
    stage6_fill = PatternFill(start_color="E7E6E6", end_color="E7E6E6", fill_type="solid")

    thin_border = Border(
        left=Side(style='thin', color='D9D9D9'),
        right=Side(style='thin', color='D9D9D9'),
        top=Side(style='thin', color='D9D9D9'),
        bottom=Side(style='thin', color='D9D9D9')
    )

    headers = [
        "项目ID", "项目名称", "发起部门", "业务模式", "当前DAG阶段",
        "IP组人设评估", "财务预算批复(元)", "目标ROI门槛", "立项审批状态",
        "内容制作负责人", "脚本/成片附件", "030合规审核状态", "合规修改意见",
        "投放负责人", "实际硬投流消耗(元)", "含税总收入(元)", "直接物料成本(元)",
        "平台抽成与税费(元)", "项目净创利(元)", "实际ROI",
        "200投放部结算(元)", "300内容工厂结算(元)", "400IP分润结算(元)", "500变现部门留存(元)"
    ]

    ws.append(headers)

    # Apply Header Styles
    for col_idx, cell in enumerate(ws[1], start=1):
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border

    # Sample Data Rows
    sample_rows = [
        [
            "PROJ-202612-001", "【星图商单】美妆品牌短视频植入", "500-商业变现BD", "商业广告商单", "6. 财务已结算",
            "通过", 100000, 4.0, "已批准",
            "张编导", "sample_v1.mp4", "合规通过", "无违规，准予投放",
            "李投放", 100000, 500000, 30000,
            "=P2*0.06", "=P2-Q2-O2-R2", "=IF(O2>0, P2/O2, 0)",
            "=O2*1.04+IF(T2>H2,(T2-H2)*O2*0.08,0)", "=300+P2*0.03", "=S2*0.25", "=S2-(U2-O2)-V2-W2"
        ],
        [
            "PROJ-202612-002", "【纯电商带货】爆款保暖内衣短视频矩阵", "800-供应链", "纯电商CPS/带货", "4. 流量投放/分发中",
            "通过", 50000, 3.5, "已批准",
            "王剪辑", "innerwear_ad.mp4", "合规通过", "话术符合新广告法",
            "赵投放", 45000, 210000, 60000,
            "=P3*0.06", "=P3-Q3-O3-R3", "=IF(O3>0, P3/O3, 0)",
            "=O3*1.04+IF(T3>H3,(T3-H3)*O3*0.08,0)", "=300+P3*0.03", "=S3*0.25", "=S3-(U3-O3)-V3-W3"
        ],
        [
            "PROJ-202612-003", "【私域训练营】高客单商业IP私域转化", "100-情报中台", "私域高客单", "2. 内容研发中",
            "待评估", 30000, 5.0, "审批中",
            "陈编导", "", "待送审", "",
            "刘投放", 0, 0, 0,
            "=P4*0.06", "=P4-Q4-O4-R4", "=IF(O4>0, P4/O4, 0)",
            "=O4*1.04+IF(T4>H4,(T4-H4)*O4*0.08,0)", "=300+P4*0.03", "=S4*0.25", "=S4-(U4-O4)-V4-W4"
        ]
    ]

    for row in sample_rows:
        ws.append(row)

    # Format Data Rows
    for row_idx in range(2, len(sample_rows) + 2):
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.alignment = Alignment(vertical="center")
            cell.border = thin_border
            cell.font = Font(name="微软雅黑", size=10)

            # Currency & Number Formats
            if col_idx in [7, 15, 16, 17, 18, 19, 21, 22, 23, 24]:
                cell.number_format = '"¥"#,##0.00'
            elif col_idx in [8, 20]:
                cell.number_format = '0.0'

    # Column Widths
    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len * 1.5, 14)

    file_path = "project/自媒体项目DAG运营中台_飞书导入模板.xlsx"
    wb.save(file_path)
    print("Excel template generated successfully.")

if __name__ == "__main__":
    create_feishu_template()
