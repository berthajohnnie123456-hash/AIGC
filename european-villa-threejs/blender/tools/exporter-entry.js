// GLB 导出入口：在无头浏览器中重建 Three.js 场景，裁掉水景/粒子/灯光/相机，
// 烘焙实例化网格，然后分别导出「完整可编辑」与「按材质合并轻量」两套 GLB。
// 本文件由 tools/build-exporter.cmd 打包成 exporter.bundle.js；运行时不需要 Node。

import * as THREE from 'three';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries, mergeVertices } from 'three/addons/utils/BufferGeometryUtils.js';

import { createTextures } from '../../src/textures.js';
import { createMaterials } from '../../src/materials.js';
import { createWindowFactory } from '../../src/windows.js';
import { buildVilla } from '../../src/architecture.js';
import { buildGarden } from '../../src/garden.js';
import { mergeStaticByMaterial } from '../../src/optimize.js';
import { VIEWS } from '../../src/config.js';

const STATE = {
  ready: false,
  status: 'idle',
  error: null,
  logs: [],
  results: {},
};

function log(msg) {
  STATE.logs.push(String(msg));
  console.log('[export]', msg);
}

/* ------------------------------------------------------------------ */
/* 场景重建与清理                                                      */
/* ------------------------------------------------------------------ */

function pruneEmptyGroups(node) {
  for (const child of [...node.children]) {
    pruneEmptyGroups(child);
    if (child.isGroup && child.children.length === 0 && !child.isMesh) {
      node.remove(child);
    }
  }
}

/** 去掉灯光、相机、点云，以及喷泉的水面/水线网格；保留石质喷泉本体 */
function stripForExport(scene, mats) {
  const kill = [];
  scene.traverse((o) => {
    if (o.isLight || o.isCamera || o.isPoints || o.isLine || o.isSprite) {
      kill.push(o);
      return;
    }
    if (o.isMesh && !o.isInstancedMesh) {
      const m = o.material;
      if (m === mats.water || m === mats.waterJet || m === mats.droplet) kill.push(o);
    }
  });
  for (const o of kill) {
    if (o.parent) o.parent.remove(o);
  }
  pruneEmptyGroups(scene);
  return kill.length;
}

/**
 * 把 InstancedMesh（齿饰、花丛）烘焙成普通静态网格：
 * Blender 的 glTF 导入器不依赖任何实例化扩展也能完整显示。
 * 花丛在 Blender 导出件中改用低面数八面体（8 个三角形）近似，避免上百万三角形把文件撑大。
 */
function bakeInstancedMeshes(scene) {
  scene.updateMatrixWorld(true);
  const instanced = [];
  scene.traverse((o) => {
    if (o.isInstancedMesh) instanced.push(o);
  });
  const matrix = new THREE.Matrix4();
  const world = new THREE.Matrix4();
  const report = [];

  for (const inst of instanced) {
    const material = inst.material;
    const label = (material && material.userData && material.userData.label) || (material && material.name) || 'instances';
    const isFlower = label === 'flowers-white' || label === 'flowers-blush';
    const baseGeo = isFlower ? new THREE.OctahedronGeometry(0.105, 0) : inst.geometry;
    const geos = [];

    for (let i = 0; i < inst.count; i++) {
      inst.getMatrixAt(i, matrix);
      world.multiplyMatrices(inst.matrixWorld, matrix);
      let g = baseGeo.index ? baseGeo.toNonIndexed() : baseGeo.clone();
      for (const name of Object.keys(g.attributes)) {
        if (name !== 'position' && name !== 'normal' && name !== 'uv') g.deleteAttribute(name);
      }
      if (!g.getAttribute('normal')) g.computeVertexNormals();
      if (!g.getAttribute('uv')) {
        const n = g.getAttribute('position').count;
        g.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(n * 2), 2));
      }
      g.morphAttributes = {};
      g.applyMatrix4(world);
      g.normalizeNormals();
      geos.push(g);
    }
    if (isFlower) baseGeo.dispose();

    let merged = null;
    try {
      merged = geos.length === 1 ? geos[0] : mergeGeometries(geos, false);
    } catch (err) {
      merged = null;
    }
    if (!merged) {
      geos.forEach((g) => g.dispose());
      throw new Error(`无法烘焙实例化网格：${label}`);
    }
    if (geos.length > 1) geos.forEach((g) => g.dispose());
    merged.computeBoundingBox();
    merged.computeBoundingSphere();

    const mesh = new THREE.Mesh(merged, material);
    mesh.name = `baked-${label}`;
    mesh.castShadow = inst.castShadow;
    mesh.receiveShadow = inst.receiveShadow;
    scene.add(mesh);
    if (inst.parent) inst.parent.remove(inst);
    inst.geometry?.dispose?.();
    report.push({ label, instances: inst.count, simplified: isFlower, triangles: (merged.index ? merged.index.count : merged.getAttribute('position').count) / 3 });
  }
  pruneEmptyGroups(scene);
  return report;
}

