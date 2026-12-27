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
- [x] 对照与上报（2026-12-23）：官方上游 build 13642（commit `b580dc116`，预编译 win-cuda-13.5）同序列（文本→图像，默认缓存）未崩溃、图像正确返回，判定崩溃为 Comni fork 服务器（版本 `74 (4d28373)`）的跨请求前缀缓存复用 bug；已在 tc-mb/llama.cpp-omni 提交 issue #205（`cache_prompt=false` 两轮循环验证附后）；上游同 commit 源码亦已在本机自行编译成功（367/367）作为佐证二进制来源

### 阶段 3：能力隔离测试与常驻服务定版（循序渐进，一步一确认）

> 执行纪律：一步一测、测完汇报、确认后再走下一步；每步独立启动配置；失败即停并留证，不连带测下一步；标准接口与 omni 流式接口绝不在同一会话混用（阶段 2 崩溃教训：`omni_init` 清 KV 后标准接口复用旧缓存触发断言）。
> **2026-12-24 用户追加约定**：3.6 之后的测试全程保持全模态（omni）模式，**不重启服务**（当前实例 PID 24068，见 `2026-12-24-阶段3全模态实测记录.md`）；3.8 的串行验证改在全模态下做，不切标准模式。

#### 测试 3.0 基线启动
- **测什么**：服务干净启动、健康端点、空载显存/功耗/温度基线。
- **为什么测**：后续每步都要与干净基线对比；先排除“带着上一步残留状态测”这个干扰源。
- **怎么测**：全新进程启动（定版启动参数），不发业务请求；记录 `nvidia-smi` 与健康检查耗时。
- **期待效果**：`health` 返回 200，空载功耗在桌面级（约十余瓦量级 `[实测]` 先例），状态可重复。

#### 测试 3.1 纯文本隔离
- **测什么**：一句文本翻译请求（标准接口）。
- **为什么测**：确认语言层在干净状态下可用，作为后续一切对比的基准。
- **怎么测**：新会话第一个请求即文本；生成上限放足；记录耗时、token 速率、正文内容；请求后复查健康。
- **期待效果**：返回正确中文译文且服务存活、槽位回 idle。

#### 测试 3.2 图像隔离（标准接口）
- **测什么**：单张小图（data URL）的描述请求，作为会话第一个请求。
- **为什么测**：阶段 2 图像在文本之后发出导致连接中断，分不清是图像本身的问题还是状态污染。
- **怎么测**：全新进程（LLM+视觉投影器），首发图像请求，随后查健康与日志。
- **期待效果**：通过则描述与画面相符且服务存活；失败则可复现中断并留证——标准接口视觉据此定论。
- **执行记录（2026-12-23）**：混模式连续调用时服务崩溃（进程退出，日志停在图像请求处理开头，系统事件为 ucrtbase fastfail）。对照排除：双 mmproj 配置不是根因（测试1仍崩）、`--cache-reuse 0` 不是根因（测试2仍崩）；根因是该 fork 服务器的跨请求前缀缓存复用与多模态 token 插入冲突。修复：所有标准接口请求统一携带 `cache_prompt=false`，已验证文本→图像→文本→图像两轮循环稳定通过、服务存活 `[实测]`。后续流水线调用端必须保留此参数。

#### 测试 3.3 音频隔离（标准接口）
- **测什么**：3 秒短音频的 `input_audio` 请求，服务只挂音频投影器。
- **为什么测**：阶段 2 双投影器时日志只加载了视觉投影器，音频结论可能被配置掩盖，必须单挂复测才能定论。
- **怎么测**：全新进程（LLM+仅音频投影器），首发音频请求，看返回或报错原文。
- **期待效果**：通则返回转写；不通则报错原文存档——标准接口音频能力据此定论。

#### 测试 3.4 Omni 全组件初始化隔离
- **测什么**：`omni_init` 全组件挂载（LLM+APM+VPM+TTS+Token2Wav）本身。
- **为什么测**：后续一切流式测试的前提；先单独验证“挂得上、不崩”。
- **怎么测**：全新进程后只发初始化请求（TTS 开、单工），记录显存与模块加载日志，不发预填充。
- **期待效果**：返回成功，显存达全组件量级（约 13GB `[实测]` 先例），健康仍 200。

