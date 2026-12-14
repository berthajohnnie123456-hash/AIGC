# Blender 文件与导出件 · 法式新古典宅邸

本目录提供 **可直接用 Blender 打开的 `.blend` 文件**，以及生成它们的 glTF 2.0 源文件（`.glb`）。两套 `.blend` 都由本机 **Blender 5.3.0**（`F:\SteamLibrary\steamapps\common\Blender\blender.exe`）实际导入、保存，并在新的 Blender 进程里重新打开、检查与 EEVEE 实际渲染过。

| 文件 | 类型 | 适合用途 | 对象 / 网格 | 三角形（Blender 统计） | 体积 |
| --- | --- | --- | --- | --- | --- |
| [villa-full-editable.blend](villa-full-editable.blend) | **Blender 5.3 场景** | **双击直接打开**，在 Blender 里继续编辑：保留建筑/庭院集合与所有构件 | 2,420 / 2,265 | 401,688 | 8.44 MB |
| [villa-lightweight-merged.blend](villa-lightweight-merged.blend) | **Blender 5.3 场景** | **双击直接打开**，快速查看、布光与渲染：按材质合并为 65 个网格 | 68 / 65 | 400,567 | 11.90 MB |
| [villa-full-editable.glb](villa-full-editable.glb) | glTF 2.0 源文件 | 跨软件交换、重新导入，或给旧版 Blender 用 | — | 401,688 | 21.48 MB |
| [villa-lightweight-merged.glb](villa-lightweight-merged.glb) | glTF 2.0 源文件 | 跨软件交换、重新导入 | — | 401,688 | 19.55 MB |

> `.blend` 由 Blender 5.3.0 保存，**建议使用 Blender 5.3 或更新版本打开**（Blender 的新版本可以读旧文件，但旧版本通常打不开新版本保存的 `.blend`）。如果你的 Blender 版本较旧，请打开同目录的 `.glb`（`文件 → 导入 → glTF 2.0`），或运行 `node tools/build-blends.mjs` 用你本机版本重新生成 `.blend`。

![完整可编辑版 .blend 的 Blender EEVEE 预览](previews/blender-full-editable.png)

![轻量版 .blend 的 Blender EEVEE 预览](previews/blender-lightweight-merged.png)

> 上面两张是**重新打开 `.blend` 后用 Blender EEVEE 实际渲染**的预览（1600×1000）：预览用的相机、主光与补光只存在于验证脚本的内存中，不写回 `.blend`。更早的 [previews/full-editable.png](previews/full-editable.png) 与 [previews/lightweight-merged.png](previews/lightweight-merged.png) 是 GLB 经 Three.js `GLTFLoader` 回读的对照预览。

---

## 1. 打开 `.blend` 后会看到什么

1. 直接用 Blender 5.3+ 打开 `villa-full-editable.blend` 或 `villa-lightweight-merged.blend`；不需要安装插件、不需要重新导入、贴图不依赖外部路径。
2. **Layout 工作区的 3D 视口已预先设置为「材质预览（Material Preview）」并且取景到建筑 3/4 视角**（与网页版的 3/4 构图一致），打开即可看到带贴图、自发光窗灯与暖色室内效果的整体外观。若窗口尺寸变化后视角不理想，用鼠标中键环绕、滚轮缩放，或按 `Numpad 1` 正视图、`Home` 居中即可。
3. **坐标与单位**：公制，1 单位 = 1 米；建筑宽约 21.6 m、进深约 12.8 m、总高约 15.3 m；Z 轴向上，地面在 Z = 0，**建筑正面朝 −Y**（`Numpad 1` 正视图即可看到正立面）。
4. **集合组织**：
   - 完整版：`01 · 建筑 Architecture`（1,843 个对象）与 `02 · 庭院 Garden`（577 个对象）两个集合，保留 `villa` / `garden` 顶层空物体与 `central-pavilion`、`bow-left`、`bow-right`、`mansard-roof`、`side-loggia`、`fountain`、`front-steps` 等子层级。空物体只是分组节点，可保留、隐藏或删除。
   - 轻量版：单一集合 `Maison Lumière · Lightweight`，63 个按材质合并的不透明网格 + 2 个透明灯罩网格，加 3 个分组空物体。
