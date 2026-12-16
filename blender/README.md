# Forma Agent · Blender 5.3

**1.4.0 新增 [原图叠加与局部重拓扑](../quality/RETOPO.md)**。选中由插件导入的 TRELLIS 网格，在侧栏打开对照台。完成圈选、换边和复检后点击「同步工作台当前版本」。修改基于工作台归档，原场景对象保留并隐藏。

**1.3.0 新增 [TRELLIS 极致质量](../quality/EXTREME.md)**。在「TRELLIS · 本地生成 → 质量」选择「极致质量 · 多候选择优」。可直接生成或使用复核后的视图组。打开旧版的窗口请先保存再重启。新样例位于 `outputs/blender/extreme/`，两份工程均含内嵌贴图。下方旧样例与时间记录保持原样。

**1.2.0 新增 [Codex 代码建模](./CODE_MODEL.md)**。选择「原图 / 拼图 → Three.js → .blend」，完成后自动追加模型集合。此路线独立于下方的六视图与直接生成入口。

**1.1.1 新增 [Codex 六视图](./VIEWS.md)**。单图、拼图或多张照片都可在插件中识别、拆分、补全与复核。下文的双图流程和实测记录属于原有「原流程 · 直接生成」入口。

## 第一次使用

本机已在 Windows 版 Blender 5.3.0 安装并启用。安装前就打开的 Blender 窗口可能需要先保存工作，再重启。只查看样例时可直接打开 `outputs/blender/samples/` 中的 `Three-Sheep.blend` 或 `European-Villa.blend`，无需运行服务。每个场景含四个阶段的集合、内嵌纹理、相机和三盏灯，默认展示修复版。按 F12 可渲染。

