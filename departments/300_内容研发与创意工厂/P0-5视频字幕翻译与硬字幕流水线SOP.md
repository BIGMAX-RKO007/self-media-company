# 300部门 P0-5 视频字幕翻译与硬字幕烧录工作流标准作业指导书 (SOP)

> **版本**：v1.0  
> **部门**：300_内容研发与创意工厂  
> **主题**：从视频输入到硬字幕成片及关键帧抽取的全链路标准化流程说明  

---

## 一、 流程概述 (Input to Output Pipeline)

本项目构建了针对多媒体测试视频（如 Flutter 窗口化英文测试视频 `flutter_windowing_en.mp4`）的自动化全链路处理流水线：
1. **输入 (Input)**：原始外语视频文件。
2. **核心步骤 (Processing)**：
   - 音频抽取与 Whisper 语音转写（产生带时间戳的原文片段）。
   - 本地大模型（Llama）智能翻译与行业术语对齐（生成中文翻译及 SRT 字幕）。
   - FFmpeg 硬件/软件级硬字幕高效烧录。
   - 均分关键帧抽样校验。
3. **输出 (Output)**：中文字幕文件、硬字幕高清 MP4 成片、以及多张等间隔验证帧。

---

## 二、 全流程步骤详解

### 步骤 1：准备输入文件
- **源视频路径**：`project/departments/300_内容研发与创意工厂/tests/videos/flutter_windowing_en.mp4`
- **操作要求**：确保视频格式支持，音频清晰。

### 步骤 2：语音转写 (Transcription via Faster-Whisper)
- **脚本/引擎**：Faster-Whisper (`base` 模型，CPU int8 量化)。
- **输出物**：时间轴分段及原始文本。

### 步骤 3：智能翻译与术语对齐 (Translation via Llama)
- **脚本**：`project/departments/300_内容研发与创意工厂/scripts/translate_llama.py`
- **翻译规范**：
  - 核心行业术语（如 `Flutter`, `Windowing` 等）保持英文。
  - 其余文本翻译为流畅、规范的中文。
- **输出物**：中文字幕文件 `project/departments/300_内容研发与创意工厂/tests/outputs/flutter_subtitles_zh.srt`。

### 步骤 4：硬字幕烧录 (Hardsub Burning via FFmpeg)
- **脚本**：`project/departments/300_内容研发与创意工厂/scripts/burn_hardsub.py`
- **关键技术点**：采用临时 SRT 文件机制，完美解决 Windows 平台下中文路径及特殊字符转义问题。
- **输出物**：硬字幕成片 `project/departments/300_内容研发与创意工厂/tests/outputs/flutter_windowing_zh_hardsub.mp4`（约 2.76 MB）。

### 步骤 5：验证帧抽取 (Verification Frames Extraction)
- **操作**：按视频总时长均分等间隔抽取 7 张关键帧。
- **输出目录**：`project/departments/300_内容研发与创意工厂/tests/outputs/frames_hardsub_7/`
  - `hardsub_7_1.jpg` ~ `hardsub_7_7.jpg`

---

## 三、 产出资产清单汇总

| 资产类别 | 文件路径 | 描述 |
| :--- | :--- | :--- |
| **源视频** | `project/departments/300_内容研发与创意工厂/tests/videos/flutter_windowing_en.mp4` | 原始输入视频 |
| **中文字幕** | `project/departments/300_内容研发与创意工厂/tests/outputs/flutter_subtitles_zh.srt` | 最终生成的中文 SRT 字幕 |
| **成片视频** | `project/departments/300_内容研发与创意工厂/tests/outputs/flutter_windowing_zh_hardsub.mp4` | 带硬字幕的成品视频 |
| **校验抽帧** | `project/departments/300_内容研发与创意工厂/tests/outputs/frames_hardsub_7/` | 7 张均分验证截图目录 |
