# MiniCPM-o 4.5 llama.cpp 部署迁移计划（Todolist）

> **版本**：v1.0.0（2026-12-23，待审）
> **状态**：设计稿，未实施。审定后再开始执行。
> **目标**：以 Windows 原生 llama.cpp（CUDA）常驻服务，替换当前 PyTorch + gptqmodel 子进程架构（`omni_transcribe.py` / `omni_translate.py`），全模态模型完整多模态能力部署（音频+视觉），同一模型包办识别与翻译。流水线保持"一行命令"不变。

---

## 一、原则（定稿，不再讨论）

1. **用 llama.cpp 部署**：GGUF 路线是官方支持的端侧方案，部署方式更实用 `[官方]`。
2. **不用 WSL**：双系统（Windows + Linux）长期维护与协调成本不可控，单系统部署。
3. **Windows + 英伟达显卡**：在本机 Windows 上部署支持 Nvidia GPU 的 llama.cpp 服务，运行全模态模型（MiniCPM-o 4.5）。
4. **全模态能力完整保留**：部署形态支持音频+视觉完整多模态能力（含语音输出组件），不预设裁剪；当前字幕流水线只是首个落地场景，后续多模态能力按长远计划接入。
5. **入仓规约**：仓库只提交文档、代码、脚本；模型权重、构建产物、视频产物均不入仓（见根 `.gitignore`）。`[实测]`

---

## 二、现状基线（被替换对象）

| 项 | 现状 `[实测]` |
|---|---|
| 运行方式 | Prefect 任务以子进程调用 GPU venv 的 `omni_transcribe.py` / `omni_translate.py`（PyTorch + gptqmodel 4.2.5，eager 反量化） |
| 加载次数 | 每条命令加载模型 2 次（转写一次、翻译一次），用完退出释放显存 |
| 参考耗时 | antigravity 样本（81 秒）：转写 2m21s、翻译 2m23s、烧录 71s，全程约 6 分钟（2026-12-22 端到端验证） |
| 环境缺口 | 无 nvcc（CUDA Toolkit）、无 VS Build Tools、无 Triton；全部待补或绕开 |

---

## 三、目标架构

```
一条命令: uv run python -m p05_workflow.run_p05 --url "<链接>"
   │
   ▼  Prefect 流水线 (不变契约: segments.json → batches → translated.json → SRT → 烧录)
   │
   ├─ 下载 / 抽音频（16kHz wav）          [现有任务不动]
   │
   ├─ 转写+翻译: HTTP 调用常驻服务 ─────────┐
   │                                      ▼
   │        llama.cpp 服务进程 (Windows, CUDA 构建, 常驻)
   │        ├─ 模型: MiniCPM-o-4_5-Q4_K_M.gguf (4.68GB) `[官方]`
   │        ├─ 音频编码器: audio/MiniCPM-o-4_5-audio-F16.gguf (0.61GB) `[官方]`
   │        ├─ 视觉编码器: vision/MiniCPM-o-4_5-vision-F16.gguf (1.02GB) `[官方]`
   │        └─ 语音输出组件: tts/ + token2wav-gguf/（按服务模式需要加载）`[官方]`
   │        ├─ 串行处理（单实例 FIFO 语义由服务端保证）
   │        └─ 显存常驻约 5.3GB 权重，空闲功耗由显卡低频状态决定 `[推断]`
   │
   └─ 预处理 / 拼字幕 / 烧录 / 导出        [现有任务不动]
```

时间窗切段（约 10 秒/窗、窗界作时间戳）逻辑不变，仍在服务端调用层实现。

---

## 四、迁移 Todolist