5. **材质与贴图**：38 个 PBR 材质（Principled BSDF）与 8 张 **已打包** 的 PNG 贴图（石灰岩、蓝灰石板、铺地、覆土、草地、3 个暖光窗景）；窗灯、壁灯、吊灯灯泡与路灯灯罩保留自发光。无外部文件依赖、无链接库。
6. **世界与渲染设置**：包含名为 `Lumière · Dusk World` 的深蓝暮色世界背景；色彩管理为 AgX；渲染引擎预设为 `BLENDER_EEVEE`，分辨率 1600×1000。为了让配色与预览一致，建议沿用 AgX。
7. **内含说明文本**：Blender 的文本编辑器里有一个 `README · 使用说明` 文本数据块，写了同样的坐标、范围与渲染提示；场景自定义属性里也记录了来源与变体名。

**文件里没有**：相机、灯光、动画、喷泉水景（见第 3 节）。所以打开后可直接在视口里看材质与造型；若要按 `F12` 渲染，请先自行添加相机与灯光（见第 5 节）。

---

## 2. 实际转换与校验记录（Blender 5.3.0）

转换流程（每个 GLB 独立执行，互不污染）：

1. `Blender --background --factory-startup` 启动，调用 `bpy.ops.wm.read_factory_settings(use_empty=True)` 清空默认场景（默认立方体/相机/灯光/材质都不保留）。
2. 调用 Blender 内置 `bpy.ops.import_scene.gltf()` 导入 GLB。
3. 把对象重新链接到干净的 Collection，保留父子关系；设置单位、世界、色彩管理、EEVEE、3D 视口材质预览与 3/4 取景。
4. `bpy.ops.wm.save_as_mainfile(compress=True)` 保存 `.blend`。
5. **另起一个 Blender 进程**打开刚保存的 `.blend`：检查对象/材质/贴图/相机/灯光/动画/集合/视口状态，并在内存中临时添加相机与两盏灯，用 EEVEE 实际渲染 1600×1000 PNG（不保存回 `.blend`）。

| 校验项 | 完整版 `.blend` | 轻量版 `.blend` |
| --- | --- | --- |
| 导入并保存结果 | FINISHED，导入 6.4 秒 | FINISHED，导入 1.4 秒 |
| 保存文件体积 | 8,853,625 字节（8.44 MB，压缩保存） | 12,475,408 字节（11.90 MB，压缩保存） |
| 重新打开后的对象数 | 2,420（网格 2,265 + 空物体 155） | 68（网格 65 + 空物体 3） |
| 网格 / 空网格 | 2,265 / 0 | 65 / 0 |
| 材质 / 贴图（全部打包） | 38 / 8 张 PNG（全部 packed） | 38 / 8 张 PNG（全部 packed） |
| 三角形（`loop_triangles`） | 401,688（与 GLB 统计一致） | 400,567（比 GLB 统计少 1,121，约 0.28%；导入器对合并网格的三角化/清理口径差异，不影响外观） |
| 相机 / 灯光 / 动作 / 链接库 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| 集合 | 建筑 1,843 + 庭院 577 | Maison Lumière · Lightweight 68 |
| README 文本数据块 | 有（`README · 使用说明`） | 有（`README · 使用说明`） |
| 单位 / 色彩管理 / 引擎 | METRIC（scale 1.0）/ AgX / BLENDER_EEVEE | 同左 |
| Layout 视口（重新打开后验证） | `MATERIAL` / `PERSP` / 距离 35.858 / 目标 (0.6, −0.2, 7.3) / clipEnd 600 | 同左 |
| EEVEE 实际渲染预览 | PASS，4.27 秒，[previews/blender-full-editable.png](previews/blender-full-editable.png) | PASS，2.11 秒，[previews/blender-lightweight-merged.png](previews/blender-lightweight-merged.png) |
| 逐项检查（每套 15 项） | 全部 PASS | 全部 PASS |
| SHA-256（前 16 位） | `C08CE36B777BF5FE` | `BC39FA1695ED5375` |

