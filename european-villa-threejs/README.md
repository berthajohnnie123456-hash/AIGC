# Maison Lumière · 法式新古典宅邸

> 用 Three.js 程序化复刻参考图中的欧式宅邸：孟莎屋顶、卷涡山花、圆拱门廊、两翼弧形凸窗、黑铁艺阳台、象牙白石灰岩立面与三段式喷泉前庭。**全部几何、材质、贴图、灯光均由代码生成，运行时不需要联网、安装依赖或启动服务器。**

![正立面 · 黄昏](screenshots/front-dusk.png)

| 3/4 透视 · 黄昏 | 正立面 · 白天 |
| --- | --- |
| ![3/4 透视](screenshots/three-quarter-dusk.png) | ![正立面 · 白天](screenshots/front-day.png) |

| 侧后视角 · 黄昏 | 界面总览（样式解析 + 场景热点） |
| --- | --- |
| ![侧后视角](screenshots/rear-side-dusk.png) | ![界面总览](screenshots/ui-overview.png) |

---

## 1. 立即打开

- **推荐**：直接双击 [`index.html`](index.html)。它是 `file://` 离线页面，不依赖本地服务器；首次打开需要几秒生成几何与贴图。
- **可选本地预览**：如果浏览器对 `file://` 有限制，可在本目录运行 `node tools/serve.mjs 8765`，再访问 `http://127.0.0.1:8765/`（零依赖，仅本机回环地址）。
- **浏览器要求**：支持 WebGL2 的现代 Edge / Chrome / Firefox；建议开启硬件加速，独立显卡或较新的核显体验更顺畅。

### 快捷 URL 参数

| 参数 | 取值 | 作用 |
| --- | --- | --- |
| `view` | `front` / `threeQuarter` / `rearSide` | 初始镜头（对应 正立面 / 3/4 透视 / 侧后视角） |
| `mode` | `dusk` / `day` | 初始氛围（默认 `dusk` 黄昏） |
| `ui` | `0` / `1` | `0` 隐藏全部界面，只保留干净的三维画面（验收截图与二次创作使用） |
| `panel` | `0` / `1` | 样式解析面板的初始开合状态 |
| `hotspots` | `0` / `1` | 场景热点标注的初始开关 |
| `wire` | `1` | 进入页面即开启线框检查 |
| `auto` | `1` | 进入页面即开启自动环绕 |

示例：`index.html?ui=0&view=threeQuarter&mode=dusk` 可直接得到干净的 3/4 黄昏画面；`index.html?ui=1&view=front&mode=day&panel=0` 为白天无面板界面。

---

## 2. 画面与交互

| 功能 | 说明 |
| --- | --- |
| 轨道浏览 | 左键拖动旋转、滚轮缩放、右键平移；触摸屏单指旋转、双指缩放/平移。 |
| 预设视角 | 底部「正立面 / 3/4 透视 / 侧后视角」，1.25 秒平滑镜头补间；手动拖动或滚轮会立即接管，并清除预设高亮。 |
| 日夜切换 | 「黄昏 / 白天」两套氛围，对天空、雾、主光/补光/半球光、环境反射、曝光、窗灯/路灯自发光、点光源与泛光强度约 1 秒平滑过渡。 |
| 自动环绕 | 镜头绕目标匀速旋转；点击预设视角或手动拖动会自动停止。 |
| 线框检查 | 切换所有非发光材质的 `wireframe`，用于查看几何密度与结构。 |
| 场景热点 | 7 个编号锚点对应 7 个样式要素，按相机朝向与视口自动显隐；点击后自动展开解析面板并滚动到对应卡片。 |
| 样式解析面板 | 可收起/展开；包含参考图缩略图（点击打开原图灯箱）、建筑主色板与七个要素的详细解析；点击「场景位置」对应热点可互相联动。 |
| 动态构图 | 桌面端面板展开时，预设镜头自动让建筑向左平移并稍微拉远，使立面落在剩余画布区域的视觉中心；收起面板后平滑回到居中构图。竖屏/窄画幅会自动后退取景，保证 21.6 米宽的立面完整入画。 |
| 参考图灯箱 | 点击面板缩略图查看原始参考图，可点击关闭按钮、遮罩或按 `Esc` 退出。 |
| 加载与错误状态 | 首次打开有品牌加载遮罩；WebGL 初始化失败或上下文丢失时给出明确中文提示，不会白屏卡死。 |
| 键盘可达性 | 全部控件为原生 `button`，有 `aria-pressed` / `aria-expanded` 状态、`:focus-visible` 焦点环；面板收起后内部元素设为 `inert`，`Esc` 关闭灯箱。 |

