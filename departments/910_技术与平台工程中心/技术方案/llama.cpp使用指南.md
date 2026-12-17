# llama.cpp 使用指南（910 运维版，2026-12-17）

> **适用范围**：本机本地小模型推理（ECO 档 CPU）。正式选型结论见《P0实测记录-20261217》，选型原则自即日起只看四件事：**能下载、能加载使用、速度、冻结测试集质量**，规模大小不是目标（小而好用优先）。商用授权仅记录来源，不作本阶段筛选门槛，正式上线前再由 030 复核。

---

## 一、当前已装资产（实测）

| 对象 | 位置 | 版本/大小 |
| :--- | :--- | :--- |
| llama.cpp CPU 二进制 | `Software\llama.cpp\b13409\cpu\llama-server.exe` | build 13409（1.2.0-dev），26.26 MiB 包 |
| 模型 1（已删除） | `Software\llama.cpp\b13409\models\LFM3-1.7B-Q4_K_M.gguf` | 曾下载 1,099,627,776 B（SHA256 `5ba1edf4…857bf`）；2026-12-17 因质量淘汰按用户指令删除本地文件，基准记录保留在 P0 实测记录 |
| 模型 2（当前首选） | `Software\llama.cpp\b13409\models\NVIDIA-Nemotron-3.5-Bolt-E4B-Q8_0.gguf` | 8,003,720,576 B，SHA256 `0c0a29a1…972e` |

CUDA 版未下载（显卡关闭，留待 P1-0 开卡时同版补装）。模型是本机常驻服务用的文件，**不要**被其他服务重复下载多份；换模型只换 `-m` 指向并重启服务。

> **视觉能力核查（2026-12-17）**：当前首选 Nemotron Bolt E4B 的 **GGUF 本地版不能识图**——HF 元数据为 `text-generation`、仓库无视觉投影文件（mmproj），llama.cpp 只能文本推理。上游 BF16 原模型为 Gemma4 多模态架构（含 processor 与 image-text-to-text 标签），但 NVIDIA 官方卡的 Inputs/Outputs 写明为 Text/Text，官方部署示例亦显式将 image/video/audio 上限设为 0；即上游发布口径同样按纯文本部署。日后如需识图，须另行选带 mmproj 的 VLM 模型（如 Gemma 系多模态 GGUF）单独建项测试，不能用本权重凑数。
> **为何本轮没选 Gemma 多模态（复盘）**：①本轮任务定义是字幕文本翻译，验收只测文本，视觉不在需求内；②候选发现范围是三家作者「最新 8 条」元数据扫描，Gemma 仓未进该截面——属漏检而非比选淘汰；③Nemotron Bolt 本就是从 Gemma-4-E4B-it 后训练出的文本强化版，在冻结文本测试集上达标。Gemma4-E4B-it GGUF（Q4_0 4,378.1 MiB + mmproj Q8_0 533.9 MiB，pipeline `any-to-any`，ggml-org 官方仓有现货）已补录为视觉候选，是否建项由总裁办按视觉需求决定。

## 二、模型从哪里来、怎么下

全部来自 HuggingFace 官方转换组织 `ggml-org` 的公开 GGUF 仓（直链 resolve 路径），也可用一个命令试下到缓存（`llama serve -hf ggml-org/LFM3-1.7B-GGUF`），但常驻生产一律显式文件 + `-m` 路径，不用隐式缓存：

```powershell
# 模型 1（示例，另一模型同理替换文件名）
curl.exe -L -o "C:\Users\FX\Software\llama.cpp\b13409\models\LFM3-1.7B-Q4_K_M.gguf" `
  "https://huggingface.co/ggml-org/LFM3-1.7B-GGUF/resolve/main/LFM3-1.7B-Q4_K_M.gguf"

# hf CLI 等价下法（只下单个量化文件）
hf download ggml-org/LFM3-1.7B-GGUF LFM3-1.7B-Q4_K_M.gguf --local-dir "C:\Users\FX\Software\llama.cpp\b13409\models"
```

下载后核三样：文件字节数、SHA256、能不能被 `llama-server` 加载（第四节健康检查）。

## 三、常驻内存是怎么回事（实测口径）

`llama-server` 是常驻进程：启动时把 GGUF 权重以内存映射（mmap）方式挂进进程，权重页随推理访问逐步留在系统 RAM 里；进程不退出，模型就一直「住」在内存里，后续请求不再重复加载；停进程即释放。

实测（Nemotron Q8_0，`-c 8192`，刚起服务、尚未推理）：

- 工作集（Working Set）：**5,194 MB**（含 mmap 文件页，真实占用以此为准看待）；
- 私有内存（Private）：仅 676 MB（mmap 文件页不计入私有提交，别被这个数字误导）。

另有两块开销随参数涨：上下文 KV cache（`-c` 越大越多，8192 已够字幕分批用）；多 slot 并发时每条 KV 独立。切换模型 = 停旧服务 + 起新服务（权重文件不同时常驻两个大模型，内存叠加）。

## 四、启停与健康检查（当前可用命令）

```powershell
# 启动（ECO 档：CPU 8 线程；后台常驻，日志重定向到 logs）
$base = 'C:\Users\FX\Software\llama.cpp\b13409'
$srv = Start-Process -FilePath "$base\cpu\llama-server.exe" `
  -ArgumentList @('-m',"$base\models\NVIDIA-Nemotron-3.5-Bolt-E4B-Q8_0.gguf",'--host','127.0.0.1','--port','8080','-c','8192','-t','8','--temp','0.2') `
  -WorkingDirectory $base -RedirectStandardOutput "$base\logs\server.log" -RedirectStandardError "$base\logs\server.err.log" -PassThru -WindowStyle Hidden