#### 测试 3.5 Omni 单步音频
- **测什么**：初始化后只预填充 1 个 1 秒音频切片，解码一次。
- **为什么测**：阶段 2 首步解码输出重复乱码，需隔离到单步分清是喂法问题还是解码语义问题。
- **怎么测**：单步执行，记录 SSE 内容与 listen 状态；设空闲超时，超时即记录部分结果。
- **期待效果**：输出与音频内容相关的文本为通；乱码/无输出则留证，流式批量语义不可用据此定论。
- **执行记录（2026-12-23）**：首测单步输出重复乱码循环（token 5417，6528 字符）。对照 Comni 官方 worker 协议修正后复测通过，正确流程为：`omni_init` 必须带 `voice_clone_prompt`/`assistant_prompt` → 调 `/v1/stream/break` + `update_session_config` 下发会话提示与采样 → 音频与文本指令分开预填充（`cnt` 从 0 起）→ 解码带 `round_idx` 与 `length_penalty`。裸音频直喂（无提示、无指令）是乱码主因。修正后 10 秒窗音频单步解码 1.7 秒得到正确逐字转写，TTS 产出 3 个 wav `[实测]`。

#### 测试 3.6 Omni 单步图像
- **测什么**：新初始化会话中预填充“静音 1 秒 + 一帧画面”，解码一次。
- **为什么测**：标准接口视觉已失败，视觉能力只能走 omni 流式路验证。
- **怎么测**：单步执行，记录解码文本与画面内容是否相符。
- **期待效果**：描述对得上画面为通；对不上或无输出则留证。
- **执行记录（2026-12-24）**：**通过** `[实测]`。干净重启服务（`--ctx-size 4096 --n-gpu-layers 99 --repeat-penalty 1.05 --temp 0.7`，空载 6.8GB / 8.1W / 33℃）后按 3.5 协议 `omni_init` → `break` → `update_session_config` → 分开预填充静音 1s wav（cnt=0）+ 自绘蓝天草地红房子／太阳／树场景图 640×480（cnt=1）+ 文本指令（cnt=2）→ `decode` 单步（5.52s，10 个 SSE 事件，正常 `stop`）。解码正文：“It is a simple image showing that there's sky, ground, some green trees, a house, and the sun. The color of this picture uses red, blue, yellow and other colors. There are three white squares on one side of it which appear to be windows. I see a circle in front as well. The image looks like an animation or cartoon style.” 主体元素（天空、草地、树、房子、太阳、卡通风格）均与画面相符；细节计数略有偏差（两扇窗说成三块白方块），不影响视觉通路判定。测试后 `/health` 200。脚本：`scripts/llama/test_3_6.py`；完整数据与原文见 `2026-12-24-阶段3全模态实测记录.md` 与 `tests/llama_omni_3_6_result.json`。

#### 测试 3.7 语音输出机械验证
- **测什么**：测试 3.5/3.6 中若模型产生说话内容，检查 TTS 输出 wav 的数量、时长与音量。
- **为什么测**：全组件挂载不等于语音链路真通；先验证机械产出（不评音质）。
- **怎么测**：扫描输出目录 wav 文件，用 `ffprobe` 看时长、ffmpeg 音量检测看是否静音。
- **期待效果**：wav 时长大于 0 且非静音为机械通；内容若为乱码循环则如实记录“机械通、内容废”。
- **执行记录（2026-12-24）**：**机械通** `[实测]`。测试 3.6 同会话产出 26 个 wav（`round_000/tts_wav/wav_0..25.wav`），总时长 25.44s，单个 0.6–1.0s；全部 26/26 非静音（mean -23~-35 dB，max -8~-19 dB，无乱码死循环特征）。未做主观音质/内容评测。明细见 `2026-12-24-阶段3全模态实测记录.md` 与 `tests/llama_omni_3_7_result.json`。

#### 测试 3.8 会话重置与串行
- **测什么**：同模式下重复初始化是否安全；连续多轮会话的串行稳定性。
- **为什么测**：常驻服务要连续接任务，必须先证明同模式重置不崩、连续调用不冲突。
- **怎么测**（2026-12-24 调整为全模态单实例、不重启）：分两小步做——先在当前全模态实例上重复 `omni_init` 再单步解码；再连续发两轮完整 omni 会话（各自初始化+预填充+解码）看是否按序完成、无 5xx。
- **期待效果**：重置成功无崩溃；连续会话按序完成无 5xx。
- **执行记录（2026-12-24）**：**通过** `[实测]`（同一 PID 24068 全模态实例，全程不重启、不切标准接口）。重复 `omni_init` + 单步解码（4.04s / 0.89s）正确输出 “This simple drawing shows a red house, green field, and tree under blue sky with yellow sun.”；随后连续两轮完整 omni 会话分别正确回答房子颜色（red）与太阳（bright yellow sun），各步均 200、测后 `/health` 200。脚本 `scripts/llama/test_3_8.py`，明细见 `2026-12-24-阶段3全模态实测记录.md` 与 `tests/llama_omni_3_8_result.json`。