页面字号阶梯固定为 13 / 14 / 15 / 20 / 36 px；界面结构色收敛为象牙白、暖石色、墨蓝黑与唯一强调色暖金，另有 3 个仅用于内容色板的颜色（石板蓝、琥珀、黄杨绿）。1600px 与 390px 宽度下运行 `design_audit` 均为 0 违规（详见 [docs/verification.md](docs/verification.md)）。

---

## 3. 从参考图提取的样式

![参考图](assets/reference.jpg)

参考图上半为正立面、下半为 3/4 透视。项目以**正立面**为主依据确定比例，用下半图补全右侧墙、进深与转角圆廊。七个样式要素为：

1. **孟莎屋顶与老虎窗** —— 上下两段折线四坡屋面、蓝灰石板、竖向接缝肋与 8 扇老虎窗。
2. **卷涡山花与圆窗** —— 真实挤出的 6.6 米宽中央山花，含嵌板、短壁柱、双侧大小卷涡、圆窗花饰与尖顶石饰。
3. **圆拱门廊与入口轴线** —— 真实开洞的底层墙体、双层石券、双扇木作玻璃门、退入式门洞与五级台阶。
4. **弧形凸窗与铁艺阳台** —— 两翼半径 4.6 米的弧面墙、每层三扇圆拱窗、弧面阳台板与连续弧形铁艺栏杆。
5. **巨柱式壁柱与叠层檐口** —— 18 根通高壁柱、四面连续齿饰檐口、按世界尺寸重映射的石灰岩砌块墙面。
6. **转角圆廊与吊灯** —— 右后侧两层半圆敞廊、8 根古典圆柱、弧形铁艺栏板与 12 头环形吊灯。
7. **三段式前庭轴线** —— 三层叠水喷泉、球形/锥形修剪树、绿篱花坛与白/粉花丛、2 盏复古路灯、两侧铁艺围栏与小门。

完整的比例表、材质色板、建模拆解与「未见部分推断依据」见 **[docs/style-analysis.md](docs/style-analysis.md)**。

---

## 4. 项目结构

