// 零依赖 GLB 结构校验器（针对本项目导出的 glTF 2.0 二进制文件）。
// 用法：
//   node tools/validate-glb.mjs ../villa-full-editable.glb ../villa-lightweight-merged.glb
// 也可在其它脚本中 import { validateGlbBuffer } from './validate-glb.mjs'

import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const MAGIC_GLTF = 0x46546c67; // 'glTF'
const CHUNK_JSON = 0x4e4f534a; // 'JSON'
const CHUNK_BIN = 0x004e4942; // 'BIN\0'

const COMPONENT = {
  5120: { size: 1, name: 'BYTE' },
  5121: { size: 1, name: 'UNSIGNED_BYTE' },
  5122: { size: 2, name: 'SHORT' },
  5123: { size: 2, name: 'UNSIGNED_SHORT' },
  5125: { size: 4, name: 'UNSIGNED_INT' },
  5126: { size: 4, name: 'FLOAT' },
};
const TYPE_COUNT = {
  SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT2: 4, MAT3: 9, MAT4: 16,
};
const KNOWN_EXTENSIONS = new Set([
  'KHR_materials_emissive_strength',
  'KHR_materials_clearcoat',
  'KHR_materials_ior',
  'KHR_materials_specular',
  'KHR_materials_transmission',
  'KHR_materials_volume',
  'KHR_materials_sheen',
  'KHR_materials_unlit',
  'KHR_texture_transform',
  'KHR_mesh_quantization',
  'KHR_texture_basisu',
]);
const DISALLOWED_EXTENSIONS = new Set([
  'KHR_lights_punctual',
  'EXT_mesh_gpu_instancing',
  'KHR_draco_mesh_compression',
]);
const FORBIDDEN_MATERIALS = /fountain-water|water-jet|water-droplets/i;