/** 给层级与网格起可读、唯一的名字，方便在 Blender 大纲视图里定位 */
function labelNames(scene) {
  const used = new Set();
  const unique = (base) => {
    let name = base;
    let i = 1;
    while (used.has(name)) {
      name = `${base}-${String(i).padStart(2, '0')}`;
      i += 1;
    }
    used.add(name);
    return name;
  };

  // 先给分组 / 空节点起唯一名
  scene.traverse((o) => {
    if (o === scene) return;
    if (!o.isMesh && o.name) o.name = unique(o.name);
  });
  // 再给网格命名：分组名-原网格名；原始未命名的用 分组名-mesh
  scene.traverse((o) => {
    if (!o.isMesh) return;
    if (o.name.startsWith('baked-') || o.name.startsWith('merged-')) {
      o.name = unique(o.name);
      return;
    }
    const base = o.name || 'mesh';
    let anc = o.parent;
    let group = 'maison-lumiere';
    while (anc && anc !== scene) {
      if (anc.name) {
        group = anc.name;
        break;
      }
      anc = anc.parent;
    }
    o.name = unique(`${group}-${base}`);
  });
}

function prepareSharedMaterials(mats, textures) {
  for (const m of mats.all) {
    if (m && m.isMaterial) {
      if (m.userData && m.userData.label) m.name = m.userData.label;
      else if (!m.name) m.name = 'material';
      // glTF 核心规范没有 bumpMap；Three 会额外写出 EXT_materials_bump。
      // 为最大程度兼容 Blender，这里移除凹凸贴图（颜色贴图、法线贴图与自发光都不受影响）。
      if (m.bumpMap) {
        m.bumpMap = null;
        m.needsUpdate = true;
      }
      // GLTFExporter 只在 bumpScale === 1 且没有 bumpMap 时跳过 EXT_materials_bump
      if ('bumpScale' in m) m.bumpScale = 1;
    }
  }
  for (const [k, v] of Object.entries(textures)) {
    if (v && v.isTexture) v.name = k;
    else if (Array.isArray(v)) {
      v.forEach((t, i) => {
        if (t && t.isTexture) t.name = `${k}-${i}`;
      });
    }
  }
}

