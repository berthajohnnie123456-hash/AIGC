import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

/* ------------------------------------------------------------------ */
/* 随机数（固定种子，保证每次打开画面一致）                              */
/* ------------------------------------------------------------------ */
export function seededRandom(seed = 1) {
  let t = seed >>> 0;
  return () => {
    t += 0x6d2b79f5;
    let r = Math.imul(t ^ (t >>> 15), 1 | t);
    r ^= r + Math.imul(r ^ (r >>> 7), 61 | r);
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
  };
}

export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export const smoothstep = (t) => {
  const x = clamp(t, 0, 1);
  return x * x * (3 - 2 * x);
};
export const easeInOut = (t) => {
  const x = clamp(t, 0, 1);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
};

/* ------------------------------------------------------------------ */
/* 画布贴图                                                             */
/* ------------------------------------------------------------------ */
export function canvasTexture(width, height, draw, opts = {}) {
  const { srgb = true, repeat = [1, 1], anisotropy = 8, wrap = true } = opts;
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  draw(ctx, width, height);
  const tex = new THREE.CanvasTexture(canvas);
  if (wrap) {
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
  }
  tex.repeat.set(repeat[0], repeat[1]);
  tex.anisotropy = anisotropy;
  if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

export function pixelNoise(ctx, width, height, amount, rng, mono = true) {
  const img = ctx.getImageData(0, 0, width, height);
  const d = img.data;
  for (let i = 0; i < d.length; i += 4) {
    if (mono) {
      const n = (rng() - 0.5) * amount;
      d[i] = clamp(d[i] + n, 0, 255);
      d[i + 1] = clamp(d[i + 1] + n, 0, 255);
      d[i + 2] = clamp(d[i + 2] + n, 0, 255);
    } else {
      d[i] = clamp(d[i] + (rng() - 0.5) * amount, 0, 255);
      d[i + 1] = clamp(d[i + 1] + (rng() - 0.5) * amount, 0, 255);
      d[i + 2] = clamp(d[i + 2] + (rng() - 0.5) * amount, 0, 255);
    }
  }
  ctx.putImageData(img, 0, 0);
}

/* ------------------------------------------------------------------ */
/* 基础网格                                                             */
/* ------------------------------------------------------------------ */
export function addBox(parent, mat, w, h, d, x, y, z, opts = {}) {
  const geo = new THREE.BoxGeometry(w, h, d);
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.set(x, y, z);
  if (opts.rx) mesh.rotation.x = opts.rx;
  if (opts.ry) mesh.rotation.y = opts.ry;
  if (opts.rz) mesh.rotation.z = opts.rz;
  if (opts.name) mesh.name = opts.name;
  mesh.castShadow = opts.cast !== false;
  mesh.receiveShadow = opts.receive !== false;
  parent.add(mesh);
  return mesh;
}

export function addCylinder(parent, mat, rTop, rBottom, height, x, y, z, opts = {}) {
  const geo = new THREE.CylinderGeometry(rTop, rBottom, height, opts.segments || 20, 1, false);
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.set(x, y, z);
  if (opts.rx) mesh.rotation.x = opts.rx;
  if (opts.ry) mesh.rotation.y = opts.ry;
  if (opts.rz) mesh.rotation.z = opts.rz;
  mesh.castShadow = opts.cast !== false;
  mesh.receiveShadow = opts.receive !== false;
  parent.add(mesh);
  return mesh;
}

export function addSphere(parent, mat, radius, x, y, z, opts = {}) {
  const geo = new THREE.SphereGeometry(radius, opts.segments || 20, opts.rings || 14);
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.set(x, y, z);
  if (opts.sx !== undefined) mesh.scale.set(opts.sx, opts.sy ?? opts.sx, opts.sz ?? opts.sx);
  mesh.castShadow = opts.cast !== false;
  mesh.receiveShadow = opts.receive !== false;
  parent.add(mesh);
  return mesh;
}

/**
 * 把 BoxGeometry 的 UV 重映射为世界尺度：tileW × tileH 米对应一张贴图。
 * 这样同一套石灰岩贴图用在不同尺寸的墙体上时，砌块大小保持一致。
 */
export function remapBoxUV(geo, w, h, d, tileW = 3.0, tileH = 3.36) {
  const pos = geo.attributes.position;
  const nor = geo.attributes.normal;
  const uv = geo.attributes.uv;
  for (let i = 0; i < pos.count; i++) {
    const nx = Math.abs(nor.getX(i));
    const ny = Math.abs(nor.getY(i));
    if (ny > 0.5) {
      uv.setXY(i, pos.getX(i) / tileW, pos.getZ(i) / tileW);
    } else if (nx > 0.5) {
      uv.setXY(i, pos.getZ(i) / tileW, pos.getY(i) / tileH);
    } else {
      uv.setXY(i, pos.getX(i) / tileW, pos.getY(i) / tileH);
    }
  }
  uv.needsUpdate = true;
  return geo;
}

/** 带世界尺度 UV 的砌块墙体盒子 */
export function addStoneBox(parent, mat, w, h, d, x, y, z, opts = {}) {
  const geo = new THREE.BoxGeometry(w, h, d);
  remapBoxUV(geo, w, h, d, opts.tileW ?? 3.0, opts.tileH ?? 3.36);
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.set(x, y, z);
  if (opts.rx) mesh.rotation.x = opts.rx;
  if (opts.ry) mesh.rotation.y = opts.ry;
  if (opts.rz) mesh.rotation.z = opts.rz;
  mesh.castShadow = opts.cast !== false;
  mesh.receiveShadow = opts.receive !== false;
  parent.add(mesh);
  return mesh;
}

/** 世界单位 UV 的水平地面（旋转后铺在 XZ 平面） */
export function groundPlane(parent, mat, w, d, x, y, z, uvSize = 2.5) {
  const geo = new THREE.PlaneGeometry(w, d, 1, 1);
  const pos = geo.attributes.position;
  const uv = geo.attributes.uv;
  for (let i = 0; i < pos.count; i++) {
    uv.setXY(i, (pos.getX(i) + w / 2) / uvSize, (pos.getY(i) + d / 2) / uvSize);
  }
  const mesh = new THREE.Mesh(geo, mat);
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.set(x, y, z);
  mesh.receiveShadow = true;
  parent.add(mesh);
  return mesh;
}

/* ------------------------------------------------------------------ */
/* 合并小几何体（栏杆、窗棂、屋面肋条）                                   */
/* ------------------------------------------------------------------ */
export function mergeAll(geos) {
  if (!geos.length) return null;
  const merged = mergeGeometries(geos, false);
  geos.forEach((g) => g.dispose());
  return merged;
}

export function boxGeometry(w, h, d, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) {
  const g = new THREE.BoxGeometry(w, h, d);
  const m = new THREE.Matrix4().compose(
    new THREE.Vector3(x, y, z),
    new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)),
    new THREE.Vector3(1, 1, 1),
  );
  g.applyMatrix4(m);
  return g;
}

