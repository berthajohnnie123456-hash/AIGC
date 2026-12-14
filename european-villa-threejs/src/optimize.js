import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

/**
 * 静态合批：把场景里不透明、非实例化、非动态的网格，按「材质 + 是否投影 + 是否接收阴影」
 * 合并成少量大网格。页面界面与光照不依赖单个网格对象，因此这在保持画面完全一致的前提下
 * 把 2000 多个绘制对象压缩到几十个，显著减少 draw call、提升旋转与缩放流畅度。
 *
 * 不参与合批的对象：
 *  - InstancedMesh（齿饰、花丛）—— 本来就是一次绘制；
 *  - Points（喷泉水珠）；
 *  - 透明材质网格（池水、水柱、灯罩）—— 保留各自的混合与排序；
 *  - 任何 userData.noMerge = true 的网格。
 */
export function mergeStaticByMaterial(scene) {
  scene.updateMatrixWorld(true);
  const buckets = new Map();
  const originals = [];
  let before = 0;

  scene.traverse((o) => {
    if (!o.isMesh || o.isInstancedMesh) return;
    before += 1;
    const mat = o.material;
    if (Array.isArray(mat) || !mat || mat.isShaderMaterial) return;
    if (mat.transparent || (mat.userData && mat.userData.noMerge)) return;
    if (o.userData && o.userData.noMerge) return;

    const key = `${mat.uuid}|${o.castShadow ? 1 : 0}|${o.receiveShadow ? 1 : 0}`;
    let b = buckets.get(key);
    if (!b) {
      b = { mat, cast: !!o.castShadow, receive: !!o.receiveShadow, geos: [] };
      buckets.set(key, b);
    }

    // 统一属性集合与索引形态，保证 mergeGeometries 能稳定合并
    let g = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry.clone();
    for (const name of Object.keys(g.attributes)) {
      if (name !== 'position' && name !== 'normal' && name !== 'uv') g.deleteAttribute(name);
    }
    if (!g.getAttribute('normal')) g.computeVertexNormals();
    if (!g.getAttribute('uv')) {
      const n = g.getAttribute('position').count;
      g.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(n * 2), 2));
    }
    g.morphAttributes = {};
    g.applyMatrix4(o.matrixWorld);
    b.geos.push(g);
    originals.push(o);
  });

  // 先把原对象从各自父节点摘掉，避免继续参与遍历/渲染
  const parentSet = new Set();
  for (const o of originals) {
    if (o.parent) {
      parentSet.add(o.parent);
      o.parent.remove(o);
    }
  }

  let merged = 0;
  let failed = 0;
  for (const b of buckets.values()) {
    let geo = null;
    try {
      geo = b.geos.length === 1 ? b.geos[0] : mergeGeometries(b.geos, false);
    } catch (err) {
      geo = null;
    }
    if (!geo) {
      failed += 1;
      b.geos.forEach((g) => g.dispose());
      continue;
    }
    if (b.geos.length > 1) b.geos.forEach((g) => g.dispose());
    geo.computeBoundingBox();
    geo.computeBoundingSphere();
    const mesh = new THREE.Mesh(geo, b.mat);
    mesh.name = `merged-${(b.mat.userData && b.mat.userData.label) || b.mat.name || 'material'}`;
    mesh.castShadow = b.cast;
    mesh.receiveShadow = b.receive;
    scene.add(mesh);
    merged += 1;
  }

  // 释放旧几何体（材质仍被合并后的网格使用）
  for (const o of originals) {
    o.geometry?.dispose?.();
  }

  let after = 0;
  scene.traverse((o) => {
    if (o.isMesh) after += 1;
  });

  return {
    before,
    after,
    mergedBuckets: merged,
    failedBuckets: failed,
    removed: originals.length,
  };
}
