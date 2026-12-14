# 验收记录

本文件记录 2026-12-14 最终一次交付验收的环境、命令、逐项结果与已知边界。项目文件与截图均与该次运行对应。

## 1. 环境

| 项目 | 版本 / 说明 |
| --- | --- |
| 操作系统 | Windows（工作区 `D:\360MoveData\Users\14772\Desktop\AIGC`） |
| 浏览器 | Microsoft Edge `154.0.4258.37`，`--headless=new`，窗口 1600 × 1000，设备像素比 1 |
| WebGL | 硬件 WebGL（脚本默认 `--enable-gpu`；本次未设置 `VILLA_SWIFTSHADER=1`，即未强制软件光栅） |
| Node.js | v24.16.0（验收脚本使用内置 `fetch` 与 `WebSocket`，不依赖 npm 包） |
| three.js | 0.180.0（MIT，`vendor/three.module.min.js`，打包进 `app.js`） |
| esbuild | 0.28.2（仅开发期重新打包使用，位于工作区 `web/node_modules`） |
| 离线加载方式 | `file:///.../european-villa-threejs/index.html?...`，不启动本地服务器 |
| 设计审计 | 同一页面经 `tools/serve.mjs` 在 `http://127.0.0.1:8765/` 提供，仅本机回环 |

## 2. 执行的命令

```powershell
# 项目目录：D:\360MoveData\Users\14772\Desktop\AIGC\european-villa-threejs
cmd /c "tools\build.cmd"          # 生成 app.js（esbuild 0.28.2，656–662 KB）
node tools\verify.mjs             # 23 项检查 + 5 张验收截图
design_audit                      # 分别以 1600px、390px 视口审计
```

重新打包输出：`Built app.js (661.8 KB)`（源文件大小在不同版本/压缩下约 656–662 KB；当前交付的 `app.js` 为 677,710 字节）。

## 3. 自动化检查结果（23 / 23 通过）

| # | 检查 | 结果 | 实测证据 |
| --- | --- | --- | --- |
| 1 | `file://` 离线打开并完成首次渲染 | PASS | `ready=true`，`frames=35`，整帧 `calls=156`，`triangles=900,872` |
| 2 | 静态合批生效 | PASS | `2247 → 95` 个网格；合并 61 个材质桶、移除 2238 个原始网格、`failedBuckets=0` |
| 3 | 无运行时错误（页面错误日志、控制台 error、未捕获异常） | PASS | 三项均为空 |
| 4 | 无外部网络资源（`performance` 资源条目过滤） | PASS | `externalResources=[]` |
| 5 | 线框模式可切换 | PASS | `wireframe=true`，随后关闭恢复正常 |
| 6 | 带界面模式加载正常 | PASS | `panelOpen=true`、`hotspotsVisible=true`、`cards=7`、`hotspots=7`、正立面可见 6 个热点 |
| 7 | 七个样式要素与热点全部生成 | PASS | DOM 中 `.style-card` = 7，`.hotspot` = 7 |
| 8 | 展开面板时正立面自动左移让位并拉远 | PASS | 相机 `[5.168, 10.919, 39.108]` 与 `framedView('front')` 的 `[5.17, 10.92, 39.11]` 一致；x 偏移 > 1.5 |
| 9 | 点击「3/4 透视」完成镜头补间 | PASS | 结束相机 `[29.303, 6.086, 27.008]`，目标 `[4.693, 7.696, -3.122]`，与 `framedView('threeQuarter')` 一致 |
| 10 | 点击「白天」完成日夜过渡 | PASS | `mode=day` 且 `moodTransitioning=false`；随后切回黄昏 |
| 11 | 点击场景热点选中「转角圆廊」并展开卡片 | PASS | `activeStyleId=loggia`，卡片 `is-active=true`、`aria-expanded=true`，滚动后卡片完整落在列表视口内 |
| 12 | 点击样式卡片切换解析内容 | PASS | 点击 `garden` 卡片后 `activeStyleId=garden` |
| 13 | 样式面板可收起，构图回到居中 | PASS | 相机回到 `[22, 5.9, 26.4]`，与无面板占位的 `framedView` 一致 |
| 14 | 样式面板可重新展开，构图再次左移让位 | PASS | 相机 `[29.303, 6.086, 27.008]` 与展开状态 `framedView` 一致 |
| 15 | 热点标注可隐藏 | PASS | 点击后 `#hotspots` 计算样式 `display:none`；再次点击恢复 |
| 16 | 界面线框按钮生效 | PASS | 点击后 `wireframe=true`；再次点击关闭 |
| 17 | 自动环绕开启后相机持续运动 | PASS | 两次采样间相机移动 ≥ 0.2 米（本次 0.22 米，阈值 0.2 米） |
| 18 | 选择预设视角会停止自动环绕并回到正立面 | PASS | `autoRotate=false`、`view=front`、相机 `[5.158, 10.919, 39.108]` 与 `framedView('front')` 一致 |
| 19 | 鼠标拖动可旋转轨道视角并清除预设高亮 | PASS | 模拟真实鼠标按下-移动-松开后相机移动 10.5 米，`view=null` |
| 20 | 参考图灯箱可打开并关闭 | PASS | 点击缩略图后 `#lightbox` 可见，点击关闭按钮后 `hidden=true` |
| 21 | 整个流程无外部 HTTP(S) 请求 | PASS | CDP `Network.requestWillBeSent` 未出现任何外部 `http(s)` 请求 |
| 22 | 整个流程无失败请求 | PASS | CDP `Network.loadingFailed`（忽略主动取消）为空 |
| 23 | 整个流程无控制台错误 / 异常 | PASS | CDP `Runtime.consoleAPICalled`（error）与 `Runtime.exceptionThrown` 均为空 |