#### 测试 3.9 空闲常驻
- **测什么**：服务空载放置 10 分钟的功耗、温度、显存变化。
- **为什么测**：验证“常驻待命费不费电”这个实际疑虑，用数据说话。
- **怎么测**：在当前全模态常驻实例上每 2 分钟采样一次 `nvidia-smi`，前后各查一次健康（不重启）。
- **期待效果**：功耗维持低位（<20W 量级）、温度平稳、显存不增长。
- **执行记录（2026-12-24）**：**通过** `[实测]`（同一 PID 24068 全模态实例，不重启，10:31:38–10:41:38 每 2 分钟采样）。6/6 次 `/health` 200，功耗 7.58–7.83 W，温度 31.36→32.23 ℃（+0.87 ℃），显存 15387→15388 MiB（+1 MiB，无增长）。脚本 `scripts/llama/test_3_9.py`，明细见 `2026-12-24-阶段3全模态实测记录.md` 与 `tests/llama_omni_3_9_result.json`。

#### 3B 常驻服务定版（能力测试通过后）
- [x] 编写 Windows 启动/停止脚本（放 `scripts/llama/`，沿用现有 start/stop 模式）：定版二进制、GGUF 组件集、端口、上下文长度、GPU 层数参数
  - `scripts/llama/start-llama-omni.ps1`：定版参数 `--host 127.0.0.1 --port 19080 --model C:\Users\FX\Models\MiniCPM-o-4_5-gguf\MiniCPM-o-4_5-Q4_K_M.gguf --ctx-size 4096 --n-gpu-layers 99 --repeat-penalty 1.05 --temp 0.7`；全模态组件由 `omni_init` 从 `model_dir` 挂载（APM/VPM/TTS/Token2Wav），PID 文件 `C:\Users\FX\Software\llama.cpp\logs\llama-omni-19080.pid`，日志 `omni-19080.log` / `omni-19080.err.log`。2026-12-24 实测对运行中的 PID 24068 返回 `ALREADY RUNNING` 且未重启 `[实测]`
  - `scripts/llama/stop-llama-omni.ps1`：只停 PID 文件或端口绑定且可执行路径匹配定版二进制的进程，不误杀其他端口实例；已通过 PowerShell 语法解析（未执行，保留当前服务）`[实测]`
- [x] 健康检查与就绪等待逻辑、单实例串行（FIFO）行为定版
  - 启动脚本轮询 `/health` 最多 120s（2s 间隔），健康后再静置 2s 等待内部 warmup 收敛；随后读 `/props` 打印 `total_slots`、`n_ctx`、`build_info`
  - 单实例：PID 文件 + 端口所有者双检，健康实例不重启；异常实例须显式 `-Force` 才停止
  - 串行：服务 `total_slots=1`（`/props` 实测），天然单槽 FIFO；标准/omni 两模式不混用（模式切换须由 stop + start 完成）
  - 注：`/props` 的 `modalities.vision/audio` 在启动阶段为 `false` 属该 fork 预期行为，全模态是在 `omni_init` 时挂载的 `[实测]`
- [x] 空闲功耗与显存占用实测结论回填本计划与环境基线表
  - 空载（启动后）：6.8 GB / 8.10 W / 32.97℃；全模态常驻 10 分钟（3.9）：15.387–15.388 GB / 7.58–7.83 W / 31.36→32.23℃，无显存增长
  - 已同步 `事实核查规约.md` 环境基线表（2026-12-24）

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

---

## 七、经验记录（问题与解决方案）

> 2026-12-22/23 测试全过程沉淀；可复用操作手册见 `skills/minicpm-o-llamacpp-deploy/SKILL.md`。