```text
european-villa-threejs/
├── index.html                  离线入口（以经典脚本加载 app.js，file:// 直接可用）
├── styles.css                  界面样式与设计令牌
├── app.js                      打包后的离线运行时（含 three.js r180，约 660 KB）
├── README.md                   本说明
├── assets/
│   └── reference.jpg           原始参考图（只读保留，不改动）
├── docs/
│   ├── style-analysis.md       样式提取与建模拆解
│   └── verification.md         验收环境、23 项检查与设计审计记录
├── screenshots/                5 张 1600×1000 验收截图
│   ├── front-dusk.png
│   ├── three-quarter-dusk.png
│   ├── rear-side-dusk.png
│   ├── front-day.png
│   └── ui-overview.png
├── src/                        模块化源码（修改后重新打包为 app.js）
│   ├── main.js                 启动、渲染循环、相机/视图、状态与调试接口
│   ├── config.js               尺寸 DIM、视角 VIEWS、昼夜 MOODS、样式数据 STYLE_ITEMS
│   ├── textures.js             Canvas 程序化贴图：石灰岩、石板、铺地、草地、窗景、水波法线
│   ├── materials.js            全部 PBR 材质与发光材质
│   ├── utils.js                拱形/弧形板/墙体/UV 重映射/几何合并等工具
│   ├── windows.js              窗与玻璃木门工厂（含拱券、窗棂、山花、护窗栏）
│   ├── iron.js                 直/弧铁艺栏杆生成器
│   ├── props.js                石钵、圆柱、壁灯、饰章、球状灌木几何
│   ├── architecture.js         基座、墙身、主檐口、正立面、弧形凸窗、侧立面、圆廊、后立面
│   ├── roof.js                 两层孟莎屋面、肋条/斜脊、老虎窗、正/后山花、烟囱
│   ├── garden.js               前庭铺地、喷泉、台阶、花坛、修剪树、路灯、围栏/小门、后花园、远景
│   ├── lighting.js             天空着色器、灯光、环境贴图、黄昏/白天插值
│   ├── optimize.js             静态网格按材质合批
│   └── ui.js                   样式面板、热点投影、按钮状态、参考图灯箱
├── vendor/
│   ├── three.module.min.js     three.js 0.180.0 上游模块（MIT）
│   └── three-LICENSE.txt       three.js 许可证
├── tools/
│   ├── build.cmd / build.ps1   重新打包 app.js（仅改源码后需要）
│   ├── serve.mjs               零依赖本地预览服务器（可选）
│   └── verify.mjs              Edge 无头验收脚本（file:// 加载、截图、交互与离线检查）
└── blender/                    Blender 文件与导出件（详见 blender/README.md）
    ├── README.md               打开方式、差异说明、实际校验记录与重建方法
    ├── villa-full-editable.blend      Blender 5.3 场景 · 完整可编辑版（2,265 网格节点，8.44 MB）
    ├── villa-lightweight-merged.blend Blender 5.3 场景 · 按材质合并轻量版（65 网格，11.90 MB）
    ├── villa-full-editable.glb        完整可编辑 GLB 源文件（21.48 MB）
    ├── villa-lightweight-merged.glb   按材质合并轻量 GLB 源文件（19.55 MB）
    ├── manifest.json           字节数、SHA-256、GLB 校验、Blender 导入与回读统计
    ├── previews/               Blender EEVEE 实际渲染图 + GLB 的 GLTFLoader 回读预览图
    └── tools/                  导出器、GLB 校验器、Blender 导入/校验脚本与驱动
```

**运行时不需要 `node_modules`、包管理器或构建步骤。** 项目文件夹里没有 `node_modules`、缓存目录、测试截图或临时文件；`vendor/` 只保留上游模块与许可证，`app.js` 已自包含 three.js、OrbitControls 与后期处理通道。

---

## 5. 技术实现要点

- **技术栈**：three.js `0.180.0`、OrbitControls、EffectComposer + UnrealBloomPass + OutputPass；esbuild `0.28.2` 仅用于开发期打包（IIFE 经典脚本，规避 `file://` 下 ES Module 的 CORS 限制）。
- **几何**：全部为程序化 BufferGeometry —— 挤出拱券/山花、弧形板、圆柱段、车削花钵/喷泉、自定义屋面四边形、管状水线与二十面体扰动植物；没有加载任何外部模型、GLB、HDR 或图片贴图。
- **材质与贴图**：8 张程序化 Canvas 贴图（石灰岩砌块并作凹凸、蓝灰石板、铺地、草地、覆土、3 个暖色窗景变体）+ 水波 DataTexture 法线 + 喷泉水珠贴图；线性空间色彩管理与 ACES 色调映射。
- **光影**：主平行光 2048 阴影贴图（PCFSoft）；黄昏/白天各一张由渐变天空场景生成的 PMREM 环境贴图；雾、天空穹顶与落日余晖由统一氛围状态插值驱动。
- **性能优化**：`src/optimize.js` 在加载时把所有不透明、非实例化、非动态网格按「材质 + 投影 + 接收阴影」合批。本次构建由 **2247 个可合并网格 → 95 个合并后网格（61 个桶，0 失败）**，整页绘制调用从约 3800 降到 **156**（包含阴影与后期处理各通道），交互旋转明显更轻。
- **自适应取景**：`getFramedView()` 统一处理三件事——面板展开时的左移/拉远、竖屏窄画幅时按纵横比后退、以及面板开合/视口变化时的平滑重构图。
- **自动化验收**：`tools/verify.mjs` 用本机 Edge 无头模式以 `file://` 直接打开页面，通过 DevTools 协议检查控制台、异常、网络请求、渲染统计、DOM、样式状态，并模拟点击、补间、拖动、热点、灯箱等交互，同时输出 5 张验收截图。

