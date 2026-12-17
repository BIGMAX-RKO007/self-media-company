# 讨论纪要：Projects 与 Software 目录边界及 llama.cpp 归类

> **日期**：2026-12-17
> **主责部门**：910 技术与平台工程中心（资源分配与目录治理）
> **协同部门**：无（全集团各部门在使用中遵守此边界）
> **状态**：已定版，登记 DB-20261217-02
> **实际路径说明**：`C:\Users\FX\Projects`（工程类）与 `C:\Users\FX\Software`（软件类），Windows 大小写不敏感；注意与本仓库目录 `C:\Users\FX\project`（单数，自媒体公司组织仓库）区分，勿混淆。

---

## 一、议题

用户将 FX 目录下的 `Projects` 与 `Software` 两个文件夹交给 910 做资源分配，并给出分类口径，要求判定 llama.cpp 属于哪一类。

## 二、现行实况核对（2026-12-17）

- `Projects` 下已有数十个工程目录（ai-hub、cloudflare-infra、github-infra、Kovio、medusa 等），以自研代码/二次开发为主，符合工程类定位；
- `Software` 下已有 aria2、cloudflared、gh、n8n、ComfyUI、litellm、ttyd 等官方软件本体，符合软件类定位（个别如 ComfyUI 的自研节点部分属边界案例，见第三节判定法）。

## 三、边界定义（定版）

判定一个对象归哪边，只问三个问题（任一为「是」即归 Projects，全否归 Software）：

1. 是否需要修改/长期维护**我们自己的代码**（二次开发、框架、模板、胶水脚本）？
2. 是否存在脱离官方发布物的**自研源码**？
3. 更新是否**不能**简单跟随官方更新（跟官方更新会冲掉我们的改动）？

- **Projects（工程类）**：放二次开发、框架、模板、自研脚本与集成胶水代码。更新靠我们自己的版本管理（Git）。
- **Software（软件类）**：放不做二次开发的官方软件，只改配置文件或启动参数，采用官方更新（固定版本、整目录替换升级）。含其消费的模型/资源文件（非代码）。
- 混合体拆开归类：官方本体进 Software，自研部分进 Projects，Projects 通过配置/参数驱动 Software（ComfyUI 本体在 Software、自研节点与工作流模板在 Projects，即为此例）。

## 四、llama.cpp 归类结论

| 对象 | 归类 | 理由 |
| :--- | :--- | :--- |
| llama.cpp 官方二进制（CPU+CUDA 双版） | **Software** | 目标用法是官方预编译包、只改启动参数与配置、跟官方版本整目录更新，三问全否 |
| GGUF 模型文件 | **Software**（资产，非代码） | 是软件消费的数据资产，随软件目录版本化管理，不进入任何代码仓库 |
| 启停/自检脚本（start/stop/test-llama.ps1） | **Projects** | 我们自研的运维胶水代码，需自己维护版本 |
| video-subtitler 翻译客户端改造 | **Projects**（300 skill，主副本在组织仓库 `project/`） | 自研业务代码，归 300 skill 管理，910 只定接口契约 |

目录落点（llama.cpp）：`C:\Users\FX\Software\llama.cpp\<version>\{cpu,cuda,models,config,logs}`；启停脚本实施时落 `C:\Users\FX\Projects\llama-runtime\scripts\`，组织仓库 `departments/910/scripts/llama/` 仅存文档指针与脚本主副本备查（实施阶段创建）。

## 五、910 的治理职责（定版）

1. 维护两目录的归类判定，新软件/新工程入盘先过三问判定再建目录；
2. Software 类统一执行「官方更新、固定版本、配置管理」：记录版本号与来源，升级整目录替换并回归验证，配置单独备份；
3. Projects 类统一执行「Git 版本管理、与官方上游定期对齐」；
4. 定期巡检两目录，混合体督促拆分或补登记，避免边界漂移。

## 六、对既有方案的修正

910《本地推理底座 llama.cpp 技术方案》原安装路径 `C:\Users\FX\.local\llama.cpp\` 已同步改为 `C:\Users\FX\Software\llama.cpp\`，与本定版一致。