每套 `.blend` 的 15 项检查为：文件已实际加载、网格对象数量、材质数量、内嵌贴图数量、贴图全部打包、无空网格、无相机对象、无灯光对象、无动画动作、无外部链接库、包含 README 文本说明、米制单位、Layout 视口为材质预览且已取景、三角形数量正常、EEVEE 实际渲染成功。

完整报告（导入步骤、材质列表、视口数值、渲染耗时、每项检查结果等）保存在 [manifest.json](manifest.json) 的 `variants[].blend` 与 `blendConversion` 字段中。

---

## 3. 与网页版、与 GLB 的范围差异

| 项目 | `.blend` 与 GLB 的处理方式 |
| --- | --- |
| **喷泉水景** | 均**不包含**：池水、上/下盘水面、中央水柱、弧形水线、水珠粒子全部移除，只保留石质喷泉基座、外池、立柱、上下水盘、顶部花饰与池沿小地灯球（“干池”静态造型）。 |
| **相机与灯光** | `.blend` 与 GLB 都不包含相机、灯光对象。`.blend` 里的窗灯、壁灯、灯泡、灯罩是自发光材质；预览图中的相机/灯光只是验证时临时添加，不写回文件。 |
| **动画** | 无。`.blend` 里没有 Action，帧范围为 1–1。 |
| **实例化** | 25 组 `InstancedMesh`（5 组檐口齿饰 + 20 组花丛，共 1,832 个实例）在 GLB 阶段已烘焙为普通网格，`.blend` 中也是普通网格，不依赖任何 Blender 修改器或几何节点。 |
| **花丛** | 导出时简化为单个低面数八面体（8 个三角形），位置、数量与白/粉配色保持；近看重于风格化点缀。 |
| **凹凸贴图** | glTF 不支持 `bumpMap`，导出 GLB 时移除了石灰岩/石板/铺地的凹凸贴图；`.blend` 继承了这一处理，但保留颜色贴图、粗糙度、金属度、透明度与自发光贴图。 |
| **轻量版合并** | 不透明构件按材质合并为 63 个网格桶（之后重新焊接顶点并建索引），再加 2 个透明灯罩网格；父级分组基本清空。完整版保留层级与每个构件。 |
| **天空、雾、泛光/后期、UI、热点** | 属于网页运行态效果，不在 GLB / `.blend` 内；`.blend` 只带一个深蓝暮色 World 背景色。 |
| **完整版共享网格** | GLB 中 2,194 个网格定义对应 2,265 个网格节点（71 个节点复用相同网格定义）；在 Blender 中这些对象可能共享网格数据，单独编辑前可用 `Object → Relations → Make Single User` 断开。 |

---

## 4. 哈希清单

| 文件 | 字节数 | SHA-256 前 16 位 | 备注 |
| --- | --- | --- | --- |
| [villa-full-editable.blend](villa-full-editable.blend) | 8,853,625 | `C08CE36B777BF5FE` | 完整可编辑 `.blend` |
| [villa-lightweight-merged.blend](villa-lightweight-merged.blend) | 12,475,408 | `BC39FA1695ED5375` | 轻量合并 `.blend` |
| [villa-full-editable.glb](villa-full-editable.glb) | 22,522,332 | `165907F3FE5371DB` | 完整可编辑 GLB 源文件 |
| [villa-lightweight-merged.glb](villa-lightweight-merged.glb) | 20,502,760 | `2456F85D392C2BF8` | 轻量合并 GLB 源文件 |
| [previews/blender-full-editable.png](previews/blender-full-editable.png) | 1,899,896 | `67923A4658E4C55D` | Blender EEVEE 实际渲染（1600×1000） |
| [previews/blender-lightweight-merged.png](previews/blender-lightweight-merged.png) | 1,899,633 | `100BC6D30D25840F` | Blender EEVEE 实际渲染（1600×1000） |
| [previews/full-editable.png](previews/full-editable.png) | 1,239,189 | `182F04412651CD9F` | GLB 经 GLTFLoader 回读预览（1600×1000） |
| [previews/lightweight-merged.png](previews/lightweight-merged.png) | 1,239,188 | `4538705C1063B850` | GLB 经 GLTFLoader 回读预览（1600×1000） |