---

## 6. 验收结果

最终一次验证（环境：Windows + Microsoft Edge 无头模式 + 硬件 WebGL；无头参数未强制 SwiftShader）：

```text
node tools/verify.mjs
→ 23 项检查全部 PASS，0 失败
→ 离线 file:// 正常渲染（ready=true）
→ 页面运行时外部 HTTP(S) 请求：0；失败请求：0；控制台错误/异常：0
→ 静态合批：2247 → 95 个网格，61 个桶，0 失败；整帧 draw calls 约 156
→ 渲染统计：triangles 约 90 万（含阴影与后处理通道）、geometries 约 79、textures 26
→ 界面 7 张样式卡片、7 个热点（正立面可见 6 个，转入 3/4 后「转角圆廊」热点出现）
→ 拖动轨道旋转、预设镜头补间、日夜过渡、线框、自动环绕、面板开合重构、参考图灯箱全部通过
```

- 全部 23 项检查的逐条记录、设计审计（1600px / 390px 均为 **0 违规**）和渲染统计见 **[docs/verification.md](docs/verification.md)**。
- 场景验收截图位于 [`screenshots/`](screenshots/)；均为 1600 × 1000、界面隐藏的干净画面（`ui-overview.png` 为界面验收图）。

---

## 7. 重新构建与维护

只有修改 `src/` 后才需要重新打包；普通查看与演示不需要 Node 或任何安装。

```powershell
# 在项目目录内（Windows）：
.\tools\build.cmd
# 或直接运行 PowerShell 脚本（若执行策略拦截 .ps1，请使用上面的 .cmd）：
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\build.ps1
```

- 构建脚本优先使用工作区 `web/node_modules/.bin/esbuild`（当前为 0.28.2），否则使用 PATH 中的 `esbuild`；通过 `NODE_PATH` 解析 three.js。
- 若需要更新 three.js：把新的 `three.module.min.js` 放入 `vendor/`，更新 `vendor/three-LICENSE.txt`，并在重新构建前用新版本的 `node_modules/three` 作为解析来源；同步更新 `docs/verification.md` 中的版本与统计。
- 重新验收（需要 Node 22+ 与 Edge，无需安装任何 npm 包）：

```powershell
node tools\verify.mjs            # 跑全部检查并重新生成 screenshots/
node tools\verify.mjs --no-shots # 只跑检查，不动截图
node tools\verify.mjs --snap --query="?ui=0&view=front&mode=dusk" --out="C:\temp\front.png"  # 单张快速截图
```

> 说明：在受限的 Windows 沙箱内启动 Edge 可能因进程间通信（Mojo/命名管道）被拦截而失败；此时请在正常桌面环境或放开权限的终端中运行验收脚本。脚本本身不需要管理员权限。

---

## 8. Blender 文件与导出件

除离线网页外，[`blender/`](blender/README.md) 目录里提供了 **可直接用 Blender 打开的 `.blend` 文件**（由本机 Blender 5.3.0 实际导入、保存、重新打开并用 EEVEE 渲染验证），以及生成它们的 GLB 源文件：

