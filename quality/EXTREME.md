# TRELLIS 极致质量 · 本地两阶段采样

## 启用

在项目根目录启动 `start.cmd` 与 `start-trellis.cmd`。已经运行的服务无需重复启动。Blender 5.3 的 Forma Agent 1.3.0 安装包位于 `outputs/blender/forma_agent.zip`，安装方法见 [插件说明](../blender/README.md)。升级前已打开的窗口需先保存再重启。

按 N → Forma Agent → 连接 → TRELLIS · 本地生成 → 质量 → 极致质量 · 多候选择优。直接生成支持单图或双图，也可复用[视图组](../blender/VIEWS.md)。推荐勾选分阶段预览和生成后自动检测修复。快速、精细、高精三档保留，默认精细。两个本机接口 `POST /api/studio` 和 `POST /api/viewsets/{id}/build` 均接受 `profile=extreme`。此模式不触发外部服务。生成新视图属于独立操作。

## 候选与记录

- [空间结构](../inference/extreme.py) 对照组仅轮换已有原图，建筑 28 步，其他 30 步。再以相同种子和偏移 137 的种子各跑 34、32 步。用 64 × 64 掩码和共用水平转角搜索轮廓，得分为首图 60% 加所有原图均值 40%。每个结构最多保留 33,000 个占用体素，超过时逐级缩小网格。若有有效对照组，保留它和最佳挑战者。结构排序不拟合俯仰。
- [SLAT](../inference/quality_batch.py) 依次采样，控制组 32 步，挑战者 36 步。挑战者优先使用首图，随进度衰减引导强度。生成视图仅在中段各参与一次混合，结构权重 15%，细节权重 10%。若只选生成图，系统会把所选视图当作条件，结果缺少实拍依据。
- [几何](./geometry.py) 与 [贴图](./bake.py) 分别处理每个候选，目标约 18 万面。对带明确角度的建筑视图组，真实正面与水平斜面相差 25° 至 65° 时，在 0.8 至 1.2 倍之间尝试进深修正。轮廓 IoU 增量至少 0.015 才启用。2K 底色优先使用原图，生成视图仅弱补低置信区域的低频颜色。
- [复检](./extreme_rank.py) 先区分有无几何异常，再按贴图后视觉分 58%、原始模型视觉分 42% 减去薄层、碎片和几何扣分排序。任一精修失败记录错误，其余有效候选继续参评。全失败则报错。先发布首个结构预览，精细网格和纹理来自最终获选候选。沿用[自动修复](./AUTO_REPAIR.md)和原件保留逻辑。
- 每次任务位于 `outputs/<id>/`，查看 `manifest.json`、`studio-gpu.log` 和 `studio.log`。在 `object/` 或 `villa/` 下查看 `structures.json`、`ss*.npy`、`selection.json` 及 `c*/result.json`、`review.json`、`bake.json` 和 `final.glb`。逐步引导记录依次为主视图、可选辅助视图、辅助权重和 CFG 强度。图像序号以任务内的 `poses.json` 为准。多候选会占用更多本地磁盘。

## 2026-12-15 基准

RTX 4060 8 GB，TRELLIS-image-large，Blender 5.3.0。每个素材复用既有视图组，精细模式取归档交付版。极致质量各运行两轮，第二轮调整背面补色和建筑进深。两轮产物均保留。完整对照见 `outputs/extreme-final/index.html`，只读数据见同目录 `summary.json`。

| 素材与角度 | 轮廓 IoU | SSIM | LPIPS | 采样峰值 MiB | 生成秒数 |
|---|---|---|---|---|---|
| 三羊正面 | 0.910 → 0.921 | 0.747 → 0.788 | 0.131 → 0.103 | 3775 → 3291 | 194 → 248 |
| 别墅正面 | 0.908 → 0.874 | 0.514 → 0.721 | 0.133 → 0.115 | 6133 → 5787 | 169 → 315 |
| 别墅右前方 | 0.823 → 0.814 | 0.076 → 0.183 | 0.293 → 0.285 | 同一模型 | 同一模型 |

两组获选模型均为 34/36 步。显存统计采用 PyTorch 采样阶段峰值，计时到生成纹理模型为止。旧三羊交付件检出 44 个相交三角面，新版为 0。旧别墅的原坐标检测为 0，归一化复查为 178，结果对近共面舍入敏感。新版别墅两种检查均为 0。薄层占比分别由 5.12% 升到 5.50%、0.49% 升到 6.23%。需复核雕塑底座、背面、别墅屋顶及栏杆。

两组正面满足基础可见主体指标，别墅斜面 SSIM 未达标。两组均未达 [P1 展示目标](../TODO.md)。原图同时用于贴图与比对，缺少独立留出照片。真实相机参数未知。报告含固定机位、24 向纹理和素模、八向薄层检查。人工验收待定。

## 复现

本机已有视图组时，可在插件恢复三羊 `8aa6c934b68b4133aae63a24e0294e4e`，选 02345，种子 2026。别墅 `1d26413c7a8a49b981c83491829d74ef`，选 012345，种子 917。后台端到端入口为 `blender/tests/views.py -- <新输出名> <视图组> <选择> --extreme`，别墅输出名需包含 villa。独立进程会生成新任务。

以下命令从本机归档重新生成对照，使用新目录保留原始报告。先在项目根目录执行 PowerShell 命令。需要现有 QA 环境、两份已整理的 Blender 工程和离线 LPIPS 权重。

```powershell
$dest = "outputs/extreme-review"
$qa = ".tools/qa/Scripts/python.exe"
& $qa quality/extreme_report.py $dest before sheep 2d91fc510b514d579f6e6d80b164d9e4
& $qa quality/extreme_report.py $dest before villa f821a5d8463f4cb6a3710d5d05ff5875
& $qa quality/extreme_report.py $dest after sheep 6cf6a3103f1a4118abc89be624dcd895
& $qa quality/extreme_report.py $dest after villa e3da3e656e194d4e8f82c2ce242919ce
wsl.exe -d ubuntu22 --exec bash -c 'source inference/env.sh && python quality/perceptual.py outputs/extreme-review'
& $qa quality/extreme_summary.py $dest
```

首轮极致质量记录为三羊 `fc51142265cd43dab30a1ec427addca3` 与别墅 `b0e9d605b61749d3949bb44f00a57e33`。本报告为上述两项固定基准的专项复盘。未实测其他物体类别，未以这两个样本推断平均性能。