完整 SHA-256 与逐项统计见 [manifest.json](manifest.json)。

---

## 5. 在 Blender 中布光渲染的建议

`.blend` 按之前确认的范围**不带相机与灯光**。要按预览图的黄昏氛围渲染：

- **相机**：位置约为 Blender 坐标 `(22.0, −26.4, 5.9)`，看向目标 `(0.6, −0.2, 7.3)`；水平传感器 36 mm、焦距约 30.9 mm（垂直视场约 40°），画幅 1600×1000（16:10）。这与预览图的 3/4 构图一致。
- **主光**：暖色 Sun（颜色约 `(1.0, 0.79, 0.62)`，强度约 3.5 W/m²），从正立面左前上方照射；在 Blender 里可放一个空物体当目标，让 Sun 的 `-Z` 轴指向建筑中心。
- **补光**：冷色 Sun（颜色约 `(0.58, 0.70, 1.0)`，强度约 0.9 W/m²），从建筑右后上方补光，避免背光面死黑。
- **世界**：文件自带 `Lumière · Dusk World`（深蓝背景，强度 0.55）；EEVEE 默认设置下即可获得预览图中的观感。
- **引擎**：文件预设 `BLENDER_EEVEE`；改用 Cycles 也可，材质为 Principled BSDF，贴图已打包。预览图使用 EEVEE、128 次采样、AgX 色彩管理，单张渲染约 2–4 秒（本机）。
- 若要恢复网页版的石材凹凸细节，可在 `limestone-wall` / `slate-roof` / `pavers` 材质里自行添加 Bump 或 Displacement 节点，或在 Three.js 侧把凹凸转成法线贴图后重新导出。

---

## 6. 重新生成

### 6.1 从 `src/` 重新导出 GLB（只在修改 Three.js 场景或导出范围时需要）

需要：Windows、Microsoft Edge 或 Chrome、Node 22+；打包导出器还需要工作区 `web/node_modules` 里的 esbuild 与 three.js（仅开发期使用）。在当前 `blender/` 目录下：

```powershell
tools\build-exporter.cmd            # 把 tools/exporter-entry.js 打包为 exporter.bundle.js
node tools/export-gltf.mjs          # 无头 Edge 重建场景 → 两套 GLB + 预览 + manifest
```

### 6.2 从 GLB 重新生成 `.blend` 并校验（只在 Blender 版本/导入参数变化，或想重新保存时）

需要本机安装 Blender；脚本会自动查找 `F:\SteamLibrary\steamapps\common\Blender\blender.exe` 与常见安装路径，也可以用 `--blender="路径\blender.exe"` 或 `BLENDER_PATH` 环境变量指定。默认路径与当前机器一致（Blender 5.3.0）。

```powershell
# 在 blender/ 目录下：
node tools\build-blends.mjs
# 指定 Blender 或跳过 EEVEE 预览（只导入、保存、检查）：
node tools\build-blends.mjs --blender="F:\SteamLibrary\steamapps\common\Blender\blender.exe"
node tools\build-blends.mjs --no-render
```

该命令依次执行：

