import re

with open('department_hierarchy_blueprint.md', 'r', encoding='utf-8') as fh:
    text = fh.read()

new_mermaid = """```mermaid
graph TD
    %% 董事会与最高统筹
    Board["董事会 / 资本方"] --> CEO["000 总裁办与战略管理中心"]
    
    %% 第一层：独立风控矩阵 (010 ~ 040)
    subgraph Governance [Governance Matrix - 风控与合规战区]
        CEO --> Audit["010 内审与廉政部"]
        CEO --> Crisis["020 品牌公关与舆情危机部"]
        CEO --> Mod["030 内容审核与安全部"]
        CEO --> Sec["040 数据安全与隐私保护部"]
    end

    %% 第二层：中后台基建与资本战区 (910 ~ 940)
    subgraph MiddleBack [Middle & Back Infra - 中后台与资本基建]
        CEO --> TPC["910 技术与平台工程中心"]
        CEO --> HR["920 人力资源与组织发展中心"]
        CEO --> Fin["930 财务与税务统筹中心"]
        CEO --> Cap["940 战略投资与资本运作部"]
    end

    %% 第三层：前台业务与流量战区 (100 ~ 800)
    subgraph Frontline [Frontline Groups - 前台核心业务战区]
        CEO --> Intel["100 数字情报与 AI 中台"]
        Intel --> Content["300 内容研发与创意工厂"]
        Content --> Mod
        
        Intel --> Traffic["200 流量与投放事业群"]
        Traffic --> Persona["400 IP 孵化与人设工程"]
        Persona --> Private["600 私域与用户运营群"]
        
        Traffic --> Ecom["500 商业变现与电商群"]
        Supply["800 供应链与全链路交付群"] --> Ecom
        Global["700 海外生态与全球化运营"] --> Supply
    end

    %% 跨战区协同干线
    TPC --> Intel
    TPC --> Traffic
    Fin --> Ecom
    Fin --> Cap

    style CEO fill:#f9f,stroke:#333,stroke-width:2px
    style Governance fill:#fee,stroke:#333,stroke-width:1px
    style MiddleBack fill:#efe,stroke:#333,stroke-width:1px
    style Frontline fill:#eef,stroke:#333,stroke-width:1px
end
```"""

text = re.sub(r'```mermaid.*?```', new_mermaid, text, flags=re.DOTALL)
with open('department_hierarchy_blueprint.md', 'w', encoding='utf-8') as fh:
    fh.write(text)

print('Updated successfully via direct script file!')