function buildExportScene({ mats, textures }, compact) {
  const scene = new THREE.Scene();
  scene.name = compact ? 'MaisonLumiere-Lightweight' : 'MaisonLumiere-Full';
  const ctx = {
    scene,
    mats,
    textures,
    windowFactory: null,
    lampLights: [],
    lampGlowAnchors: [],
    extraLights: [],
  };
  ctx.windowFactory = createWindowFactory(ctx);

  buildVilla(scene, ctx);
  buildGarden(scene, ctx);

  const removed = stripForExport(scene, mats);
  if (compact) {
    // 轻量版：直接按材质把不透明静态网格合并（分组基本清空，对象数约 100）
    const instReport = bakeInstancedMeshes(scene);
    const merge = mergeStaticByMaterial(scene);
    // 合批时几何被展开了索引；这里重新焊接重复顶点并建立索引，避免轻量版反而比完整版更大
    let welded = 0;
    scene.traverse((o) => {
      if (o.isMesh && o.name.startsWith('merged-')) {
        try {
          const idx = mergeVertices(o.geometry, 1e-4);
          if (idx && idx.getAttribute('position')) {
            o.geometry.dispose();
            o.geometry = idx;
            welded += 1;
          }
        } catch (err) {
          log(`焊接顶点跳过 ${o.name}: ${err.message}`);
        }
      }
    });
    merge.weldedMeshes = welded;
    pruneEmptyGroups(scene);
    labelNames(scene);
    return { scene, instReport, merge, removed };
  }
  // 完整版：保留分组与每个构件对象
  const instReport = bakeInstancedMeshes(scene);
  labelNames(scene);
  return { scene, instReport, merge: null, removed };
}

/* ------------------------------------------------------------------ */
/* 导出与回读校验                                                      */
/* ------------------------------------------------------------------ */

async function exportGlb(scene) {
  const exporter = new GLTFExporter();
  const options = {
    binary: true,
    trs: true,
    onlyVisible: true,
    embedImages: true,
    animations: [],
  };
  const out = await exporter.parseAsync(scene, options);
  if (!(out instanceof ArrayBuffer)) throw new Error('GLTFExporter 未返回二进制 ArrayBuffer');
  return out;
}

function arrayBufferToBase64(buffer) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result).split(',')[1]);
    fr.onerror = () => reject(fr.error || new Error('FileReader 失败'));
    fr.readAsDataURL(new Blob([buffer], { type: 'model/gltf-binary' }));
  });
}

let previewRenderer = null;

async function roundTripAndPreview(buffer, label) {
  const loader = new GLTFLoader();
  const gltf = await loader.parseAsync(buffer, '');
  const root = gltf.scene;

  let meshes = 0;
  let triangles = 0;
  let emptyMeshes = 0;
  const materialSet = new Set();
  const meshNames = [];
  root.updateMatrixWorld(true);
  root.traverse((o) => {
    if (!o.isMesh) return;
    meshes += 1;
    const pos = o.geometry && o.geometry.getAttribute && o.geometry.getAttribute('position');
    if (!pos || pos.count === 0) {
      emptyMeshes += 1;
      return;
    }
    const idx = o.geometry.index;
    triangles += (idx ? idx.count : pos.count) / 3;
    if (o.material) materialSet.add(o.material.uuid);
    if (meshNames.length < 12) meshNames.push(o.name);
  });

  const json = gltf.parser.json;
  const stats = {
    bytes: buffer.byteLength,
    nodes: (json.nodes || []).length,
    meshes,
    meshDefinitions: (json.meshes || []).length,
    materialsUsed: materialSet.size,
    materialDefinitions: (json.materials || []).length,
    textures: (json.textures || []).length,
    images: (json.images || []).length,
    triangles: Math.round(triangles),
    emptyMeshes,
    sampleMeshNames: meshNames,
  };

  // 临时预览场景（灯光与背景不写回 GLB，仅用于回读渲染验证）
  const preview = new THREE.Scene();
  preview.background = new THREE.Color('#0d1420');
  preview.add(root);
  preview.add(new THREE.HemisphereLight(0x8f9fd6, 0x3a2f2b, 0.9));
  const sun = new THREE.DirectionalLight(0xffc79c, 2.1);
  sun.position.set(-27, 17, 30);
  preview.add(sun);
  const fill = new THREE.DirectionalLight(0x6f88d9, 0.45);
  fill.position.set(24, 16, -22);
  preview.add(fill);

  if (!previewRenderer) {
    previewRenderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
    previewRenderer.setPixelRatio(1);
    previewRenderer.setSize(1600, 1000, false);
    previewRenderer.outputColorSpace = THREE.SRGBColorSpace;
    previewRenderer.toneMapping = THREE.ACESFilmicToneMapping;
    previewRenderer.toneMappingExposure = 0.96;
  }
  const camera = new THREE.PerspectiveCamera(40, 1600 / 1000, 0.1, 420);
  camera.position.set(...VIEWS.threeQuarter.pos);
  camera.lookAt(...VIEWS.threeQuarter.target);

  previewRenderer.render(preview, camera);
  const dataUrl = previewRenderer.domElement.toDataURL('image/png');
  const pngB64 = dataUrl.split(',')[1];
  // 释放回读场景的几何与材质（共享的贴图由 GLTFLoader 自己管理）
  root.traverse((o) => {
    if (o.isMesh) {
      o.geometry?.dispose?.();
    }
  });

  log(`round-trip ${label}: ${meshes} meshes, ${stats.triangles} triangles, ${stats.materialsUsed} materials, ${stats.images} images, empty=${emptyMeshes}`);
  return { stats, pngB64 };
}