| 文件 | 说明 | 对象 / 网格 | 体积 |
| --- | --- | --- | --- |
| [villa-full-editable.blend](blender/villa-full-editable.blend) | Blender 5.3 场景，保留建筑/庭院两个集合与层级 | 2,420 / 2,265 | 8.44 MB |
| [villa-lightweight-merged.blend](blender/villa-lightweight-merged.blend) | Blender 5.3 场景，按材质合并，打开与渲染更快 | 68 / 65 | 11.90 MB |
| [villa-full-editable.glb](blender/villa-full-editable.glb) | 完整可编辑 GLB 源文件（glTF 2.0） | 2,420 节点 / 2,265 网格节点 | 21.48 MB |
| [villa-lightweight-merged.glb](blender/villa-lightweight-merged.glb) | 按材质合并轻量 GLB 源文件 | 68 节点 / 65 网格 | 19.55 MB |

- **直接打开**：用 Blender 5.3 或更新版本打开 `.blend` 即可；Layout 视口已预置为材质预览并取景到建筑 3/4 视角，贴图全部打包，不依赖外部文件；完整版分 `01 · 建筑 Architecture` 与 `02 · 庭院 Garden` 两个集合。`.blend` 由 5.3.0 保存，旧版 Blender 请改用同目录的 GLB 或运行转换脚本重新生成。
- **实际 Blender 验证**：每个 `.blend` 都在新的 Blender 进程中重新打开，逐项检查通过（15 项/套）：对象/网格/材质/贴图数量、贴图全部打包、无空网格、无相机/灯光/动作/链接库、README 文本、米制单位、Layout 视口状态、三角形数量正常，并将临时相机与灯光加入内存后用 EEVEE 实际渲染 1600×1000 预览（不写回 `.blend`）。预览见 [previews/blender-full-editable.png](blender/previews/blender-full-editable.png) 与 [previews/blender-lightweight-merged.png](blender/previews/blender-lightweight-merged.png)。
- **范围保持一致**：`.blend` 与 GLB 均不含相机、灯光、动画与喷泉水景（池水、水面、水柱、弧形水线、水珠粒子全部移除，只保留石质喷泉基座与水盘）；glTF 不支持的 bumpMap 已去掉，颜色贴图、粗糙度/金属度、透明与自发光保留；25 组实例化网格已烘焙，花丛简化为低面数八面体。
- **校验与记录**：GLB 通过结构/语义校验与 Three.js `GLTFLoader` 回读渲染（两套均 38 材质、8 张内嵌 PNG、0 相机/灯光/动画/外部 URI；GLB 统计 401,688 三角形；轻量版在 Blender 中按 loop triangles 统计为 400,567）。导入步骤、范围差异、哈希与重建命令见 [blender/README.md](blender/README.md)，完整数据见 [blender/manifest.json](blender/manifest.json)。

## 9. 范围与已知边界

- **只做建筑外观与庭院**：没有室内房间、可进入漫游或人物；窗后是程序化暖光贴图与自发光材质，不是真实透明玻璃与室内几何。
- **以正立面为主、侧后为推断**：参考图只有正立面和部分右侧 3/4 视角；左后侧、后立面、屋顶后坡、烟囱与远景树列属于合理补全，依据见 [docs/style-analysis.md](docs/style-analysis.md) 第 5 节。
- **程序化风格化，不追求照片级**：材质细节（砌缝、石板、窗景）是程序化近似；植物采用风格化低多边形球/锥/团块，不是写实植被资产。这样换来确定性、可离线运行、较小体积与可接受的加载速度。
- **前庭两侧围栏**：围栏与小门沿前庭两侧布置（没有横跨正立面视线的前门），因此在正立面镜头中只在画面最左右边缘出现；转入 3/4 视角后小门位于前景。这是为了避免遮挡正立面而做的构图选择。
- **性能参考**：负载最重的是全屏 1600×1000 下的泛光与阴影通道；在较旧核显或高 DPI 移动设备上如感卡顿，可缩小窗口或降低系统缩放。移动端仅做了基础竖屏适配（自动后退取景、底部面板抽屉、可横向滚动控制栏），不是主要验收目标。
- **参考图**：`assets/reference.jpg` 为用户提供的原始参考图，仅作对照与灯箱展示，未做内容修改；three.js 及其 addons 遵循 MIT 许可（见 `vendor/three-LICENSE.txt`），其余场景代码与文档为本项目原创。