1. 要生成新模型，按[工作台说明](../README.md)启动 [start-trellis.cmd](../start-trellis.cmd) 和 [start.cmd](../start.cmd)。服务已经运行时无需重复启动。分别检查 [GPU 服务](http://127.0.0.1:8787/health) 和 [工作台](http://127.0.0.1:8000/)。本机的 WSL2 发行版为 `ubuntu22`，推理端与工作台须共享项目默认的 `outputs/`。精修环境缺失时参见 [setup.ps1](../setup.ps1)。
2. 在 Blender 的 3D 视图中进入物体模式，按 **N → Forma Agent → 连接**。建议从空场景开始，或把 3D 游标放到空位。插件以提交时的游标位置作为生成模型的偏移，保留场景中的其他物体。历史载入使用 GLB 内保存的坐标。
3. 选择正面 PNG/JPG，可补同一主体的右前方视图。每张默认最多 10 MB、2000 万像素，建议主体完整且背景透明。选类型和质量，调整种子。快速、精细、高精分别使用 12/12、25/25、30/32 步，默认精细。点击「原流程 · 直接生成」。
4. 打开「分阶段预览」时，视口依次出现空间粗模、精细网格、2K 纹理原版 V1。勾选自动检测修复且候选通过几何复检后会显示 V2。未通过则保留 V1。关闭分阶段预览时，任务结束后只导入最后可用版本。
5. 各阶段各用一个集合，前一个会在视口与渲染中隐藏。用大纲视图的限制开关切换显示器和相机图标，或用「刷新本机历史 → 记录 → 版本 → 载入版本 / 继续跟踪」单独载入。对比时避免两版重叠。要保留现场请另存为 .blend。

## 指令与场景操作

「本地指令」按关键词映射到固定动作，一次执行一项。不会把文字交给脚本解释器。示例可直接输入。

| 指令示例 | 效果 |
| --- | --- |
| 分析当前场景 | 显示网格总数、选中数、总面数，含隐藏网格 |
| 生成模型 | 使用面板中已选图片和参数运行本地 TRELLIS |
| 检测选中模型 | 将静态网格副本交给本机后端，仅显示诊断 |
| 修复选中模型的破面 | 通过几何复检后导入候选并隐藏原件 |
| 使用青铜材质、使用石材、平滑 | 三个独立指令，均创建网格副本并隐藏原件 |
| 聚焦、材质预览、查看历史 | 分别调整视口或拉取最近 50 条本机记录 |

- 复制材质、平滑与各阶段导入支持 Blender 撤销。跟踪中要回退，先停止跟踪，避免下一阶段继续导入。撤销场景操作不会删除后端记录。原件可在大纲视图恢复视口与渲染可见性。
- 仅选中网格再检测、修复或导出。导出 GLB 会应用修改器，不含动画、骨骼、形态键、相机和灯光，目标文件存在时拒绝覆盖。外部 GLB 可用「导入 GLB 并修复」。建议使用自包含的静态网格文件。
- 质量面板提供开放边、相交和薄层等指标。几何复检用于筛选修复结果，纹理、缺失细节、贯通开口与遮挡处仍需人工核对。可从「打开工作台 · 对比报告」查看同一任务。
- 本地与云端大模型只预留了 [register_planner](./forma_agent/intent.py) 接口。可用 `register_planner("LOCAL", callback)` 或 `"CLOUD"` 注册文本解析函数，返回值限于 `ACTIONS`。回调同步执行，应避免阻塞 UI。当前没有绑定模型或发送指令到第三方。
- 默认始终使用本地 TRELLIS。Tripo 是单独的手动付费入口，勾选同意后经工作台提交正面图。网关使用明文 HTTP，图片和凭据可能被截获。插件不保存密钥。本次没有调用云端服务。

## 阶段更新与排查

[通信进程](./forma_agent/transport.py) 使用 Blender 自带的 Windows Python，通过本机 HTTP 每秒查询状态。Blender 定时器在主线程按顺序导入完整 GLB，更新集合、选择与视口。阶段之间可继续操作，较大的 GLB 导入和材质着色器编译可能短暂停顿。当前按阶段刷新，没有逐帧网格流。编辑模式会暂停导入，回到物体模式继续。

「停止跟踪」、切换场景或关闭文件会断开当前跟踪，已提交的后端作业会继续。可从历史重新选择「跟踪全部阶段」，已完成的阶段会再次导入。一次仅跟踪一个任务，90 分钟后可从历史重新接入。服务提示忙时等待 GPU 空闲。工作台能连接但不能生成时，检查 8787 的 `cuda` 与 `studio` 字段、工作台精修环境、`outputs/<任务编号>/studio-gpu.log` 和 `studio.log`。保留了首次 WSL 启动被拒的失败记录，现由运行中的 WSL 服务执行推理。

### 本机接口

- `POST /api/studio` 接收 multipart 的 `file` 与可选 `side`，查询参数为 `category=auto|sculpture|building|general`、`profile=fast|quality|ultra`、整数 `seed` 和布尔 `auto_repair`。返回工作台任务，输入或参数错误返回 400、413 或 422。
- `GET /api/runs/{id}` 提供任务状态、阶段列表 `previews`、正式版本 `rounds` 和修复结果。只拉取已发布阶段的 `/api/runs/{id}/previews/{structure|mesh}.glb` 或正式版 `/api/runs/{id}/iter_{n}/model.glb`。未就绪的预览返回 404。GLB 使用 Y 向上，导入 Blender 后为 Z 向上。
- [后台编排](../agent/studio.py) 调用 WSL 的 `POST /studio/{run_id}`，与网页生成共用 GPU 锁。粗模来自 TRELLIS 占用网格，精细网格在 UV 展开前发布。两个阶段均完成写入和校验后才进入任务记录。

## 本机验证记录

2026-12-15，Blender 5.3.0 后台进程真实生成，计时从发起请求至各阶段导入完成。后台测试主动驱动轮询。另用已安装插件在独立 Blender 图形窗口回放三羊，验证实际定时器和视口刷新。回放采用实体模式显示纹理，未计入生成耗时。

| 样例及运行编号 | 输入 | 粗模 | 精细 | V1 | V2 | V2 面数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 三羊雕像 `4d673616d7db44f38a575de19628dcfb` | 单图，高精，2026 | 45.9 秒 | 96.6 秒 | 145.9 秒 | 216.5 秒 | 159,994 |
| 欧式别墅 `ecd827b37a9147cd97847c2221ebbebd` | 双图，精细，917 | 46.0 秒 | 118.8 秒 | 164.6 秒 | 222.3 秒 | 159,804 |

两例均按几何复检采用 V2，开放边和相交计数均为 0。三羊的相交计数从 54 降为 0，薄层占比从 48.42% 降至 0.27%，需核对贯通结构和底座边缘。别墅薄层占比从 11.12% 降至 0.57%，窗框、栏杆和侧立面的细节仍偏软。未作人工放行。结果保存在 `outputs/<任务编号>/iter_1/model.glb` 和 `iter_2/model.glb`。阶段日志与报告见 `outputs/blender/live02/{events.jsonl,sheep.json,villa.json}`，视口记录见 `outputs/blender/viewport01/`。

### 复现

在项目根目录执行，下面假设 `blender` 指向本机 Blender 5.3 可执行文件。重打包只收录插件三个源文件。要重新安装，可通过 Blender 偏好设置的「从磁盘安装」选择 `outputs/blender/forma_agent.zip` 并启用，或使用下方安装脚本。脚本会保存用户偏好并拒绝覆盖内容不同的同名插件。

```powershell
.\.venv\Scripts\python.exe blender/package_addon.py
blender --background --disable-autoexec --python-exit-code 1 --python blender/install_addon.py
.\.venv\Scripts\python.exe -m pytest tests/test_studio.py
```

下列集成测试需已启动的本地服务，使用新的测试输出目录名。真实生成还需 `outputs/quality/sheep/view0.png` 和 `outputs/quality/villa/view0.png`、`view1.png`。视口回放命令会打开独立窗口，请把末尾编号换成已有的成功任务编号。

```powershell
blender --background --factory-startup --python-exit-code 1 --python blender/tests/live.py -- newrun source sheep villa
blender --background --disable-autoexec --python-exit-code 1 --python blender/tests/selection.py
blender --factory-startup --addons forma_agent --python blender/tests/viewport.py -- newview 4d673616d7db44f38a575de19628dcfb
```

[样例整理脚本](./tests/prepare_samples.py) 只在独立后台使用，传入 `-- newrun`，读取两例四阶段成品，回读校验贴图后渲染预览。为保护已有样例，目标文件存在时会停止。