async function runVariant(key, shared, compact) {
  STATE.status = `building-${key}`;
  log(`开始构建 ${key}${compact ? '（按材质合并轻量版）' : '（完整可编辑版）'}`);
  const { scene, instReport, merge, removed } = buildExportScene(shared, compact);
  const instTriangles = instReport.reduce((a, b) => a + b.triangles, 0);
  log(`${key}: 移除灯光/相机/点云/水景对象 ${removed} 个；烘焙实例组 ${instReport.length} 个（${instReport.reduce((a, b) => a + b.instances, 0)} 个实例）`);
  if (merge) log(`${key}: 静态合批 ${merge.before} → ${merge.after} 个网格，${merge.mergedBuckets} 个材质桶，失败 ${merge.failedBuckets}，索引焊接 ${merge.weldedMeshes} 个`);

  STATE.status = `exporting-${key}`;
  const buffer = await exportGlb(scene);
  log(`${key}: GLB 生成 ${(buffer.byteLength / 1024 / 1024).toFixed(2)} MB`);
  const b64 = await arrayBufferToBase64(buffer);

  STATE.status = `validating-${key}`;
  const round = await roundTripAndPreview(buffer, key);

  STATE.results[key] = {
    b64,
    pngB64: round.pngB64,
    meta: {
      key,
      variant: compact ? '按材质合并轻量版' : '完整可编辑版',
      compact,
      bytes: buffer.byteLength,
      stats: round.stats,
      instancedBaked: instReport.map(({ label, instances, simplified, triangles }) => ({ label, instances, simplified, triangles })),
      instancedTriangles: instTriangles,
      merge,
      removedObjects: removed,
    },
  };
  log(`${key}: 完成`);
}

async function buildAll() {
  STATE.error = null;
  STATE.results = {};
  STATE.logs = [];
  try {
    const textures = createTextures();
    const mats = createMaterials(textures);
    prepareSharedMaterials(mats, textures);
    const shared = { mats, textures };

    await runVariant('full', shared, false);
    await runVariant('compact', shared, true);
    STATE.status = 'done';
    return summary();
  } catch (err) {
    STATE.status = 'error';
    STATE.error = err && err.stack ? err.stack : String(err);
    console.error(err);
    throw err;
  }
}

function summary() {
  const out = { status: STATE.status, error: STATE.error, logs: STATE.logs.slice(), results: {} };
  for (const [k, v] of Object.entries(STATE.results)) {
    out.results[k] = {
      meta: v.meta,
      b64Length: v.b64.length,
      pngB64Length: v.pngB64.length,
    };
  }
  return out;
}

function getChunk(key, field, start, len) {
  const item = STATE.results[key];
  if (!item) throw new Error(`没有导出结果：${key}`);
  const src = field === 'png' ? item.pngB64 : item.b64;
  return src.slice(start, start + len);
}

window.__EXPORT__ = {
  ready: true,
  buildAll,
  summary,
  getChunk,
  getStatus: () => ({ status: STATE.status, error: STATE.error, logs: STATE.logs.slice() }),
};
STATE.ready = true;