export function cylinderGeometry(rt, rb, h, seg, x, y, z, rx = 0, ry = 0, rz = 0) {
  const g = new THREE.CylinderGeometry(rt, rb, h, seg);
  const m = new THREE.Matrix4().compose(
    new THREE.Vector3(x, y, z),
    new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)),
    new THREE.Vector3(1, 1, 1),
  );
  g.applyMatrix4(m);
  return g;
}

export function torusGeometry(r, tube, radialSeg, tubularSeg, arc, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) {
  const g = new THREE.TorusGeometry(r, tube, radialSeg, tubularSeg, arc);
  const m = new THREE.Matrix4().compose(
    new THREE.Vector3(x, y, z),
    new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)),
    new THREE.Vector3(1, 1, 1),
  );
  g.applyMatrix4(m);
  return g;
}

export function coneGeometry(r, h, seg, x, y, z, ry = 0) {
  const g = new THREE.ConeGeometry(r, h, seg);
  const m = new THREE.Matrix4().compose(
    new THREE.Vector3(x, y, z),
    new THREE.Quaternion().setFromEuler(new THREE.Euler(0, ry, 0)),
    new THREE.Vector3(1, 1, 1),
  );
  g.applyMatrix4(m);
  return g;
}

/** 连接两点的方梁几何体（用于斜向装饰线 / 屋面接缝） */
export function beamGeometry(p0, p1, thickness = 0.05, depth = thickness, uvSize = null) {
  const a = p0.isVector3 ? p0 : new THREE.Vector3(...p0);
  const b = p1.isVector3 ? p1 : new THREE.Vector3(...p1);
  const dir = new THREE.Vector3().subVectors(b, a);
  const len = dir.length();
  const geo = new THREE.BoxGeometry(thickness, len, depth);
  if (uvSize) {
    const uv = geo.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * thickness / uvSize, uv.getY(i) * len / uvSize);
  }
  const mid = new THREE.Vector3().addVectors(a, b).multiplyScalar(0.5);
  const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
  geo.applyMatrix4(new THREE.Matrix4().compose(mid, q, new THREE.Vector3(1, 1, 1)));
  return geo;
}