| # | 问题与现象 | 根因 | 解决方案与验证 |
|---|---|---|---|
| 1 | 下载极慢（约 0.4MB/s），先误判为下载源慢 | 本地 Wi-Fi 最后一跳差：接收速率仅 13Mbps、信号 -71dBm、网关 ping 丢包 30% | 改有线（1Gbps）：网关延迟 <1ms、下载提速 10 倍。教训：先查 `netsh wlan show interfaces` 判别假设 |
| 2 | PyTorch 路线 GPTQ 加载连环报错（缺 optimum、缺 gptqmodel/auto-gptq） | transformers 4.51 的 GPTQ 量化器依赖链未装齐 | 依次装 `optimum==1.25.1` + `gptqmodel==4.2.5`（`--no-build-isolation`），并补其漏装依赖 `logbar==0.0.4`、`tokenicer==0.0.5`、`device-smi==0.4.1`、`random_word==1.0.13`；`tokenizers` 必须压回 `0.21.4`（4.51 要求 <0.22） |
| 3 | GPTQ 模型生成时 `TritonMissing` | gptqmodel torch 后端在 `dequantize` 上用了 `torch.compile`，Windows 无 Triton | `torch._dynamo.config.disable = True` 走 eager；代价是慢速反量化（约 2.3 tok/s），仅作回退路线 |
| 4 | 20 秒视频请求被 8192 上下文截断（图像切片过多） | 视觉切片 token 吃满上下文 | 字幕场景按时间窗切段（约 10 秒窗）；视觉输入控制在小图 |
| 5 | 生成莫名其妙慢 20+ 分钟 | 模型默认 `num_beams=3`（其 `prepare_generation_config` 默认值） | 调用时显式 `num_beams=1` |
| 6 | 标准接口文本→图像（或反之）连续调用必崩（进程被系统终止，日志停在图像请求开头，ucrtbase fastfail） | Comni fork 服务器的跨请求前缀缓存复用与多模态 token 插入冲突 | **所有标准请求统一带 `cache_prompt=false`**；已验证文本→图像→文本→图像两轮循环稳定（同实例不重启）；已提 issue tc-mb/llama.cpp-omni#205。排除项：双/单投影器配置、`--cache-reuse 0` 均无效 |
| 7 | 标准接口音频输入报 500 `audio input is not supported` | 该服务器的标准对话接口不支持音频挂载（音频投影器启动参数不被加载，日志为证） | 音频必须走 omni 流式接口（见下）；不要在标准接口上反复试音频参数 |
| 8 | 标准接口本地图片路径报 500 `Invalid image_url.url value` | 服务器拒绝本地文件路径 | 图像用 base64 data URL（或给服务器 `--media-path` 授权目录） |
| 9 | omni 解码输出重复乱码（token 5417 “nbsp/bsp”死循环，喂给 TTS 产出 296 个乱码语音文件） | 调用协议错误：缺系统提示、缺会话配置、音频无任务指令直喂 | 按官方 worker 协议：`omni_init` 带 `voice_clone_prompt`+`assistant_prompt` → `break` + `update_session_config` → 音频/文本指令分开预填充（`cnt` 从 0 起）→ 解码带 `round_idx`+`length_penalty`。修正后 10 秒窗音频 1.7 秒解码出正确逐字转写 `[实测]` |
| 10 | 双工流式同步调用死锁（客户端等解码结束、服务端等下一段预填充，互等近一小时） | 双工是实时对话语义，需并发喂入+消费（官方 worker 的并发架构） | 批量转写用单工（`duplex_mode=false`）的会话协议（见第 9 条）；双工仅用于实时对话场景 |
| 11 | `omni_init` 后紧接着发标准请求触发断言崩溃（`pos_min == -1`，server.cpp:3821） | 两种模式共用同一实例的缓存状态互相污染（官方 worker 在模式切换时整进程重启） | 标准模式与 omni 模式不混用；模式切换 = 重启服务进程 |
| 12 | 上游 llama.cpp 在 Windows 上 CUDA 构建连环失败（找不到 cudart、宿主编译器被 MinGW 抢、原生架构检测不到 GPU、MSBuild 认不到 Toolkit 目录） | PATH 被 MinGW 工具链污染 + CMake/生成器默认行为叠加 | 可用路线：目录联接 `C:\cuda128` 绕空格、显式 `-DCUDA_CUDART=...cudart.lib`、显式 MSVC `cl.exe` 宿主编译器、显式 `-DCMAKE_CUDA_ARCHITECTURES=120a-real`、生成器用 Ninja + `vcvarsall` 环境（MSBuild 生成器因 `CudaToolkitDir` 为空不可用）；已验证构建成功（367/367） |
| 13 | 结论被纠正两次（GGUF 路线、Windows 解码上限） | 把旧版本/局部环境结论泛化 | 执行《事实核查规约》：版本绑定、证据分级、否定结论先反证搜索 |

> 环境操作手册（启动参数、协议序列、故障速查）见 `skills/minicpm-o-llamacpp-deploy/SKILL.md`，后续部署与调用以 skill 为准。
