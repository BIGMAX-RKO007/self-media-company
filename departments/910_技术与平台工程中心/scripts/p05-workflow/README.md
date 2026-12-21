# P0-5 Workflow（Prefect MVP）

本地视频字幕翻译 + 硬字幕流水线，替代旧的 n8n 执行层。提供：

- Prefect Flow 编排（可复用、可观测、可重试）
- 本地表单页面（粘贴 URL / 本地路径 → 一键启动）
- CLI 单次执行

## 部门职责（下次按此执行）

| 职责 | 部门 | 在本项目中的落点 |
| --- | --- | --- |
| 编排框架、自动化工具链、llama.cpp 服务、下载/转写/分批脚本 | **910 技术与平台工程中心** | 本项目所在地：`910_技术与平台工程中心/scripts/p05-workflow/`；`download_video.py`、`llama/whisper_transcribe.py`、`llama/preprocess_segments.py` |
| 硬字幕烧录脚本、测试视频、人工校对与最终输出 | **300 内容研发与创意工厂** | `300_内容研发与创意工厂/scripts/burn_hardsub.py`；输出目录 `300_内容研发与创意工厂/tests/outputs` |
| SOP、验收口径、任务裁决 | **000 总裁办与战略管理中心** | `000_.../P0-5 全链路 SOP.md` |

> 910 负责"怎么跑"，300 负责"用什么素材跑、产出放哪、质量校对"，000 负责"规则与验收"。

## 1. 前置依赖（本机已具备 / 需具备）

- Windows + `mise`（全局已配置）
- `ffmpeg` / `ffprobe`
- `yt-dlp`（用于 X/Twitter / YouTube 等 URL 下载）
- Python 3.12（由 mise 提供）
- `faster-whisper`（Whisper 转写脚本会调用）
- 本地 `llama.cpp` OpenAI 兼容服务：`http://127.0.0.1:8080/v1/chat/completions`

> 项目会自动从 `myBusiness/departments/` 下发现 910 / 300 的脚本，无需手工配置路径。
> 如需覆盖，可用环境变量：`P05_MYBUSINESS_ROOT`、`P05_SCRIPT_*`、`P05_OUTPUT_DIR`、`P05_PYTHON_EXE`。

## 2. 初始化（mise + uv）

```powershell
cd "C:\Users\FX\Projects\myBusiness\departments\910_技术与平台工程中心\scripts\p05-workflow"
mise trust
mise install
mise run install
```

## 3. 启动本地页面（推荐）

```powershell
cd "C:\Users\FX\Projects\myBusiness\departments\910_技术与平台工程中心\scripts\p05-workflow"
mise run serve
```

打开：`http://127.0.0.1:8787`

页面输入视频 URL（或本地路径），点击"开始处理"。

## 4. CLI 直接运行（不经过网页）

```powershell
mise run run-url -- --url "https://youtu.be/kkqng8BDOZU"
```

本地文件示例：

```powershell
mise run run-url -- --path "C:\Videos\demo.mp4"
```

## 5. 输出位置

默认输出目录（可在页面 / API 覆盖，归 300 部门）：

```text
C:\Users\FX\Projects\myBusiness\departments\300_内容研发与创意工厂\tests\outputs
```

每次任务会创建一个 job 子目录，避免并发覆盖：

- `job.json`（状态）
- `pipeline.log`（执行日志）
- `subtitles_zh.srt`
- `*_zh_hardsub.mp4`
- `segments.json` / `batches.json` / `translated.json` / `audio.wav`

job 运行记录同时保存在本项目的 `data/jobs/`。

## 6. API

- `POST /api/run`：`{ "video_path": "...", "output_dir": "...(可选)" }`
- `GET /api/jobs/{job_id}`：查询状态
- `GET /api/jobs`：最近任务列表

## 7. 说明

- 这是 MVP：本地单机、后台线程触发 Prefect Flow、文件状态落盘。
- 下一步可加：Prefect Server/UI、队列、重试策略面板、批量处理、通知。
- 旧的 n8n 目录（`Software\n8n`）与 P0-5 n8n 工作流导出已删除；本目录是唯一执行入口。