export function meshFromGeometry(parent, geo, mat, opts = {}) {
  const mesh = new THREE.Mesh(geo, mat);
  if (opts.name) mesh.name = opts.name;
  mesh.castShadow = opts.cast !== false;
  mesh.receiveShadow = opts.receive !== false;
  parent.add(mesh);
  return mesh;
}

/* ------------------------------------------------------------------ */
/* 拱形                                                               */
/* ------------------------------------------------------------------ */
export function archMetrics(width, height, type = 'round') {
  if (type === 'round') {
    const r = width / 2;
    return { r, spring: height - r, rise: r };
  }
  if (type === 'segmental') {
    const rise = Math.max(0.12, Math.min(height * 0.24, width * 0.2));
    return { r: width / 2, spring: height - rise, rise };
  }
  return { r: 0, spring: height, rise: 0 };
}

/** 从右下（startY）沿右边上行，过拱顶，再沿左边下行；逆时针方向 */
function traceArchFromRight(shape, width, height, type, startY = 0) {
  const hw = width / 2;
  const m = archMetrics(width, height, type);
  if (type === 'round') {
    shape.lineTo(hw, m.spring);
    shape.absarc(0, m.spring, m.r, 0, Math.PI, false);
    shape.lineTo(-hw, startY);
  } else if (type === 'segmental') {
    shape.lineTo(hw, m.spring);
    shape.absellipse(0, m.spring, m.r, m.rise, 0, Math.PI, false);
    shape.lineTo(-hw, startY);
  } else {
    shape.lineTo(hw, height);
    shape.lineTo(-hw, height);
    shape.lineTo(-hw, startY);
  }
}

/** 窗玻璃形状：底边贴着 y=0，UV 归一化到 [0,1] × [0,1] */
export function windowGlassGeometry(width, height, type = 'round') {
  const hw = width / 2;
  const shape = new THREE.Shape();
  shape.moveTo(-hw, 0);
  shape.lineTo(hw, 0);
  traceArchFromRight(shape, width, height, type, 0);
  shape.closePath();
  const geo = new THREE.ShapeGeometry(shape, 28);
  const pos = geo.attributes.position;
  const uv = geo.attributes.uv;
  for (let i = 0; i < pos.count; i++) {
    uv.setXY(i, (pos.getX(i) + hw) / width, pos.getY(i) / height);
  }
  return geo;
}

/** 石质窗套：内孔宽 innerW 高 innerH，四周留 border，厚度 depth */
export function archRingGeometry(innerW, innerH, border, depth, type = 'round') {
  const outerW = innerW + border * 2;
  const outerH = innerH + border;
  const outer = new THREE.Shape();
  outer.moveTo(-outerW / 2, 0);
  outer.lineTo(outerW / 2, 0);
  traceArchFromRight(outer, outerW, outerH, type, 0);
  outer.closePath();

  const pad = 0.012;
  const inner = new THREE.Path();
  inner.moveTo(-innerW / 2, pad);
  inner.lineTo(innerW / 2, pad);
  traceArchFromRight(inner, innerW, innerH, type, pad);
  inner.closePath();
  outer.holes.push(inner);

  return new THREE.ExtrudeGeometry(outer, {
    depth,
    bevelEnabled: false,
    curveSegments: 28,
  });
}