最终状态摘要：`calls=156`、`triangles=900,872`、`geometries=78`、`textures=26`。其中 `triangles` 是整帧累计值，包含阴影贴图与后处理各通道的重复绘制，并不等于场景几何文件的三角形数。

> 与首次构建的对比：优化前整帧约 **3,830** 次 draw call、2,073 个几何对象；静态合批后为 **156** 次、约 78–79 个几何对象，画面在合并前后一致（验收截图可对照）。

## 4. 设计审计（design_audit）

| 视口 | 结果 | 字号种类 | 非中性色 |
| --- | --- | --- | --- |
| 1600 px | **No violations across 154 elements** | 13, 14, 15, 20, 36 px | 7 个（象牙白 `#f4efe6`、墨蓝黑 `#090d14`、暖金 `#d6ac70`、暖石色 `#cfc7b8`，以及仅用于建筑色板内容的三色：石板蓝 `#3d435e`、琥珀 `#f4b45f`、黄杨绿 `#3e5738`） |
| 390 px | **No violations across 140 elements** | 13, 14, 15, 20 px | 同上 7 个 |

审计过程中修正过的问题：

- 间距网格：`6 / 7 / 10 / 14 px` 的零散间距统一到 4px 网格（`.dock` 内边距 8px、`.dock-btn` 内边距 16px、`.hotspot-label` 内边距 8px 12px、`.swatch` 间距 8px）。
- 色板数量：把界面中的 4 级暖石色/3 级墨蓝色收敛为少量实色，并用透明度表达层级；建筑内容色板（象牙石、石板蓝、锻铁黑、琥珀窗光、黄杨绿）与界面令牌合并使用后总共 7 个实色。修正后 1600px 与 390px 均无违规。

## 5. 截图产物

所有场景截图均为 1600 × 1000 PNG、通过 `Page.captureScreenshot` 从真实渲染帧截取；`ui-overview.png` 为带完整界面的验收图。下表为本次运行的字节数与 SHA-256 前 16 位。

| 文件 | 尺寸 | 字节数 | SHA-256（前 16 位） | 内容 |
| --- | --- | --- | --- | --- |
| [front-dusk.png](../screenshots/front-dusk.png) | 1600 × 1000 | 1,464,767 | `2C0FAC90048B1AFC` | 正立面 · 黄昏（`ui=0`） |
| [three-quarter-dusk.png](../screenshots/three-quarter-dusk.png) | 1600 × 1000 | 1,502,613 | `E5EC819EDA6AEF7E` | 3/4 透视 · 黄昏（`ui=0`） |
| [rear-side-dusk.png](../screenshots/rear-side-dusk.png) | 1600 × 1000 | 1,334,381 | `BF3A6A5B23E45AC6` | 侧后视角 · 黄昏（`ui=0`） |
| [front-day.png](../screenshots/front-day.png) | 1600 × 1000 | 1,336,408 | `FA0B38A03FDC4A35` | 正立面 · 白天（`ui=0`） |
| [ui-overview.png](../screenshots/ui-overview.png) | 1600 × 1000 | 1,592,635 | `D391890FE2A90795` | 界面总览（`ui=1&view=front&mode=dusk&panel=1&hotspots=1`） |

说明：PNG 字节数会随喷泉水珠动画的截帧时刻有数百字节浮动；哈希对应本次交付文件。

## 6. 页面加载的资源与离线自检

- `file://` 页面实际加载：`index.html`、`styles.css`、`app.js`、`assets/reference.jpg`（仅作为 `<img>` 缩略图与灯箱显示）。
- 没有外部字体、CDN 脚本、远程贴图、分析脚本或接口调用；`app.js` 内已打包 three.js r180、OrbitControls、EffectComposer、RenderPass、UnrealBloomPass、OutputPass。
- 参考图缩略图与灯箱使用相对路径 `./assets/reference.jpg`；即使移除该图片，三维场景与其界面仍可运行，只是缩略图与灯箱图会缺失。
- 未打开页面时不需要 Node、Python、Blender、GPU 权重或任何 API Key。