### 阶段 0：资产准备（不改代码）
- [ ] 下载 GGUF 到仓库之外的模型目录（如 `C:\Users\FX\Models\MiniCPM-o-4_5-gguf\`）：全模态完整组件集——`MiniCPM-o-4_5-Q4_K_M.gguf`（LLM）+ `audio/` 音频编码器 + `vision/` 视觉编码器 + `tts/` 与 `token2wav-gguf/` 语音输出组件，不做预设裁剪
- [ ] 核对文件大小与官方元数据一致（HfApi `files_metadata`），记录校验结果
- [ ] 确认 PyTorch 现行路径保持可运行（回退基线），不做任何改动

### 阶段 1：Windows CUDA 构建工具链
- [x] 安装 VS Build Tools（含 C++ 生成工具）与 CUDA Toolkit：2026-12-23 已装 VS BuildTools 2022（17.14.47，VCTools+CMake 组件）与 CUDA Toolkit 12.8（12.8.93，sm120 需要 ≥12.8，驱动 617.42 支持）；已验证 `nvcc --version` 与 vswhere/MSVC 14.44 可用 `[实测]`
- [x] 克隆 llama.cpp 源码到仓库之外：上游 `ggml-org/llama.cpp` master（`b580dc1`）已克隆至 `Software\llama.cpp\omni-src`（参考用）
- [x] 定版（阶段 1 先行路线）：先用 Comni 预编译包验证（tc-mb/llama.cpp-omni Releases v1.0.22，Windows 安装包 538MB），自编译上游/fork 作为后备；最终定版依据阶段 2 音频实测 `[待验证]`
- [x] CUDA 二进制产出（预编译路线）：Comni 内置 CUDA 版 `llama-server.exe`（含 ggml-cuda/cublas DLL、自带 omni 流式接口）；已用阶段 0 的 Q4_K_M 模型实际启动验证：`/health` 200、显存约 6.8GB（日志在 `Software\llama.cpp\logs\omni-server-19080.*.log`）`[实测]`；自编译 CMake 构建未执行（工具链已就绪，需要时再编）

### 阶段 2：音频能力实测（决定接口形态）
- [x] 服务端标准接口实测（Comni 内置 omni fork 服务器，Q4_K_M + 视觉投影器）：纯文本对话可用（约 69 tok/s，思考内容占生成，关思考参数对该模板未生效）；音频输入不支持（服务端报错需 mmproj，挂音频投影器仍不通）；图像输入导致连接中断 `[实测]`
- [x] 服务端 omni 流式接口实测（全组件挂载：LLM+APM+VPM+TTS+Token2Wav，显存约 13.5GB）：`omni_init` 成功；按 1 秒切片预填充 antigravity 10–20s 音频：首段解码 140 秒只输出重复乱码并喂给 TTS（产出 296 个语音文件，内容同为乱码循环），第二段解码无输出流不关闭，第三段预填充超时——流式会话语义不适合批量转写，同步调用会死锁 `[实测]`
- [x] 命令行形态：Comni 安装包未带 `llama-omni-cli` / `llama-mtmd-cli`，未测；如需验证批量CLI模式，须自编译 tc-mb fork（工具链阶段 1 已就绪）`[待验证]`
- [x] 对照基线：同一样本 PyTorch 版 10 秒窗转写约 23 秒出正常英文文本；服务端文本约 69 tok/s `[实测]`
- [ ] 决策点（待定）：HTTP 两条路（标准接口音频不支持、流式接口批量转写不可用）均不通，仅剩自编译 fork 的 CLI 批量模式未验证——由负责人定夺“继续验证 CLI 或停在现行 PyTorch 路线”

### 阶段 3：常驻服务化
- [ ] 编写 Windows 启动/停止脚本（放 `scripts/llama/`，沿用现有 start/stop 模式）：CUDA 构建产物 + 上述两个 GGUF，端口、上下文长度、GPU 层数参数定版
- [ ] 健康检查端点与就绪等待逻辑验证；确认单实例串行（FIFO）行为
- [ ] 空闲功耗与显存占用实测（`nvidia-smi`），确认待命状态合理

### 阶段 4：流水线切换
- [ ] `config.py` 新增 llama.cpp 服务配置（URL/端口、GGUF 路径、启动脚本路径），引擎枚举新增 `llamacpp`
- [ ] 转写任务（`llamacpp` 分支）：调服务完成按窗音频转写，输出契约不变（`segments.json`）
- [ ] 翻译任务（`llamacpp` 分支）：同一服务纯文本翻译，输出契约不变（`translated.json`）
- [ ] 服务不可达时自动拉起（复用现有 `_ensure_llama_server` 模式，指向新启动脚本）
- [ ] 一行命令端到端验证：antigravity 样本 + 既往坏样本各跑一次，与 PyTorch 版质量和耗时对比，记录进测试记录

### 阶段 5：定版与清理
- [ ] 默认引擎切换为 `llamacpp`；PyTorch 路径保留为回退（`--engine omni`），不立即删除
- [ ] 更新 `p05-workflow/README.md` 与部门文档（工具清单、事实核查规约的环境基线表）
- [ ] 只提交代码与文档入仓并推送（权重/构建产物按 `.gitignore` 不入仓）；PyTorch GPU venv 的去留另行决策

---

## 五、验收标准（阶段 4 完成时）

1. 一行命令在 Windows 上独立完成全链路（下载→转写→翻译→烧录→导出），中间无人工协调步骤；
2. 转写与翻译均由同一 llama.cpp 常驻服务提供，模型只加载一次（服务启动时），无 8080 旧翻译服务依赖；
3. 全程不使用 WSL（Windows 单系统）；
4. 耗时不劣于现状基线（同一样本转写+翻译合计约 4m44s 为对比线），字幕质量经人工抽查可用。

---

## 六、待验证问题（实施时逐个销项）

| 问题 | 验证方法 | 归属阶段 |
|---|---|---|
| 上游 llama.cpp 对 MiniCPM-o 4.5 的音频支持程度 | 阶段 2 CLI + 服务端双形态实测 | 2 |
| llama.cpp-omni 分支与上游的差异及必要性 | 阶段 1 定版决策时比对官方文档 | 1 |
| Windows CUDA 构建的工具链版本组合 | 安装前核对官方 build 文档与驱动兼容性 | 1 |
| Q4_K_M 量化对转写质量的影响（vs Q8_0 8.11GB） | 同窗对照转写抽查 | 2 |
| 服务模式下音频请求格式与上下文长度 | 阶段 2/3 实测确定后写进配置 | 2–3 |

> 说明：本计划中 `[官方]` 为官方仓库/模型页原文，`[实测]` 为本机已跑数据，`[推断]` 与 `[待验证]` 为尚未验证的判断；实施中每销一项，即把对应结论回填本表并按《事实核查规约》同步环境基线。
