# Forma · 图生三维工作台

## 从 GitHub 恢复工程

仓库包含工作台、Blender 插件、两阶段采样、局部重拓扑、测试及版本锁。私有输入、PPT、密钥、历史任务、安装环境和模型权重不随仓库分发。文档中的历史报告链接和任务编号仅在对应运行目录仍存在时有效。

在 Windows PowerShell 中进入希望存放工程的父目录，使用新的空目录克隆。先按下文「Windows 工作台依赖」准备 Python、Node.js 和 tar。

```powershell
git clone --branch main https://github.com/berthajohnnie123456-hash/AIGC.git AIGC
Set-Location -LiteralPath .\AIGC
git rev-parse HEAD
.\setup.ps1
.\.venv\Scripts\python.exe -m pytest tests
node .tools/pnpm/package/bin/pnpm.cjs --dir web typecheck
.\.venv\Scripts\python.exe blender/package_addon.py
```

1. 安装脚本会创建 Windows 虚拟环境、QA 环境和前端发布目录。执行 `start.cmd` 后打开 [工作台](http://127.0.0.1:8000/)。首次启动自动创建相机演示，历史列表应为空。插件安装包位于 `outputs/blender/forma_agent.zip`，已安装同版本插件时可直接连接工作台。
2. 需要本地 GPU 生成时，在工程根目录按下文「重新部署」执行 `wsl.exe -d ubuntu22 --exec bash inference/install.sh`。安装程序从上游获取源码、权重和 Linux 依赖，校验后创建独立环境。完成后另开窗口执行 `start-trellis.cmd`，检查 [推理服务](http://127.0.0.1:8787/health)。此过程需要网络和可用的 NVIDIA GPU。克隆源码本身不会安装权重。
3. 本地备份中的基准图片和参考模型可按原相对路径放回。仅在需要私有服务时恢复根目录的 `.env` 和 `tripo_api.txt`，请勿提交这些文件。没有旧配置时可复制 `.env.example` 为 `.env`。PPT 可独立打开，无需放回工程。
4. 可选的 Codex 补图与代码建模需要已登录的 Codex CLI 和 `start-codex.cmd`。离线 LPIPS 复测另需按 [精修说明](quality/README.md) 准备 SqueezeNet 权重和 LPIPS wheel。两个独立 Three.js 示例的运行和模型导出步骤见 [别墅](european-villa-threejs/README.md) 和 [三羊](three-sheep-sculpture/README.md)。

**[原图叠加与局部重拓扑](./quality/RETOPO.md)**　已生成的 TRELLIS 模型可在三维预览下方打开对照台。支持多视角配准、圈选、Codex 建议、Blender 换边与补孔、逐轮复检和回退。基准报告位于 `outputs/retopo-review/index.html`。

**TRELLIS [极致质量与实测](./quality/EXTREME.md)**　Blender 插件 1.3.0 可手动启用三组空间结构与最多两组精细候选的本地比较。默认仍为精细模式。离线报告位于 `outputs/extreme-final/index.html`。

**新增 [Codex 代码建模路线](./blender/CODE_MODEL.md)**　从一张参考图或同主体拼图生成 Three.js 源码，检查实体和装配后转译成 Blender 工程，回读复检 UV、内嵌纹理及拓扑。入口在 Blender 的 Forma Agent 侧栏和网页的生成引擎菜单。只需工作台与 Codex 桌面服务，无需启动 TRELLIS。

**Codex 六视图**　[操作与实测记录](./blender/VIEWS.md)涵盖单图、拼图和多图拆分、视角补全、复核与 TRELLIS 重建。本机启用时另开 [Codex 图像服务](./start-codex.cmd)。普通本地生成不需要该服务。

**在 Blender 中生成**　参见 [Forma Agent 安装、分阶段预览与实测记录](./blender/README.md)。启动下方两项本机服务后，在 Blender 5.3 的 3D 视图按 `N`，选择「Forma Agent → 连接」。插件和网页共用任务记录。

工作台默认选择本地 TRELLIS。真实引擎单次生成 GLB，支持手动选择 Tripo。模拟模式保留原有 LangGraph 闭环，单独用于调试读图、评估和修订逻辑。真实任务不套用模拟分数，不自动改用付费服务。

## 本机启动

1. 双击 [start-trellis.cmd](./start-trellis.cmd) 在已有的 WSL2 发行版 `ubuntu22` 中启动本地 GPU 服务，保留该窗口。可从 [推理状态](http://127.0.0.1:8787/health) 检查 CUDA 是否可用。使用 Tripo 或模拟时可以跳过这一步。
2. 双击 [start.cmd](./start.cmd)，待启动完成后打开 [工作台](http://127.0.0.1:8000/)。两个窗口按 Ctrl+C 可分别停止。若服务已在运行，直接打开链接即可。
3. 选择 PNG 或 JPG，建议主体完整、背景简洁，优先透明 PNG。默认上传限制 10 MB、2000 万像素。未提供图片时使用内置相机样图。点击「生成三维模型」。先开启工作台时，可用引擎旁的刷新按钮重查推理服务。
4. 查看生成记录，拖动旋转、滚轮缩放、切换线框或下载当前 GLB。历史记录显示最近 50 次任务，切换历史不会切换生成引擎。标题旁标记的是当前预览的来源。

## 网格检测与修复

- TRELLIS 默认勾选「生成后自动检测并修复」。取消后只保留本次生成结果。手动选择 Tripo 时不会自动修复或重新提交。
- 历史记录中打开任意可用版本，选择「仅检测」或「修复当前版本」。工作台会创建独立记录并保留来源。选中待生成图片时，先完成生成或切回历史记录。
- 在「网格修复」中可直接导入不超过 128 MB 的自包含静态 GLB，无需启动 GPU 服务。可指定雕塑、建筑、通用，默认按几何特征选择。多部件装配和复杂材质优先保留，详见[修复说明](./quality/AUTO_REPAIR.md)。
- 原模型始终为 V1。复检通过才新增 V2，可在预览区切换和下载，结果区拖动滑杆对比八向白模。未达标时保留 V1 和复核依据。查看[工程待办](./TODO.md)了解后续多视角与 PBR 工作。

## 本地推理

| 组件 | 当前部署 |
| --- | --- |
| 工作台 | Windows，Python 3.11，FastAPI，SQLite，Vue 3，Three.js |
| 独立推理 | Ubuntu 22.04 / WSL2，Python 3.10，PyTorch 2.5.1+cu124，xFormers，spconv |
| 运行目录 | Linux 当前用户的 `~/.local/share/forma-trellis/venv`。本机发行版的虚拟磁盘在 D 盘 |
| 源码与模型 | 项目 `.tools/trellis/` 下的 TRELLIS-main、dinov2-main、FlexiCubes-main、runtime 和 weights。文件由 [校验清单](./inference/sha256.json) 与 [源码树校验](./inference/source-trees.json) 约束 |
| 运行参数 | 默认种子 42，两个阶段各 12 步，单次等待上限 900 秒。每次仅处理一项真实任务。工作台与推理服务均只监听本机回环地址 |

[微软 TRELLIS](https://github.com/microsoft/TRELLIS) 原始流程要求至少 16 GB 显存。本机 8 GB 版保留 [image-large](https://huggingface.co/microsoft/TRELLIS-image-large) 的两阶段采样与网格解码，使用 [DINOv2](https://github.com/facebookresearch/dinov2) 提取特征，按需依次加载并释放模型。已有透明通道时保留前景，否则用 [U²-Net](https://huggingface.co/f5aiteam/rembg/blob/main/u2net.onnx) 本地去背景。网格解码按负 SDF 顶点筛选相邻体素，并使用 [FlexiCubes](https://github.com/MaxtirError/FlexiCubes) 提取表面。原始代码保留，适配仅作用于生成的 runtime 副本。

推理原版为 Y 轴朝上、最长边为 2、最低点为 0 的带顶点色 GLB。快速路径省略高斯与辐射场解码和高分辨率 UV 纹理烘焙。工作台可在生成后用独立 CPU 进程检测几何、薄层与支撑，未执行实物力学仿真或原图相似度验收。显存占用随输入改变，失败后可释放 GPU 资源、改用透明 PNG 或检查推理日志。不会自动上传至 Tripo。

## TRELLIS 本地精修

工作台的快速生成路径保持不变。需要多候选择优、双图条件、网格修复、2K 贴图和离线评分时，使用[精修命令与推理机制说明](./quality/README.md)。本机的[三羊和别墅对照报告](./outputs/quality/index.html)可直接用浏览器打开，包含历史成品、白模、八向渲染及最终模型。生成文件和素材仅保存在本地。

## Tripo V9-4 网关

「Tripo · V9-4 网关」使用[独立适配器](./modules/builder/gateway.py)。服务端从项目根目录的 `tripo_api.txt` 读取一行令牌，可用原始值或 `Authorization: <令牌>`。令牌文件、基准素材、运行结果已加入 Git 忽略规则。不要将令牌粘贴到前端、源码、日志或报告中。更换令牌后点工作台的刷新引擎按钮。

网关位于 `http://47.120.44.134`，鉴权及上传为明文 HTTP，存在拦截风险。工作台默认选择本地 TRELLIS。使用网关需要手动选择并逐次确认，其他引擎失败不会自动转到网关。

1. `POST /api/runs?mode=gateway` 需要 `X-Forma-Cloud: confirm-gateway`。本地工作台校验图片、移除元数据并使用 PNG 上传。网关的 `/upload` 与 `/tripo3d/generate` 均显式传递 `v3.1-20260211`。单图生成设置为 500,000 面上限、2K 纹理、关闭去光处理。
2. 得到 `creationsId` 后先记录任务编号，再通过 `/tripo3d/query/{creationsId}` 轮询。生成请求不重发。下载签名资源时使用单独的 HTTPS 客户端，不携带鉴权令牌。模型保存在 `outputs/<运行编号>/iter_1/model.glb`。
3. 查询或下载失败且已有编号时，在历史中点「继续查询原任务」，或携带同一确认头向 `/api/runs/{id}/resume` 发送 POST。此操作不会重新上传或创建任务。未取得编号时先核对服务商记录，避免重复计费。

## Tripo 官方 SDK

在 Windows 项目根目录的 `.env` 填写 `FORMA_TRIPO_API_KEY`，密钥请勿发到聊天或写入前端。使用中国区密钥时将 `FORMA_TRIPO_CHINA=true`，国际站保持 false。配置来自 [.env.example](./.env.example)，修改后重启 Windows 工作台即可。配置密钥本身不会发起请求。

选择「Tripo · 云端」并确认本次上传和潜在费用后，[适配器](./modules/builder/providers.py) 才会使用 [Tripo 官方 SDK v3 接口](https://github.com/Tripo-Developer/tripo-python-sdk/blob/master/docs/API.md) 上传本地 PNG、创建一项任务、保存任务编号、轮询并下载模型。客户端不重试创建任务。已取得任务编号后如超时，可在历史中选择对应记录并点「继续查询原任务」，不会创建新任务。提交时连接中断且没有返回编号，先检查服务商控制台，避免重复计费。程序不把密钥和签名下载地址写入记录。

## 重新部署

Windows 端先执行下方 setup.ps1。GPU 环境只在新机或需要修复时执行以下命令。要求对应发行版有 Python 3.10、curl、gcc/g++，且能运行 nvidia-smi。脚本不更改 Windows 驱动或 WSL 系统配置。为避免混用依赖，请在与启动脚本相同的 WSL 发行版及用户下安装。若发行版名称不同，请相应修改命令和 start-trellis.cmd。

```powershell
wsl.exe -d ubuntu22 --exec bash inference/install.sh
```

默认从官方站点下载。若 Hugging Face 无法直连，可在上述命令中把 `--exec bash` 改为 `--exec env HF_ENDPOINT=https://hf-mirror.com bash`，仍会验证文件摘要。[安装脚本](./inference/install.sh) 依照 [Linux 依赖锁](./inference/requirements-linux.lock) 独立安装，无需把 CUDA 依赖引入 Windows 虚拟环境。已校验的文件会被复用。

### Windows 工作台依赖

在项目根目录使用 PowerShell。准备 Git、可用的 Python 和 pip（或 uv）、Node.js 22.12+ 或 24、tar。首次安装需要连接 Python 和 npm 包源以及 Python 运行时下载站。无需 CUDA、Blender、API 密钥或付费服务。

```powershell
.\setup.ps1
.\start.cmd
```

[setup.ps1](./setup.ps1) 使用 uv 同步 [uv.lock](./uv.lock)，自动准备 Python 3.11 和 `.venv`，校验项目专用 pnpm 10.28.2 下载包，按 [pnpm-lock.yaml](./web/pnpm-lock.yaml) 安装并构建前端。本机采用该版本及 hoisted 布局以兼容 Windows 的链接权限。工具和缓存放在 `.tools/`，不要把虚拟环境或本机缓存复制给协作者。找不到系统 Node 时脚本会尝试本机 Codex 随附的 Node。

### 分开开发

在根目录的两个终端分别运行以下命令。Vite 通过代理把 `/api` 发送到 FastAPI。开发时访问 [Vite 页面](http://127.0.0.1:5173/)。如果已运行 start.cmd，先关闭它，或保留它并仅启动 Vite。

```powershell
# 终端一
.\.venv\Scripts\python.exe -m uvicorn agent.api:app --reload --reload-dir agent --reload-dir modules --reload-dir configs --host 127.0.0.1 --port 8000
# 终端二
node .tools/pnpm/package/bin/pnpm.cjs --dir web dev
```

前端源码修改后，执行 `node .tools/pnpm/package/bin/pnpm.cjs --dir web build` 更新单端口版本，再刷新页面。若终端找不到 node，请安装 Node.js 或在当前 PowerShell 将已存在的运行时加入临时路径。

```powershell
$env:Path = "$HOME\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin;$env:Path"
```

## 架构与接口

| 入口 | 职责 |
| --- | --- |
| [agent/api.py](./agent/api.py) | FastAPI 接口、图片校验、SQLite 记录、静态站点 |
| [agent/jobs.py](./agent/jobs.py) | 真实生成、任务编号持久化、中断恢复及 GLB 验证 |
| [inference/worker.py](./inference/worker.py) | 本地图片预处理、GPU 推理和网格导出 |
| [agent/graph.py](./agent/graph.py) | LangGraph 节点、条件分支、Adapters 注入 |
| [agent/state.py](./agent/state.py) | 状态与 Pydantic 数据契约，生成 OpenAPI Schema |
| [modules](./modules) | reader、builder、comparator、reviser 四个适配器 |
| [configs](./configs) | 阈值、迭代上限、文件限制和输出路径 |
| [web/src](./web/src) | Vue 3、TypeScript、Three.js、Zod 响应校验 |
| [tests](./tests) | 接口、持久化、异常与状态机回归测试 |

交互式接口见 [Swagger UI](http://127.0.0.1:8000/docs)，机器可读契约见 [OpenAPI JSON](http://127.0.0.1:8000/openapi.json)。离线时可直接读取 JSON。开发服务无身份认证，仅用于本地。

| 方法和路径 | 约定 |
| --- | --- |
| GET /api/health | 本地推理是否就绪、Tripo 密钥是否配置、区域及大小限制 |
| POST /api/runs | multipart 表单字段 `file`，省略时使用内置样图。查询参数 mode 为 trellis、gateway、tripo 或 mock，省略时为兼容旧调用按 mock 处理。返回 201 和 Run，真实任务轮询 GET 查询。无效格式 400，大小超限 413 |
| POST /api/repairs | 上传 GLB 字段 `file`，或指定查询参数 `source_id` 和可选的 `iteration`。支持 `category` 与 `check_only`，返回 201 和新任务 |
| GET /api/runs/{id}/inspection/{side}/{angle} | 同机位白模，side 为 before 或 after，angle 为 0–7。无候选时 after 返回 404 |
| POST /api/runs/{id}/resume | 仅继续已有云端任务。请求头 X-Forma-Cloud 必须与创建渠道一致，V9-4 用 confirm-gateway，官方 SDK 用 confirm-tripo |
| GET /api/runs | 最近 50 条运行记录，按新到旧排列 |
| GET /api/runs/{id} | 单次记录，内置示例的 id 为 `demo` |
| GET /api/runs/{id}/input.png | 转成 RGB 或 RGBA PNG 的本地输入副本。纯修复记录没有图片，返回 404 |
| GET /api/runs/{id}/iter_{n}/model.glb | 从 1 开始的模型轮次。不存在的任务或模型返回 404 |

真实任务状态为 running、generated 或 failed。generated 表明已有可用模型，是否采用修复版取决于 repair.state，review 仍为 pending。运行时保留日志和本地历史，重启不重提任务。仅使用单进程工作台，避免多个服务并行写同一数据库。API 无鉴权，请勿暴露到公网。

### 运行数据与模拟测试

无需创建配置即可运行。可将 [.env.example](./.env.example) 复制为 `.env` 调整阈值并重启。模拟模式默认 IoU ≥ 0.75、SSIM ≥ 0.70、LPIPS ≤ 0.30，模拟物理检查通过，最多 5 轮。初轮预设值为 0.63、0.62、0.41，修订后为 0.86、0.81、0.19。即使模拟达标，人工评审状态仍为 pending。

工作流依次执行 read → build → compare，未通过时进入 revise 并回到 build。终态区分 passed、limit、stalled、manual、failed。连续两次无改善会停止。manual 仅供内部状态机传入放行原因，网页不提供放行按钮。运行失败时即便已创建记录也要检查 status 和 reason。服务日志输出到终端。

`outputs/runs.sqlite3` 索引历史，`outputs/<id>/` 保留 input.png、manifest.json、各轮 iter_N/model.glb 和 round.json。历史仅限制展示数量，磁盘副本不会自动清理。输入、生成物、凭据、权重和缓存不应提交。仅使用可在本机保存的输入。

下一阶段若需要接入真实对照，应先扩展比较器接口来接收原图、掩码和相机参数。参见 [技术方案](./图生三维模型Agent技术方案.md) 和 [协作流程](./AGENTS.md)。

## 提交前检查

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.tools\qa\Scripts\python.exe quality/auto_tests.py -v
.\.tools\qa\Scripts\python.exe quality/repair_tests.py -v
.\.venv\Scripts\ruff.exe check agent configs modules inference tests
.\.venv\Scripts\ruff.exe format --check agent configs modules inference tests
node .tools/pnpm/package/bin/pnpm.cjs --dir web lint
node .tools/pnpm/package/bin/pnpm.cjs --dir web format:check
node .tools/pnpm/package/bin/pnpm.cjs --dir web build
git status --short
git diff --check
```

前端构建包含 vue-tsc 类型检查。用浏览器再核对两轮模型、下载链接、旋转、线框、历史和报告。若无法启用 WebGL 2，换用支持该能力的浏览器，仍可通过接口下载 GLB。
