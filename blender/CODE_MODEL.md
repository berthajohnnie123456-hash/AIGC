# Codex 代码建模 · Forma Agent 1.2.0

## 使用

1. 先完成工作台的 [环境准备](../README.md)。使用本机 [start.cmd](../start.cmd) 和 [start-codex.cmd](../start-codex.cmd)。两个服务已经运行时无需重复启动。Codex CLI 需通过 ChatGPT 登录。此路线不依赖 TRELLIS 的 GPU 服务，不会转到 Tripo。
2. 新启动 Blender 5.3，按 **N → Forma Agent → Codex · 代码建模**，选择一张正面照片或同一主体的多视图拼图，点击 **Three.js → .blend**。也可以在[网页工作台](http://127.0.0.1:8000/)选择「Codex · Three.js → Blender」。每次提交会列明图像去向与账户额度。默认上限为 10 MB、2000 万像素，支持 PNG/JPG。单图先在本机解码、旋转到正确朝向并去除元数据。
3. 本机把图像交给 Codex 视觉建模。该过程涉及向 Codex 发送所选图片和使用现有账户额度，不使用独立图像生成 API。一次提交只做一次模型设计。网络重连时可能需要数分钟。停止跟踪不会撤回已经发出的请求。
4. 侧栏展示阶段进度。全部通过后，从新工程追加「Forma · Codex」模型集合到当前场景。新建任务以提交时的 3D 游标为偏移。历史载入沿用文件坐标。灯光、相机和世界环境只保存在独立工程中。导入可撤销，同类部件共享网格数据，单独编辑某个部件时可先设为单用户。
5. 在 Blender 侧栏下载工程、源码与两份报告。也可在网页打开同一历史记录，从预览区下载工程和 GLB，从生成记录下载其余文件。安装前已打开的 Blender 窗口需先保存工作再重启。离线查看单个 .blend 不需要运行服务。

## 工程与质量检查

| 顺序 | 处理与证据 |
| --- | --- |
| Codex 读图与设计 | [提示与桌面接口](../agent/code_plan.py)让 Codex 选择构件、尺寸、位置、旋转、重复关系、材质及推断说明。输出为受限的 JSON 建模程序，限制 180 条指令、540 个实例和 24 种材质。只接受允许的字段、有限数值和形状。 |
| Three.js 建模 | [实体生成器](../web/scripts/solid.mjs)和[编译器](../web/scripts/build-solid.mjs)使用工程的 Three.js r180。生成可编辑的 model.mjs 和实际网格缓冲。建模单位归一化，最长边为 2，Y 向上，正面朝 +Z，最低点位于 Y=0。不会执行 Codex 返回的任意脚本。 |
| 几何检查 | [几何程序](../quality/code_geometry.py)焊接法线及 UV 接缝的重复位置，检查索引、有限坐标、退化、重面、非流形边、闭合性、绕向、正体积、单实体自相交、重复实例和变换。每种共享网格仅检查一次。通过后用 xatlas 展开每个共享网格。 |
| 装配检查 | [装配程序](./assembly.py)用 Blender 的 BVH 数学库检查面接触及包含关系，此时尚未创建 .blend。以包围盒体积之和最大的连通组为主体。小组权重不超过主体的 12%、最近距离小于 0.08 个归一化单位时，可向主体平移贴合，最多两轮。每次修正写入 adjustments 并从 Three.js 重新编译复检。未连通或明显分离会停止。 |
| 转译 | [Blender 脚本](./code_model.py)在独立后台进程读入验证后的几何与每个面角的 UV，使用 Z 向上坐标，建立原生对象、共享网格、材质槽、灯光、相机与内嵌 1024² 基色纹理。 |
| 回读复检 | 保存后关闭并重新打开生成的 .blend，检查 UV 范围、非零面积、每个网格内三角形重叠、覆盖率、材质与基色节点连接、图片是否打包、分辨率、对象数量和变换、网格顶点与边的流形性、绕向、体积和退化面。检查通过后发布工程并从回读的工程导出网页 GLB 与渲染预览。 |

实体库包括方盒、圆角盒、球体、直筒、锥台、折坡屋顶、拱形、圆环、左右螺旋与两点连杆。适用于建筑外观、产品和风格化组合雕塑。轮廓、背面、未见尺寸及材质由视觉推断。贴图使用本地程序纹理，金属度、粗糙度由材质参数控制，不提供实拍纹理复原。模型使用三角网格与独立可编辑部件。装配允许零件之间接触和穿入，未做布尔合并或打印强度验证。UV 在同一网格内检查，跨对象可复用，不是全场景的唯一光照图。

## 文件与复建

每个任务写入新的 `outputs/<任务编号>/code/`，保留输入与原有任务。下载文件时服务端只接受白名单名称。

| 文件 | 内容 |
| --- | --- |
| `model.mjs` | Three.js 模块，含参数与默认导出 createModel()，返回 THREE.Group。使用前将文件放入可解析 three 和 three/addons 的 ESM 工程。 |
| `program.json` | 建模指令。可修改 parts、materials 等字段后走本地复建。已有的自动位移会重新计算。 |
| `geometry.json` | 转译前的实体、装配和修正记录。 |
| `model.blend`、`audit.json` | Blender 工程和对保存文件的复检报告。 |
| `preview.png`、`../iter_1/model.glb` | Cycles 预览和网页模型。GLB 来自 Blender 的最终导出。 |
| `build.log` | 本机诊断。失败时只检查已完成阶段的报告，未通过的工程不开放下载。 |

`POST /api/runs?mode=codex` 接收 multipart 的 `file` 和 `X-Forma-Cloud: confirm-codex`。用 `GET /api/runs/{id}` 查询进度。文件入口为 `GET /api/runs/{id}/code/{文件名}`。指定本机 Node 和 Blender 路径时，可在启动工作台前设置进程环境变量 `FORMA_NODE` 和 `FORMA_BLENDER`，值为可执行文件的绝对路径。

已生成参数可直接在项目根目录的 PowerShell 7 中重新编译。下面示例只访问本机，不重复提交 Codex。

```powershell
$run = "outputs/1a247ffac30c45238321552c6b8a017a"
$files = @{ file = Get-Item "$run/input.png"; program = Get-Item "$run/code/program.json" }
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/code/rebuild" -Headers @{"X-Forma-Code"="local"} -Form $files
```

## 2026-12-15 本机联调

| 样例 | 任务编号 | 指令 | 实体 | 三角面 | 纹理 | UV 覆盖率范围 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 三羊雕塑 | `252e76bf3a0f4ebab8b192c9bb25e0f3` | 118 | 118 | 159196 | 9 | 53.27% 至 74.60% |
| 欧式别墅 | `1a247ffac30c45238321552c6b8a017a` | 125 | 355 | 62884 | 12 | 53.27% 至 76.75% |

两张基准图均通过已登录的 Codex CLI 生成建模参数。用本地复建接口复用了这两份真实参数，分别调整了 2 和 10 个零件，两个装配的最终连通组数均为 1。Blender 5.3.0 回读与原生集合追加均已验证。三羊保留了组合造型的接缝，别墅背面、铁艺、门窗为简化推断，未作外观验收。另用明显分离的方块和球验证几何拦截，未生成 .blend。

验证入口包括 [接口与异常用例](../tests/test_code_model.py) 和 [原生工程追加测试](./tests/code_model.py)。前端使用 web 的 lint 与 build，Python 执行 pytest 和 Ruff。
