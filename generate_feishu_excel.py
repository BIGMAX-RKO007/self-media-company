import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

OUTPUT_FILE = "自媒体项目DAG运营中台_飞书导入模板.xlsx"


def create_feishu_template():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "自媒体项目DAG运营中台"

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    headers = [
        "项目ID", "项目名称", "发起部门", "业务模式", "目标市场/区域", "币种", "当前DAG阶段",
        "IP组人设评估", "财务预算批复(本位币)", "目标ROI门槛", "立项审批状态",
        "内容制作负责人", "脚本/成片附件", "030合规审核状态", "合规修改意见",
        "投放负责人", "实际硬投流消耗(原币)", "含税总收入(原币)", "直接物料成本(原币)",
        "平台抽成与税费", "项目净创利", "实际ROI",
        "200投放部结算", "300内容工厂结算", "400IP分润结算", "500变现部门留存",
    ]
    ws.append(headers)

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border

    sample_rows = [
        [
            "PROJ-202612-001", "TikTok Shop 美妆品牌短视频植入", "500-全球商业变现BD",
            "商业广告商单", "北美-英语区", "USD", "6. 财务已结算",
            "通过", 150000, 4.0, "已批准",
            "张编导", "tiktok_ad_v1.mp4", "合规通过", "符合 FTC 披露要求",
            "李投放", 150000, 750000, 45000,
            "=R2*0.06", "=R2-S2-Q2-T2", "=IF(Q2>0,R2/Q2,0)",
            "=Q2*1.04+IF(V2>J2,(V2-J2)*Q2*0.08,0)", "=300+R2*0.03", "=U2*0.25",
            "=U2-(W2-Q2)-X2-Y2",
        ],
        [
            "PROJ-202612-002", "欧洲多国独立站爆款带货", "800-全球供应链",
            "电商CPS/带货", "欧洲-多语种", "EUR", "4. 流量投放/分发中",
            "通过", 60000, 3.5, "已批准",
            "王剪辑", "eu_product_ad.mp4", "合规通过", "符合欧盟广告合规",
            "赵投放", 55000, 260000, 75000,
            "=R3*0.06", "=R3-S3-Q3-T3", "=IF(Q3>0,R3/Q3,0)",
            "=Q3*1.04+IF(V3>J3,(V3-J3)*Q3*0.08,0)", "=300+R3*0.03", "=U3*0.25",
            "=U3-(W3-Q3)-X3-Y3",
        ],
        [
            "PROJ-202612-003", "东南亚多语言高客单训练营", "100-数字情报与AI中台",
            "私域高客单", "东南亚-多语言", "USD", "2. 内容研发中",
            "待评估", 35000, 5.0, "审批中",
            "陈编导", "", "待送审", "",
            "刘投放", 0, 0, 0,
            "=R4*0.06", "=R4-S4-Q4-T4", "=IF(Q4>0,R4/Q4,0)",
            "=Q4*1.04+IF(V4>J4,(V4-J4)*Q4*0.08,0)", "=300+R4*0.03", "=U4*0.25",
            "=U4-(W4-Q4)-X4-Y4",
        ],
    ]

    currency_cols = {9, 17, 18, 19, 20, 21, 23, 24, 25, 26}
    number_cols = {10, 22}

    for row in sample_rows:
        ws.append(row)

    for row_idx in range(2, len(sample_rows) + 2):
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.alignment = Alignment(vertical="center")
            cell.border = thin_border
            cell.font = Font(name="微软雅黑", size=10)
            if col_idx in currency_cols:
                cell.number_format = '#,##0.00'
            elif col_idx in number_cols:
                cell.number_format = '0.0'

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len * 1.5, 14)

    wb.save(OUTPUT_FILE)
    print("Excel template generated successfully.")


if __name__ == "__main__":
    create_feishu_template()