## 7. 未覆盖与已知限制

- **未做真实人工逐项视觉打分**：本记录中的「通过」指自动化检查、截图人工自审与 `design_audit` 均无异常；它不等同于独立第三方评审。截图评价属于制作者自审。
- **移动端仅做基础适配**：390 × 844 视口做过截图与设计审计（0 违规），但未在多种真机浏览器、不同 DPR 与触摸手势上系统回归；底部控制栏在窄屏可横向滚动。
- **GPU 差异**：验收环境使用硬件 WebGL（Edge 154）。在强制 SwiftShader 或较旧驱动上帧率会下降，但静态合批后 draw call 数量较低，预期仍可交互。
- **浏览器差异**：未在 Firefox / Safari 上实测；代码使用 WebGL2 / ES2020 语法、`inert` 属性、`backdrop-filter`，现代 Chromium 系浏览器支持完整；旧浏览器可能缺少部分视觉效果。
- **内容范围**：外观与庭院；不含室内、人物、真实透明窗后空间、照片级贴图与 HDR 环境。侧后、后立面与远景树列属于推断补全（见 `docs/style-analysis.md` 第 5 节）。
- **CDP 与沙箱**：在受限 Windows 沙箱中启动 Edge 可能因 Mojo/命名管道权限失败（`platform_channel.cc` 拒绝访问）；本次验收在正常桌面环境执行。验收脚本本身不需要管理员权限。

## 8. Blender 文件与导出件校验（追加）

在网页版验收之后，项目内新增了 [`blender/`](../blender/README.md) 目录，提供两套可直接用 Blender 打开的 `.blend`（完整可编辑版与按材质合并轻量版；不包含相机、灯光、动画与喷泉水景），以及生成它们的 GLB 源文件：

- GLB 导出：`node blender/tools/export-gltf.mjs`（无头 Edge + `GLTFExporter`，`trs=true`、`embedImages=true`、二进制 GLB）。
- GLB 结构校验：`node blender/tools/validate-glb.mjs` 对两套 GLB 均 PASS（0 错误、0 警告）；检查 GLB 头/分块、bufferView/accessor 边界、PNG 内嵌签名、节点/场景/材质/纹理引用，以及无相机/灯光/动画/外部 URI/实例化或压缩扩展等断言。
- GLB 回读：两套均经 Three.js `GLTFLoader.parseAsync` 加载并渲染预览图；完整版 2,265 网格 / 401,688 三角形，轻量版 65 网格 / 401,688 三角形，38 材质、8 张内嵌 PNG、0 空网格。GLB 体积：完整版 22,522,332 字节（SHA-256 前 16 位 `165907F3FE5371DB`），轻量版 20,502,760 字节（`2456F85D392C2BF8`）。
- **`.blend` 实际转换（Blender 5.3.0，`F:\SteamLibrary\steamapps\common\Blender\blender.exe`）**：`node blender/tools/build-blends.mjs` 以空工厂场景导入两套 GLB、整理 Collection、设置材质预览视口与 3/4 取景后保存 `.blend`，再**另起 Blender 进程重新打开**并校验：
  - `villa-full-editable.blend`：8,853,625 字节（8.44 MB，SHA-256 前 16 位 `C08CE36B777BF5FE`）；2,420 对象 / 2,265 网格 / 155 空物体；401,688 三角形；38 材质；8 张打包贴图；0 相机/灯光/动作/链接库；集合 `建筑 Architecture` 1,843 + `庭院 Garden` 577。
  - `villa-lightweight-merged.blend`：12,475,408 字节（11.90 MB，SHA-256 前 16 位 `BC39FA1695ED5375`）；68 对象 / 65 网格 / 3 空物体；400,567 三角形（Blender 的 loop triangles 口径，比 GLB 统计少 1,121）；38 材质；8 张打包贴图；0 相机/灯光/动作/链接库；单一集合 68 个对象。
  - 每套 `.blend` 的 15 项检查全部 PASS（文件实际加载、对象/材质/贴图数量、贴图全部打包、无空网格、无相机/灯光/动作/链接库、README 文本、米制单位、Layout 视口 `MATERIAL` + `PERSP` 且已取景、三角形数量、EEVEE 渲染成功）；并在临时内存相机/灯光下用 EEVEE 实际渲染 1600×1000 预览（完整版 4.27 秒、轻量版 2.11 秒，不写回 `.blend`）。
  - 预览图：[blender-full-editable.png](../blender/previews/blender-full-editable.png)（1,899,896 字节，SHA-256 前 16 位 `67923A4658E4C55D`）；[blender-lightweight-merged.png](../blender/previews/blender-lightweight-merged.png)（1,899,633 字节，`100BC6D30D25840F`）。
- 细节、打开方式（Blender 5.3+、坐标朝向、集合与视口状态）、范围差异与重建命令见 [blender/README.md](../blender/README.md) 与 [blender/manifest.json](../blender/manifest.json)。
