# 讨论纪要：以 llama.cpp 替代 Ollama 作为本地推理引擎

> **日期**：2026-12-17
> **主责部门**：910 技术与平台工程中心
> **协同部门**：300 内容研发与创意工厂（首个使用方：字幕翻译）、100 数字情报与 AI 中台（模型选型/效能评估协同）
> **状态**：方向已定；技术方案 v2 已落盘于 `技术方案/2026-12-17-本地推理底座llama-cpp技术方案.md`（含硬件实测、GPU 灵活配置、接口契约、成本门禁与验收标准）；**实施暂缓，待用户明确指令**

---

## 一、议题

用户已卸载 Ollama（主观原因：觉得不好用），拟改用「据说 Hugging Face 推荐的 LLM.cpp」作为本地模型运行时，服务于 video-subtitler 的翻译环节（原脚本调用 `http://127.0.0.1:11434/api/generate`，模型 `lfm3-omni`）。该事项归哪个部门负责？

## 二、名称校正与事实核查

- 正确名称是 **llama.cpp**（不是 LLM.cpp），官方仓库 `ggml-org/llama.cpp`，定位为「LLM inference in C/C++」，基于 GGUF 格式与 ggml 库，139k+ stars；
- 官方 README 明确支持两条路径：`llama cli -hf <HF 模型>` 直接从 Hugging Face 拉取 GGUF 模型运行；`llama serve -hf <模型>` 启动 **OpenAI 兼容 API 服务**（`/v1/chat/completions`）；
- HF 为 llama.cpp 发布了 v1.0.0 专门博文（`huggingface.co/blog/ggml-org/llama-cpp-v1`），其 GGUF 模型生态主要托管在 HF——用户所说「Hugging Face 推荐」基本属实，准确表述是：HF 是 GGUF 模型的主要分发与文档生态，llama.cpp 是其推荐的本地推理运行时之一；
- 关系提示：Ollama 本身也是在 llama.cpp 之上做的封装层。切换等于去掉一层封装，直接用更底层的组件，参数可控性更强，但运维（拉模型、起服务、管进程）需自己负责。

## 三、归属判定

- 主责 **910**：910《部门指南》职责 4「AIGC 生产工具链」与职责 6「平台工程与数据底座」覆盖本地模型运行时的选型、部署与维护；这是基础设施决策，不属于内容制作部门；
- 使用方 **300**：字幕翻译是首个接入场景，只提需求（延迟、质量、语种）不选引擎；
- 协同 **100**：模型效果（翻译质量/速度）评估口径与其 AI 中台职责相关，负责验收标准建议。

## 四、迁移方案（待实施）

1. **装机**：用官方 Windows 安装方式（`llama.app` 的 PowerShell 安装脚本，见仓库 README），或下载预编译 release（含 CUDA 构建）；
2. **选模型**：从 HF 拉取适当体积的中文/多语 GGUF 模型（先小模型验证链路，再按质量与本机内存/GPU 情况放大；注意 2026-12-17 实测 `nvidia-smi` 无响应，GPU 路径需先修复驱动，否则先走 CPU 量化模型）；
3. **起服务**：`llama serve -hf <模型>` 监听 8080，提供 OpenAI 兼容接口；
4. **改脚本**：将 `departments/300_.../skills/video-subtitler/scripts/subtitle_pipeline.py` 中 `translate_segments_ollama()` 替换为调用 `http://127.0.0.1:8080/v1/chat/completions`（保留函数名或更名为 `translate_segments_llama`，同步更新注释与调用说明），并把该变更同步到运行时副本 `C:\Users\FX\.agents\skills\video-subtitler\`；
5. **验收**：用一条短视频实测「下载→听写→llama.cpp 翻译→写 SRT→压制」全链路，记录耗时与译文抽样质量，结论回填本纪要。

## 五、与 Ollama 的取舍（备查）

| 维度 | Ollama | llama.cpp（llama serve） |
| :--- | :--- | :--- |
| 定位 | 封装层，开箱即用 | 底层运行时，参数全暴露 |
| 模型来源 | 自有仓库为主 | HF GGUF 生态，原生 `-hf` 拉取 |
| API | 自有 `/api/generate` + OpenAI 兼容 | 原生 OpenAI 兼容 `/v1` |
| 运维 | 省心但黑盒、可控性低 | 需自管模型/进程/参数 |
| 结论 | 用户已卸载，不再作为默认 | 作为 910 统一本地推理底座候选，先验证翻译场景 |