# 健康检查（2 秒轮询，起来很快；返回 200 {"status":"ok"}）
curl.exe http://127.0.0.1:8080/health
curl.exe http://127.0.0.1:8080/v1/models

# 停止（只停自己起的那个 PID，别误杀其他进程）
Stop-Process -Id $srv.Id -Force
```

参数要点：`--host` 必须绑 `127.0.0.1`（只本机）；`-t` 是 CPU 线程（ECO 档 8，P1 再测 16）；GPU 档位为未来 `-ngl 999`（开启显卡后另行验证，本指南不启用）。P0-3 的启停脚本（`start-llama.ps1` 等）仍待建，本节命令即其雏形。

## 五、调用方式（任何本机服务通用）

OpenAI 兼容接口，模型名填 `local` 即可（与文件名无关）：

```python
import json, urllib.request

payload = {
    "model": "local",
    "messages": [
        {"role": "system", "content": "你是字幕翻译助手，只输出编号译文行。"},
        {"role": "user", "content": "…待译行（编号. 原文）…"},
    ],
    "temperature": 0.2,
    "stream": False,
    "max_tokens": 2048,
    "chat_template_kwargs": {"enable_thinking": False},  # 见第六节，逐模型验证后保留
}
req = urllib.request.Request(
    "http://127.0.0.1:8080/v1/chat/completions",
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json"})
resp = json.loads(urllib.request.urlopen(req, timeout=300).read().decode("utf-8"))
print(resp["choices"][0]["message"]["content"])
```

**分工定位（重要，DB-20261217-09）**：本地常驻模型的定位是**云端预处理层**——先在本地把信息与提示词梳理结构化、把图片/音视频内容做成云模型易消费的输入（要点、标签、精选片段），再经 LiteLLM 发往云端主力，往往更精准且敏感原文不出本机；短文本翻译/清洗/分类等小任务也可直接在本地完成。云端统一入口是本机已有的 **LiteLLM 代理**（`Software\litellm`，配置在 `Projects\ai-hub\config\litellm.yaml`，端口 4000）：后续给它加一个指向 `http://127.0.0.1:8080/v1` 的本地 deployment 后，其他服务既可直连本地（调试/底线），也可经 LiteLLM 按模型名统一路由（该配置由 ai-hub 项目归属方确认后改，本指南不擅改）。多模态候选队列与无审查变体的同台实测规则见定版 DB-20261217-09。

## 六、思考模式：为什么关、关了有什么影响（实测）

**关之前（LFM3 默认）**：模型先生成一大段内部推理再给正文。字幕批任务里推理没有出口——20 行一批用 2048 token 上限时，思考吃光全部额度、正文为空（实测：58.9 秒、完整率 0/20）；两行小测试也同样被思考截断。本质原因：推理 token 是串行生成的（本机约 36 tok/s），每多想 1000 token 就多等约 28 秒，还占输出预算。

**关掉之后**（请求带 `chat_template_kwargs: {"enable_thinking": false}`）：同一模型 20 行 **11.7 秒、完整率 20/20**，单行小测试 0.8 秒出规范译文。

**关掉的影响（不要绝对化）**：

- 对字幕这类短、确定性映射任务：格式服从与速度大幅改善，质量变化主要来自模型本身能力（LFM3 的 2 处重大误译在两种模式下都源于能力而非思考开关——开思考时根本没产出可评的正文）；
- 对需要斟酌的长难句、歧义、跨行指代：思考可能有帮助，关掉可能略降质量；
- 正确用法是**分模型验证**：送进字幕流水线前必须用冻结测试集 A/B（开/关各跑一遍比完整率、重大误译与耗时），再定该模型该任务的开关。Nemotron 本次测试即在关思考参数下通过。

## 七、性能与选型口径（本阶段）

性能只认实测三项：启动到健康检查、固定测试集墙钟、输出 token 速率。当前首选 Nemotron（48.3s/20 行，质量达标）；若后续批量场景嫌慢，候选队列按周扫补录小模型（Qwen3-0.6B 仅作速度基线、尚未下载），仍走同一冻结测试集，不为体积大而换、只为「好用」而换。300 的代译基线未填报前，速度划算与否只给定性结论，不宣称净节省。

## 八、常见故障速查

| 现象 | 首查 |
| :--- | :--- |
| 正文为空、耗时整分钟 | 思考模式吃光 `max_tokens`——加 `enable_thinking:false` 或调大上限并核对 `reasoning_content` |
| 连接拒绝 | 服务未起或端口被占（先查 8080 占用进程，别盲杀）；看 `logs\server.err.log` |
| 截断/乱码 | 上下文 `-c` 不够或单批行数过太（字幕批控制在约 40 行内，见技术方案接口契约） |
| 速度骤降 | 线程数与后台负载；ECO 档先确认仍是 CPU 档（日志选档理由），GPU 档需人工开卡另行验证 |
