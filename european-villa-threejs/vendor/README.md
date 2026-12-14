# vendor

- `three.module.min.js`：three.js **0.180.0** 的上游 ES Module 构建，来源于工作区 `web/node_modules/three/build/three.module.min.js`。
- `three-LICENSE.txt`：three.js 的 MIT 许可证原文。

运行时实际加载的是已经内联了 three.js 0.180.0、OrbitControls 与后期处理通道的 [`../app.js`](../app.js)（IIFE 经典脚本，方便 `file://` 离线直接打开）。本目录保留上游模块与许可证，用于核对版本、离线重建或在二次开发时作为本地依赖来源。

重新打包时可让 esbuild 从 `web/node_modules/three` 解析（见 `tools/build.ps1`），或把本目录的 `three.module.min.js` 与对应的 `examples/jsm` 文件作为本地模块引用。
