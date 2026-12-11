# 🛠️ 100 数字情报与 AI 中台：工具、Skills 与 N8N 自动化清单

> **版本**：v1.0.0  
> **核心引擎**：N8N Workflow Automation + Antigravity Skills + MCP

---

## 一、 N8N 自动化工作流设计 (`n8n_wf_100_trend_scraper.json`)
为了彻底解放人力，100 中台日常运营完全由以下 N8N 自动化脚本驱动：
1. **定时触发器 (Cron Trigger)**：每日 08:00 定时启动。
2. **多平台爬虫节点 (Browser Automation / OpenClaw)**：自动采集各大平台飙升榜 TOP 100 视频元数据（标题、播放量、点赞、评论、发布时间）。
3. **AI 语义解构节点 (OpenAI / Ollama API)**：
   * 自动提取每个视频的 **Hook（前3秒开场白）**。
   * 提取用户评论区的高频痛点与情绪标签（如：焦虑、吐槽、渴望）。
4. **飞书多维表格写入节点 (Feishu Bitable API)**：
   * 自动将结构化分析结果写入飞书《高潜选题库》，并自动 @ 关联 300 内容工厂负责人。

---

## 二、 可调用的 MCP 服务
1. **`filesystem` MCP**：
   * *用途*：在本地工作区实时读写抓取的原始 JSON 数据、爬虫日志及中间态数据集。
2. **`browser-tools` / OpenClaw MCP**：
   * *用途*：无头浏览器自动化巡检各大平台热榜，处理页面动态加载与反爬虫验证。
3. **`sqlite` MCP**：
   * *用途*：本地轻量级情报历史数据库，存储过去 90 天所有爆款选题的生命周期数据，用于训练内部爆款预测模型。

---

## 三、 可调用的 Antigravity Skills
1. **`novel-art` / `novel-outline` Skills**：
   * *调用场景*：借用其“爽点解构、资产对齐与冲突节奏”的逻辑框架，对抓取的全网爆款视频文案进行结构化打标，提取其“吸睛密码”。
2. **`diagnose-ollama-calls` Skill**：
   * *调用场景*：当 100 中台在本地部署开源大模型（如 Llama 3 / Qwen）进行大规模文案情绪聚类和分类时，用于诊断 VRAM 显存占用、提示词缓存命中率以及优化 Token 处理速度。