export function validateGlbBuffer(buffer, label = 'glb') {
  const errors = [];
  const warnings = [];
  const err = (m) => errors.push(m);
  const warn = (m) => warnings.push(m);

  const stats = {
    file: label,
    bytes: buffer.length,
    generator: '',
    gltfVersion: '',
    nodes: 0,
    meshNodes: 0,
    meshes: 0,
    primitives: 0,
    triangles: 0,
    materials: 0,
    materialNames: [],
    textures: 0,
    images: 0,
    imageMimeTypes: [],
    extensionsUsed: [],
    extensionsRequired: [],
    accessors: 0,
    bufferViews: 0,
    animations: 0,
    cameras: 0,
    skins: 0,
    externalUris: 0,
  };

  try {
    if (!buffer || buffer.length < 20) {
      err('文件太短，不足一个最小 GLB');
      return { ok: false, errors, warnings, stats };
    }
    if (buffer.readUInt32LE(0) !== MAGIC_GLTF) err('GLB 魔数不是 glTF（应为 0x46546C67）');
    const version = buffer.readUInt32LE(4);
    if (version !== 2) err(`GLB 容器版本应为 2，实际为 ${version}`);
    const declaredLength = buffer.readUInt32LE(8);
    if (declaredLength !== buffer.length) err(`GLB 头部声明长度 ${declaredLength} 与实际文件大小 ${buffer.length} 不一致`);

    let offset = 12;
    let json = null;
    let bin = null;
    let chunkIndex = 0;
    while (offset + 8 <= buffer.length) {
      const chunkLen = buffer.readUInt32LE(offset);
      const chunkType = buffer.readUInt32LE(offset + 4);
      const start = offset + 8;
      const end = start + chunkLen;
      if (end > buffer.length) {
        err(`分块 ${chunkIndex} 越界（长度 ${chunkLen}，起点 ${start}）`);
        break;
      }
      const data = buffer.subarray(start, end);
      if (chunkType === CHUNK_JSON) {
        if (chunkIndex !== 0) err('JSON 分块必须是第一个分块');
        try {
          json = JSON.parse(data.toString('utf8').replace(/\u0000+$/g, '').trim());
        } catch (e) {
          err(`JSON 分块解析失败：${e.message}`);
        }
      } else if (chunkType === CHUNK_BIN) {
        if (bin !== null) warn('出现多个 BIN 分块，只使用第一个');
        else bin = data;
      } else {
        warn(`未知分块类型 0x${chunkType.toString(16)}，已忽略`);
      }
      offset = end;
      chunkIndex += 1;
    }
    if (offset !== buffer.length) warn(`分块结束后仍有 ${buffer.length - offset} 字节多余数据`);
    if (!json) {
      err('缺少 JSON 分块');
      return { ok: false, errors, warnings, stats };
    }

    stats.generator = json.asset && json.asset.generator ? json.asset.generator : '';
    stats.gltfVersion = json.asset && json.asset.version ? json.asset.version : '';
    if (!json.asset || json.asset.version !== '2.0') err(`asset.version 应为 2.0，实际为 ${JSON.stringify(json.asset && json.asset.version)}`);

    const nodes = Array.isArray(json.nodes) ? json.nodes : [];
    const meshes = Array.isArray(json.meshes) ? json.meshes : [];
    const materials = Array.isArray(json.materials) ? json.materials : [];
    const textures = Array.isArray(json.textures) ? json.textures : [];
    const images = Array.isArray(json.images) ? json.images : [];
    const accessors = Array.isArray(json.accessors) ? json.accessors : [];
    const bufferViews = Array.isArray(json.bufferViews) ? json.bufferViews : [];
    const buffers = Array.isArray(json.buffers) ? json.buffers : [];
    const scenes = Array.isArray(json.scenes) ? json.scenes : [];
    stats.nodes = nodes.length;
    stats.meshes = meshes.length;
    stats.materials = materials.length;
    stats.materialNames = materials.map((m) => m.name || '(unnamed)');
    stats.textures = textures.length;
    stats.images = images.length;
    stats.imageMimeTypes = images.map((im) => im.mimeType || '(none)');
    stats.accessors = accessors.length;
    stats.bufferViews = bufferViews.length;
    stats.extensionsUsed = json.extensionsUsed || [];
    stats.extensionsRequired = json.extensionsRequired || [];
    stats.animations = (json.animations || []).length;
    stats.cameras = (json.cameras || []).length;
    stats.skins = (json.skins || []).length;

    /* ---------- 扩展、相机、灯光、动画 ---------- */
    for (const ext of stats.extensionsUsed) {
      if (DISALLOWED_EXTENSIONS.has(ext)) err(`导出文件不应包含扩展 ${ext}`);
      else if (!KNOWN_EXTENSIONS.has(ext)) warn(`使用了未在白名单内的扩展 ${ext}`);
    }
    for (const ext of stats.extensionsRequired) {
      if (!KNOWN_EXTENSIONS.has(ext)) err(`必需扩展 ${ext} 不在已知可导入列表内`);
    }
    if (stats.cameras > 0 || nodes.some((n) => n.camera !== undefined)) err('文件包含相机（本任务要求只导几何与材质）');
    if (stats.animations > 0) err('文件包含动画（本任务要求静态场景）');
    if (stats.skins > 0) err('文件包含蒙皮');
    if (nodes.some((n) => n.extensions && n.extensions.KHR_lights_punctual !== undefined)) err('节点包含 KHR_lights_punctual 灯光');
    if (json.extensions && json.extensions.KHR_lights_punctual !== undefined) err('根扩展包含 KHR_lights_punctual 灯光');
    if (nodes.some((n) => n.extensions && n.extensions.EXT_mesh_gpu_instancing !== undefined)) err('节点使用了 EXT_mesh_gpu_instancing 实例化扩展');

    /* ---------- 缓冲区与视图 ---------- */
    if (buffers.length !== 1) err(`应只有 1 个内嵌缓冲区，实际 ${buffers.length} 个`);
    let binLen = 0;
    if (buffers.length >= 1) {
      if (buffers[0].uri !== undefined) {
        err('buffer 使用了外部 URI，未内嵌二进制数据');
        stats.externalUris += 1;
      }
      binLen = buffers[0].byteLength;
      if (!bin) err('缺少 BIN 分块');
      else if (bin.length < binLen) err(`BIN 分块实际长度 ${bin.length} 小于 buffer.byteLength ${binLen}`);
    }
    const binBuf = bin || Buffer.alloc(0);
    for (let i = 0; i < bufferViews.length; i++) {
      const bv = bufferViews[i];
      if (bv.buffer !== 0) err(`bufferView[${i}].buffer 应为 0`);
      if (!Number.isInteger(bv.byteOffset || 0) || (bv.byteOffset || 0) < 0) err(`bufferView[${i}].byteOffset 非法`);
      if (!Number.isInteger(bv.byteLength) || bv.byteLength <= 0) err(`bufferView[${i}].byteLength 非法`);
      if ((bv.byteOffset || 0) + bv.byteLength > binLen) err(`bufferView[${i}] 越出 buffer 范围`);
    }

    /* ---------- 访问器 ---------- */
    const accessorInfo = [];
    for (let i = 0; i < accessors.length; i++) {
      const a = accessors[i];
      const comp = COMPONENT[a.componentType];
      const ncomp = TYPE_COUNT[a.type];
      if (!comp) {
        err(`accessor[${i}] 未知 componentType ${a.componentType}`);
        accessorInfo.push(null);
        continue;
      }
      if (!ncomp) {
        err(`accessor[${i}] 未知 type ${a.type}`);
        accessorInfo.push(null);
        continue;
      }
      if (!Number.isInteger(a.count) || a.count <= 0) {
        err(`accessor[${i}].count 非法`);
        accessorInfo.push(null);
        continue;
      }
      const bv = bufferViews[a.bufferView];
      if (!bv) {
        err(`accessor[${i}] 指向不存在的 bufferView ${a.bufferView}`);
        accessorInfo.push(null);
        continue;
      }
      const stride = bv.byteStride || comp.size * ncomp;
      const start = a.byteOffset || 0;
      const need = start + stride * (a.count - 1) + comp.size * ncomp;
      if (need > bv.byteLength) err(`accessor[${i}] 数据越出 bufferView（需要 ${need}，视图长度 ${bv.byteLength}）`);
      if (bv.byteStride !== undefined && bv.byteStride < comp.size * ncomp) err(`bufferView[${a.bufferView}].byteStride 小于元素大小`);
      accessorInfo.push({ comp, ncomp, count: a.count });
    }

    /* ---------- 图片 ---------- */
    for (let i = 0; i < images.length; i++) {
      const im = images[i];
      if (im.uri !== undefined) {
        err(`image[${i}] 使用 URI 而非内嵌数据`);
        stats.externalUris += 1;
        continue;
      }
      if (im.bufferView === undefined) {
        err(`image[${i}] 缺少 bufferView`);
        continue;
      }
      const bv = bufferViews[im.bufferView];
      if (!bv) continue;
      if (!['image/png', 'image/jpeg'].includes(im.mimeType)) {
        warn(`image[${i}] 的 mimeType 为 ${im.mimeType}，仅验证 PNG/JPEG 签名`);
        continue;
      }
      const s = bv.byteOffset || 0;
      const sub = binBuf.subarray(s, s + Math.min(8, bv.byteLength));
      const isPng = sub.length >= 8 && sub[0] === 0x89 && sub[1] === 0x50 && sub[2] === 0x4e && sub[3] === 0x47;
      const isJpeg = sub.length >= 3 && sub[0] === 0xff && sub[1] === 0xd8 && sub[2] === 0xff;
      if (im.mimeType === 'image/png' && !isPng) err(`image[${i}] 声明为 PNG 但文件头不匹配`);
      if (im.mimeType === 'image/jpeg' && !isJpeg) err(`image[${i}] 声明为 JPEG 但文件头不匹配`);
    }

    /* ---------- 纹理与采样器 ---------- */
    for (let i = 0; i < textures.length; i++) {
      const t = textures[i];
      const src = t.source !== undefined ? t.source : t.extensions && t.extensions.EXT_texture_source && t.extensions.EXT_texture_source.source;
      if (src === undefined || !images[src]) err(`texture[${i}] 的 source 无效`);
      if (t.sampler !== undefined && !(Array.isArray(json.samplers) && json.samplers[t.sampler])) err(`texture[${i}] 的 sampler 无效`);
    }

    /* ---------- 材质 ---------- */
    const texRef = (ti, where) => {
      if (ti === undefined) err(`${where} 缺少 texture.index`);
      else if (!textures[ti]) err(`${where} 引用了不存在的 texture ${ti}`);
    };
    for (let i = 0; i < materials.length; i++) {
      const m = materials[i];
      if (FORBIDDEN_MATERIALS.test(m.name || '')) err(`材质 "${m.name}" 属于应排除的喷泉水景`);
      const pbr = m.pbrMetallicRoughness || {};
      if (pbr.baseColorTexture) texRef(pbr.baseColorTexture.index, `materials[${i}].pbrMetallicRoughness.baseColorTexture`);
      if (pbr.metallicRoughnessTexture) texRef(pbr.metallicRoughnessTexture.index, `materials[${i}].pbrMetallicRoughness.metallicRoughnessTexture`);
      if (m.normalTexture) texRef(m.normalTexture.index, `materials[${i}].normalTexture`);
      if (m.occlusionTexture) texRef(m.occlusionTexture.index, `materials[${i}].occlusionTexture`);
      if (m.emissiveTexture) texRef(m.emissiveTexture.index, `materials[${i}].emissiveTexture`);
      if (m.emissiveFactor !== undefined && (!Array.isArray(m.emissiveFactor) || m.emissiveFactor.length !== 3)) err(`materials[${i}].emissiveFactor 非法`);
    }
    if (materials.length === 0) warn('文件未包含任何材质');

    /* ---------- 网格与图元 ---------- */
    // 先按 mesh 定义统计；最终场景三角形数在节点遍历后按「节点引用的 mesh」累加，
    // 这样 GLTFExporter 复用同一 mesh 定义给多个节点时也能与场景实际显示数量一致。
    const meshTriangles = new Array(meshes.length).fill(0);
    for (let i = 0; i < meshes.length; i++) {
      const mesh = meshes[i];
      if (!Array.isArray(mesh.primitives) || mesh.primitives.length === 0) {
        err(`mesh[${i}] 没有 primitives`);
        continue;
      }
      for (let j = 0; j < mesh.primitives.length; j++) {
        const p = mesh.primitives[j];
        stats.primitives += 1;
        if (p.mode !== undefined && p.mode !== 4) err(`mesh[${i}].primitive[${j}] 的 mode=${p.mode}，期望 TRIANGLES(4)`);
        if (!p.attributes || p.attributes.POSITION === undefined) {
          err(`mesh[${i}].primitive[${j}] 缺少 POSITION`);
          continue;
        }
        const posInfo = accessorInfo[p.attributes.POSITION];
        if (!posInfo) {
          err(`mesh[${i}].primitive[${j}] 的 POSITION accessor 无效`);
          continue;
        }
        for (const [sem, ai] of Object.entries(p.attributes)) {
          const info = accessorInfo[ai];
          if (!info) {
            err(`mesh[${i}].primitive[${j}] 属性 ${sem} 指向无效 accessor ${ai}`);
            continue;
          }
          if (sem === 'POSITION' && info.ncomp !== 3) err(`mesh[${i}].primitive[${j}] POSITION 不是 VEC3`);
          if (sem === 'NORMAL' && info.ncomp !== 3) err(`mesh[${i}].primitive[${j}] NORMAL 不是 VEC3`);
          if (sem === 'TEXCOORD_0' && info.ncomp !== 2) err(`mesh[${i}].primitive[${j}] TEXCOORD_0 不是 VEC2`);
        }
        let triCount = 0;
        if (p.indices !== undefined) {
          const ii = accessorInfo[p.indices];
          if (!ii) err(`mesh[${i}].primitive[${j}] 的 indices accessor 无效`);
          else {
            if (ii.ncomp !== 1) err(`mesh[${i}].primitive[${j}] 的 indices 不是 SCALAR`);
            if (![5121, 5123, 5125].includes(accessors[p.indices].componentType)) err(`mesh[${i}].primitive[${j}] 的 indices componentType 非法`);
            if (ii.count % 3 !== 0) err(`mesh[${i}].primitive[${j}] 的 indices 数量 ${ii.count} 不能被 3 整除`);
            triCount = ii.count / 3;
          }
        } else {
          if (posInfo.count % 3 !== 0) err(`mesh[${i}].primitive[${j}] 无 indices 且 POSITION 数量不能被 3 整除`);
          triCount = posInfo.count / 3;
        }
        meshTriangles[i] += triCount;
        if (p.material !== undefined && !materials[p.material]) err(`mesh[${i}].primitive[${j}] 引用了不存在的材质 ${p.material}`);
        const targetExt = p.extensions && (p.extensions.KHR_draco_mesh_compression || p.extensions.EXT_meshopt_compression);
        if (targetExt) err(`mesh[${i}].primitive[${j}] 使用了压缩扩展，未在白名单内`);
      }
    }

    /* ---------- 节点与场景 ---------- */
    const nodeVisits = new Array(nodes.length).fill(0);
    const dfs = (idx, stack) => {
      if (!Number.isInteger(idx) || !nodes[idx]) {
        err(`节点索引无效：${idx}`);
        return;
      }
      if (stack.has(idx)) {
        err(`节点层级出现循环：${idx}`);
        return;
      }
      nodeVisits[idx] += 1;
      if (nodeVisits[idx] > 1) return; // 多父节点只遍历一次
      const n = nodes[idx];
      const next = new Set(stack);
      next.add(idx);
      if (Array.isArray(n.children)) for (const c of n.children) dfs(c, next);
    };
    let rootCount = 0;
    for (let si = 0; si < scenes.length; si++) {
      const sc = scenes[si];
      if (!Array.isArray(sc.nodes)) err(`scene[${si}] 缺少 nodes 数组`);
      for (const r of sc.nodes || []) {
        rootCount += 1;
        dfs(r, new Set());
      }
    }
    if (scenes.length === 0) err('缺少 scenes');
    if (json.scene !== undefined && !scenes[json.scene]) err(`默认 scene 索引 ${json.scene} 无效`);
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i];
      if (nodeVisits[i] === 0) err(`node[${i}]（${n.name || 'unnamed'}）不在任何场景中`);
      if (n.mesh !== undefined) {
        if (!meshes[n.mesh]) err(`node[${i}] 引用了不存在的 mesh ${n.mesh}`);
        else stats.meshNodes += 1;
      }
      if (Array.isArray(n.children)) {
        for (const c of n.children) if (!nodes[c]) err(`node[${i}] 的子节点 ${c} 不存在`);
      }
      if (n.matrix !== undefined && (n.translation || n.rotation || n.scale)) err(`node[${i}] 同时包含 matrix 与 TRS`);
      if (n.matrix !== undefined && (!Array.isArray(n.matrix) || n.matrix.length !== 16)) err(`node[${i}].matrix 长度应为 16`);
      if (n.translation && n.translation.length !== 3) err(`node[${i}].translation 长度应为 3`);
      if (n.rotation && n.rotation.length !== 4) err(`node[${i}].rotation 长度应为 4`);
      if (n.scale && n.scale.length !== 3) err(`node[${i}].scale 长度应为 3`);
    }
    stats.rootNodes = rootCount;
    stats.unvisitedNodes = nodeVisits.filter((v) => v === 0).length;
    // 场景实际三角形数（共享 mesh 定义的多个节点分别计数）
    let sceneTriangles = 0;
    for (const n of nodes) {
      if (n.mesh !== undefined && meshTriangles[n.mesh] !== undefined) sceneTriangles += meshTriangles[n.mesh];
    }
    stats.triangles = Math.round(sceneTriangles);
    stats.uniqueMeshTriangles = Math.round(meshTriangles.reduce((a, b) => a + b, 0));

    // 顶点属性数量一致性（仅提示）
    for (let i = 0; i < meshes.length; i++) {
      for (const p of meshes[i].primitives || []) {
        const posA = accessors[p.attributes.POSITION];
        if (!posA) continue;
        for (const [sem, ai] of Object.entries(p.attributes)) {
          const a = accessors[ai];
          if (a && a.count !== posA.count) warn(`mesh[${i}] 属性 ${sem} 的 count 与 POSITION 不一致`);
        }
      }
    }
  } catch (e) {
    err(`校验过程异常：${e && e.stack ? e.stack : e}`);
  }

  return { ok: errors.length === 0, errors, warnings, stats };
}

/* CLI */
const isMain = process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;
if (isMain) {
  const files = process.argv.slice(2);
  if (files.length === 0) {
    console.error('用法：node tools/validate-glb.mjs <file.glb> [...]');
    process.exit(2);
  }
  let bad = 0;
  for (const f of files) {
    const abs = path.resolve(f);
    let res;
    try {
      res = validateGlbBuffer(fs.readFileSync(abs), path.basename(abs));
    } catch (e) {
      res = { ok: false, errors: [String(e)], warnings: [], stats: { file: path.basename(abs) } };
    }
    console.log(`${res.ok ? 'PASS' : 'FAIL'}  ${path.basename(abs)}  (${res.stats.bytes} bytes, ${res.stats.meshes} mesh defs, ${res.stats.triangles} tris, ${res.stats.materials} materials, ${res.stats.images} images)`);
    if (res.errors.length) for (const e of res.errors) console.log(`  ERROR: ${e}`);
    if (res.warnings.length) for (const w of res.warnings) console.log(`  WARN:  ${w}`);
    if (!res.ok) bad += 1;
    if (process.argv.includes('--json')) console.log(JSON.stringify(res.stats, null, 2));
  }
  process.exit(bad ? 1 : 0);
}
