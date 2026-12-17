# 部门探索报告契约 v1（DB-20261217-07）

> **适用**：各部门探索更新脚本的机读输出格式。全局编排（`global_exploration.py`）按此校验汇总。
> **铁律**：探索脚本只读报告、禁止自动升级；运行时版本需求用 mise 在脚本目录锁定。

## 一、顶层结构

```json
{
  "contract_version": 1,
  "department": "910",
  "run_at": "2026-12-17T09:00:00+00:00",
  "source": "weekly_hf_scan.py",
  "items": [ { "…": "见下" } ],
  "summary": {}
}
```

## 二、条目字段（必填）

| 字段 | 说明 |
| :--- | :--- |
| `asset` | 资产名（软件/模型/skill 名） |
| `category` | software / model-candidate / skill / tool 等 |
| `current_version` | 当前版本（未装填「未安装」） |
| `latest_version` | 上游最新版本或发布时间（须有来源） |
| `source_url` | 官方来源链接（发布页/仓库） |
| `checked_at` | 核实日期 YYYY-MM-DD |
| `recommendation` | upgrade / watch / ignore |
| `reason` | 一句话理由 |
| `est_cost` / `risk` | 成本估算与风险（可填「未评估」，进入裁决前须补） |

## 三、运行约定

- 输出方式二选一：写报告文件到注册表约定路径（首选，平时定时任务已产出），或 `--json-stdout` 供全局编排 live 调用（末行必须是纯 JSON）；
- 每部门独立超时建议 600 秒，超时在全局报告标缺席，不阻塞其他部门；
- 部门脚本归各部门（DB-20261217-04），910 只维护契约模板与全局汇总脚本。