1. `blender --background --factory-startup --python tools/import_glb_to_blend.py -- --glb ... --blend ... --variant full|compact --report ...`
2. `blender --background <保存的 .blend> --python tools/verify_blend.py -- --report ... --render ... --expect-meshes ...`
3. 读取两份报告，校验通过后把 `.blend` 的体积、SHA-256、预览图、15 项检查与导入步骤写入 [manifest.json](manifest.json) 的 `variants[].blend` 与 `blendConversion`；最终结果必须为 `PASS`。

### 6.3 单独运行校验脚本

```powershell
# 结构校验 GLB
node tools\validate-glb.mjs ..\villa-full-editable.glb ..\villa-lightweight-merged.glb
# 在本机 Blender 里打开 .blend 并渲染一张临时预览（不写回 .blend）
& 'F:\SteamLibrary\steamapps\common\Blender\blender.exe' --background ..\villa-full-editable.blend --python tools\verify_blend.py -- --report report.json --render preview-test.png --expect-meshes 2265 --expect-materials 38 --expect-images 8
```

### 6.4 文件结构

```text
blender/
├── README.md                          本说明
├── villa-full-editable.blend          完整可编辑 .blend（Blender 5.3.0，8.44 MB）
├── villa-lightweight-merged.blend     按材质合并轻量 .blend（Blender 5.3.0，11.90 MB）
├── villa-full-editable.glb            完整可编辑 GLB 源文件（21.48 MB）
├── villa-lightweight-merged.glb       按材质合并轻量 GLB 源文件（19.55 MB）
├── manifest.json                      导出/转换清单与逐项校验记录
├── previews/
│   ├── blender-full-editable.png      Blender EEVEE 实际渲染（完整版 .blend）
│   ├── blender-lightweight-merged.png Blender EEVEE 实际渲染（轻量版 .blend）
│   ├── full-editable.png              GLTFLoader 回读预览（完整版 GLB）
│   └── lightweight-merged.png         GLTFLoader 回读预览（轻量版 GLB）
└── tools/
    ├── exporter-entry.js              GLB 导出入口源码（重建场景、清理、烘焙、导出、回读）
    ├── exporter.html                  无头导出器页面
    ├── exporter.bundle.js             打包后的导出器（开发工具，非运行时）
    ├── build-exporter.cmd             重新打包导出器
    ├── export-gltf.mjs                CDP 驱动：取回 GLB/预览图并写盘
    ├── validate-glb.mjs               零依赖 GLB 结构与语义校验器
    ├── import_glb_to_blend.py         Blender 导入/集合整理/视口设置/保存 .blend
    ├── verify_blend.py                Blender 重新打开校验 + EEVEE 预览渲染
    └── build-blends.mjs               驱动两套 .blend 的生成、校验与 manifest 更新
```

---

## 7. 常见问题

- **打不开 `.blend`**：确认 Blender 版本为 5.3 或更新；旧版 Blender 请用同目录的 GLB 导入，或运行 `node tools/build-blends.mjs --blender="你的 Blender 路径"` 重新保存一份对应你版本的 `.blend`。
- **视口是灰模/线框**：`Z` → 选择 `Material Preview`（材质预览）；或检查 Layout 工作区的 3D 视口 shading 是否为 Material Preview。
- **窗灯不亮**：材质为 Principled BSDF，Emission 由自发光贴图驱动；若在 EEVEE/Cycles 中未看到发光，选中对应 `window-glow-*` 等材质确认 Emission Strength 是否被旧版本归零，手动设为约 1–2 即可。
- **找不到对象**：完整版按集合分到 `01 · 建筑 Architecture` 与 `02 · 庭院 Garden`，对象名前缀对应所属组（如 `bow-left-glass`、`mansard-roof-front`）；轻量版对象以 `merged-材质名` 命名。
- **需要水体、相机或灯光**：按已确认范围本目录的 GLB 与 `.blend` 均不含喷泉水景、相机与灯光；若以后需要“带水、带灯光、带相机”的版本，可在 `tools/exporter-entry.js` 的 `stripForExport()` 中放开相应对象并重新运行两条导出链路。