/** 底部开圆拱门的墙体（单轮廓，不是孔洞），UV 归一化 */
export function gateWallGeometry(width, height, openingW, openingH, depth) {
  const hw = width / 2;
  const r = openingW / 2;
  const spring = openingH - r;
  const s = new THREE.Shape();
  s.moveTo(-hw, 0);
  s.lineTo(-r, 0);
  s.lineTo(-r, spring);
  s.absarc(0, spring, r, Math.PI, 0, true);
  s.lineTo(r, 0);
  s.lineTo(hw, 0);
  s.lineTo(hw, height);
  s.lineTo(-hw, height);
  s.closePath();
  const geo = new THREE.ExtrudeGeometry(s, {
    depth,
    bevelEnabled: false,
    curveSegments: 32,
  });
  const pos = geo.attributes.position;
  const uv = geo.attributes.uv;
  for (let i = 0; i < pos.count; i++) {
    uv.setXY(i, (pos.getX(i) + hw) / 3.0, pos.getY(i) / 3.36);
  }
  return geo;
}

/** 三角形山花：底边在中线，尖朝上；厚度沿 Z */
export function trianglePedimentGeometry(baseW, height, depth) {
  const hw = baseW / 2;
  const s = new THREE.Shape();
  s.moveTo(-hw, 0);
  s.lineTo(hw, 0);
  s.lineTo(0, height);
  s.closePath();
  return new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: false });
}

/** 弧形板（阳台板、檐口环、敞廊楼板）：局部圆心在原点、正方向朝 +Z，顶面在 y=0，向下厚 thickness */
export function arcSlabGeometry(rIn, rOut, halfAngle, thickness, segments = 36) {
  const a0 = Math.PI / 2 - halfAngle;
  const a1 = Math.PI / 2 + halfAngle;
  const s = new THREE.Shape();
  s.absarc(0, 0, rOut, a0, a1, false);
  s.absarc(0, 0, rIn, a1, a0, true);
  s.closePath();
  return new THREE.ExtrudeGeometry(s, {
    depth: thickness,
    bevelEnabled: false,
    curveSegments: segments,
  });
}

/** 放置一块弧形板。rotY=0 时弧朝 +Z；rotY=Math.PI/2 时弧朝 +X */
export function addArcSlab(parent, mat, { cx, cz, rIn, rOut, halfAngle, yTop, thickness, rotY = 0, segments = 36, name }) {
  const holder = new THREE.Group();
  holder.position.set(cx, yTop, cz);
  holder.rotation.y = rotY;
  const mesh = new THREE.Mesh(arcSlabGeometry(rIn, rOut, halfAngle, thickness, segments), mat);
  mesh.rotation.x = Math.PI / 2;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  if (name) mesh.name = name;
  holder.add(mesh);
  parent.add(holder);
  return holder;
}

/* ------------------------------------------------------------------ */
/* 立面通用装饰                                                         */
/* ------------------------------------------------------------------ */
/** 沿圆弧均匀取点：角度 a 从 -halfAngle 到 +halfAngle，正方向 +Z */
export function bowPoint(cx, zc, radius, a) {
  return [cx + radius * Math.sin(a), zc + radius * Math.cos(a)];
}

/** 在朝向 +Z 的局部坐标系里建窗（见 windows.js）；这里只提供角度转世界坐标的辅助 */
export function setShadowRecursive(root, cast = true, receive = true) {
  root.traverse((o) => {
    if (o.isMesh) {
      o.castShadow = cast;
      o.receiveShadow = receive;
    }
  });
  return root;
}

/** 释放整棵子树的几何体（仅用于需要重建时；本应用不重建） */
export function disposeTree(root) {
  root.traverse((o) => {
    if (o.isMesh) {
      o.geometry?.dispose?.();
    }
  });
}
