import * as THREE from 'three';
import { DIM } from './config.js';
import {
  addBox,
  addStoneBox,
  addSphere,
  beamGeometry,
  torusGeometry,
  mergeAll,
} from './utils.js';

const {
  halfD,
  wallTop,
  roofEaveW,
  roofEaveD,
  roofMidW,
  roofMidD,
  roofTopW,
  roofTopD,
  roofMidY,
  roofTopY,
} = DIM;

/* 用两个三角形拼一个四边形屋面，UV 以米为单位（1 张贴图 = uvSize 米） */
function roofQuad(p0, p1, p2, p3, uLen, vLen, uvSize, mat, name) {
  const geo = new THREE.BufferGeometry();
  const positions = new Float32Array([
    ...p0, ...p1, ...p2,
    ...p0, ...p2, ...p3,
  ]);
  const uv = new Float32Array([
    0, 0, uLen, 0, uLen, vLen,
    0, 0, uLen, vLen, 0, vLen,
  ]);
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  geo.computeVertexNormals();
  const mesh = new THREE.Mesh(geo, mat);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  if (name) mesh.name = name;
  return mesh;
}

/** 一层四坡屋面（上下矩形口），返回四条边信息 */
function buildTier(parent, mats, y0, w0, d0, y1, w1, d1, label) {
  const uv = mats.slateUV;
  const dy = y1 - y0;
  const dx = (w0 - w1) / 2;
  const dz = (d0 - d1) / 2;
  const slopeWB = Math.hypot(dy, dz); // 前后坡的坡长
  const slopeSD = Math.hypot(dy, dx); // 左右坡的坡长
  const hw0 = w0 / 2, hd0 = d0 / 2, hw1 = w1 / 2, hd1 = d1 / 2;

  const faces = [
    // 前坡
    [[-hw0, y0, hd0], [hw0, y0, hd0], [hw1, y1, hd1], [-hw1, y1, hd1], w0, slopeWB, 'front'],
    // 后坡
    [[hw0, y0, -hd0], [-hw0, y0, -hd0], [-hw1, y1, -hd1], [hw1, y1, -hd1], w0, slopeWB, 'back'],
    // 右坡
    [[hw0, y0, hd0], [hw0, y0, -hd0], [hw1, y1, -hd1], [hw1, y1, hd1], d0, slopeSD, 'right'],
    // 左坡
    [[-hw0, y0, -hd0], [-hw0, y0, hd0], [-hw1, y1, hd1], [-hw1, y1, -hd1], d0, slopeSD, 'left'],
  ];
  for (const [a, b, c, d, uLen, vLen, key] of faces) {
    parent.add(roofQuad(a, b, c, d, uLen / uv, vLen / uv, uv, mats.roof, `${label}-${key}`));
  }
}

/** 竖向石板接缝肋条 + 斜脊盖条 */
function addRibsAndHips(root, mats, y0, w0, d0, y1, w1, d1, spacing) {
  const ribGeos = [];
  const hipGeos = [];
  const off = 0.03;
  const hw0 = w0 / 2, hd0 = d0 / 2, hw1 = w1 / 2, hd1 = d1 / 2;

  // 前后坡：沿 X 排布
  for (const sz of [-1, 1]) {
    const n = Math.max(3, Math.round((w0 - 0.9) / spacing));
    for (let i = 0; i < n; i++) {
      const s = -(w0 / 2 - 0.45) + (i / (n - 1)) * (w0 - 0.9);
      const sTop = s * (w1 / w0);
      const p0 = new THREE.Vector3(s, y0 + 0.025, sz * (hd0 + off));
      const p1 = new THREE.Vector3(sTop, y1 - 0.025, sz * (hd1 + off));
      ribGeos.push(beamGeometry(p0, p1, 0.046, 0.036));
    }
  }
  // 左右坡：沿 Z 排布
  for (const sx of [-1, 1]) {
    const n = Math.max(3, Math.round((d0 - 0.9) / spacing));
    for (let i = 0; i < n; i++) {
      const s = -(d0 / 2 - 0.45) + (i / (n - 1)) * (d0 - 0.9);
      const sTop = s * (d1 / d0);
      const p0 = new THREE.Vector3(sx * (hw0 + off), y0 + 0.025, s);
      const p1 = new THREE.Vector3(sx * (hw1 + off), y1 - 0.025, sTop);
      ribGeos.push(beamGeometry(p0, p1, 0.046, 0.036));
    }
  }
  // 四条斜脊
  for (const sx of [-1, 1]) {
    for (const sz of [-1, 1]) {
      const p0 = new THREE.Vector3(sx * (hw0 + 0.015), y0 + 0.02, sz * (hd0 + 0.015));
      const p1 = new THREE.Vector3(sx * (hw1 + 0.015), y1 + 0.01, sz * (hd1 + 0.015));
      hipGeos.push(beamGeometry(p0, p1, 0.13, 0.11));
    }
  }

  if (ribGeos.length) {
    const ribs = new THREE.Mesh(mergeAll(ribGeos), mats.roofRib);
    ribs.name = 'slate-standing-seams';
    ribs.castShadow = false;
    ribs.receiveShadow = true;
    root.add(ribs);
  }
  if (hipGeos.length) {
    const hips = new THREE.Mesh(mergeAll(hipGeos), mats.roofEdge);
    hips.name = 'roof-hip-caps';
    hips.castShadow = true;
    hips.receiveShadow = true;
    root.add(hips);
  }
}

/* ------------------------------------------------------------------ */
/* 老虎窗                                                              */
/* ------------------------------------------------------------------ */

function createDormer(ctx, factory, opts = {}) {
  const { mats } = ctx;
  const {
    width = 1.9,
    bodyH = 1.58,
    bodyD = 1.34,
    winW = 1.0,
    winH = 1.24,
    variant = 0,
    pediment = true,
  } = opts;
  const g = new THREE.Group();
  g.name = 'dormer';

  // 石砌窗身（正面在局部 z=0.03）
  addStoneBox(g, mats.wall, width, bodyH, bodyD, 0, bodyH / 2, -bodyD / 2 + 0.03);
  // 正面两侧壁柱饰条 + 底部线脚
  for (const s of [-1, 1]) {
    addBox(g, mats.stoneTrim, 0.15, bodyH - 0.02, 0.12, s * (width / 2 - 0.075), bodyH / 2, 0.055);
    addBox(g, mats.stoneCarved, 0.22, 0.07, 0.16, s * (width / 2 - 0.075), 0.04, 0.055);
  }
  addBox(g, mats.stoneCarved, width + 0.1, 0.12, 0.13, 0, 0.04, 0.06);

  // 拱窗
  const win = factory.createWindow({
    width: winW,
    height: winH,
    type: 'round',
    cols: 1,
    rows: 2,
    variant,
    border: 0.11,
    outerBorder: 0.07,
    hood: 'none',
    guard: false,
  });
  win.position.set(0, 0.14, 0.045);
  g.add(win);

  // 顶檐
  addBox(g, mats.stoneTrim, width + 0.2, 0.075, 0.36, 0, 1.43, 0.07);
  addBox(g, mats.stoneLight, width + 0.38, 0.14, 0.47, 0, 1.525, 0.1);

  // 弧形山花
  if (pediment) {
    const R = winW / 2 + 0.22;
    const arc = 2.08;
    const endY = 1.6;
    const cy = endY - R * Math.cos(arc / 2);
    const ped = new THREE.Mesh(
      torusGeometry(R, 0.095, 8, 32, arc, 0, cy, 0, 0, 0, (Math.PI - arc) / 2),
      mats.stoneLight,
    );
    ped.position.z = 0.12;
    ped.castShadow = true;
    g.add(ped);
    const ex = R * Math.sin(arc / 2);
    for (const s of [-1, 1]) {
      addBox(g, mats.stoneTrim, 0.18, 0.11, 0.32, s * ex, endY, 0.1);
    }
    // 山花内的小饰章
    addSphere(g, mats.stoneCarved, 0.085, 0, endY + 0.14, 0.16).scale.set(1, 1, 0.35);
  }

  // 老虎窗自己的小坡屋面（金属/石板）
  const roofCap = new THREE.Mesh(new THREE.BoxGeometry(width + 0.5, 0.075, 1.42), mats.roof);
  roofCap.rotation.x = -0.24;
  roofCap.position.set(0, 1.46, -0.46);
  roofCap.castShadow = true;
  roofCap.receiveShadow = true;
  g.add(roofCap);
  // 两侧小挡板，遮住屋面与窗身间的接缝
  for (const s of [-1, 1]) {
    addBox(g, mats.roofEdge, 0.1, 0.11, 1.48, s * (width / 2 + 0.17), 1.47, -0.45, { rx: -0.24 });
  }

  return g;
}

function addDormers(root, ctx, factory) {
  const baseY = 11.42;
  const frontZ = 6.67;
  const specs = [
    // 正立面两扇
    { x: -7.1, z: frontZ, rotY: 0, variant: 1, width: 1.95, winW: 1.03, winH: 1.27 },
    { x: 7.1, z: frontZ, rotY: 0, variant: 2, width: 1.95, winW: 1.03, winH: 1.27 },
    // 后立面两扇
    { x: -7.1, z: -frontZ, rotY: Math.PI, variant: 0, width: 1.95, winW: 1.03, winH: 1.27 },
    { x: 7.1, z: -frontZ, rotY: Math.PI, variant: 1, width: 1.95, winW: 1.03, winH: 1.27 },
    // 左右侧面各两扇（小一号）
    { x: 11.06, z: 2.75, rotY: Math.PI / 2, variant: 2, width: 1.6, winW: 0.86, winH: 1.16 },
    { x: 11.06, z: -2.75, rotY: Math.PI / 2, variant: 0, width: 1.6, winW: 0.86, winH: 1.16 },
    { x: -11.06, z: 2.75, rotY: -Math.PI / 2, variant: 1, width: 1.6, winW: 0.86, winH: 1.16 },
    { x: -11.06, z: -2.75, rotY: -Math.PI / 2, variant: 2, width: 1.6, winW: 0.86, winH: 1.16 },
  ];
  const dormers = new THREE.Group();
  dormers.name = 'roof-dormers';
  root.add(dormers);
  for (const sp of specs) {
    const d = createDormer(ctx, factory, sp);
    d.position.set(sp.x, baseY, sp.z);
    d.rotation.y = sp.rotY;
    dormers.add(d);
  }
  return dormers;
}

/* ------------------------------------------------------------------ */
/* 卷涡山花（正立面与后立面的中央制高点）                                 */
/* ------------------------------------------------------------------ */

function createFronton(ctx, opts = {}) {
  const { mats } = ctx;
  const { width = 6.6, extrude = 0.95, depth = 0.045, rear = false } = opts;
  const s = width / 6.6;
  const hw = 3.3 * s;
  const r = 1.95 * s;
  const archY = 3.15 * s;
  const totalH = 5.1 * s;

  const g = new THREE.Group();
  g.name = rear ? 'rear-fronton' : 'front-fronton';

  // 轮廓：直线段 + 贝塞尔肩部 + 半圆拱；按比例缩放可复用于正面嵌板
  const makeShape = (h2, r2, ay2, s2) => {
    const sh = new THREE.Shape();
    sh.moveTo(-h2, 0);
    sh.lineTo(-h2, 1.7 * s2);
    sh.bezierCurveTo(-h2, 2.5 * s2, -2.72 * s2, 2.72 * s2, -(r2 + 0.12 * s2), 2.95 * s2);
    sh.lineTo(-r2, ay2);
    sh.absarc(0, ay2, r2, Math.PI, 0, true);
    sh.lineTo(r2 + 0.12 * s2, 2.95 * s2);
    sh.bezierCurveTo(2.72 * s2, 2.72 * s2, h2, 2.5 * s2, h2, 1.7 * s2);
    sh.lineTo(h2, 0);
    sh.closePath();
    return sh;
  };
  const shape = makeShape(hw, r, archY, s);

  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: extrude,
    bevelEnabled: true,
    bevelThickness: depth,
    bevelSize: depth,
    bevelSegments: 2,
    curveSegments: 48,
  });
  const body = new THREE.Mesh(geo, mats.wallSmooth);
  body.position.z = -extrude;
  body.castShadow = true;
  body.receiveShadow = true;
  g.add(body);
  // 正面一层薄薄的浅色石面，让山花在暮色里更干净
  const face = new THREE.Mesh(new THREE.ShapeGeometry(shape, 48), mats.wallSmooth);
  face.position.z = depth + 0.006;
  face.receiveShadow = true;
  g.add(face);

  const zT = depth + 0.06;

  // 内层嵌板：同一轮廓缩小后略微凸起，打破大面积空白
  const innerShape = makeShape(hw * 0.77, r * 0.77, archY * 0.77, s * 0.77);
  const innerGeo = new THREE.ExtrudeGeometry(innerShape, {
    depth: 0.028,
    bevelEnabled: true,
    bevelThickness: 0.012,
    bevelSize: 0.012,
    bevelSegments: 2,
    curveSegments: 40,
  });
  const innerPanel = new THREE.Mesh(innerGeo, mats.stoneCarved);
  innerPanel.position.set(0, 0.38 * s, depth + 0.004);
  innerPanel.castShadow = true;
  innerPanel.receiveShadow = true;
  g.add(innerPanel);

  // 嵌板两侧的短壁柱，把山花与下方檐口在视觉上连成一体
  for (const sx of [-1, 1]) {
    const px = sx * (hw - 0.34 * s);
    addBox(g, mats.stoneLight, 0.3 * s, 0.16 * s, 0.13, px, 0.38 * s, zT + 0.03);
    addBox(g, mats.stoneLight, 0.22 * s, 1.24 * s, 0.075, px, 1.02 * s, zT + 0.01);
    addBox(g, mats.stoneCarved, 0.028 * s, 1.02 * s, 0.02, px - 0.04 * s, 1.04 * s, zT + 0.05, { cast: false });
    addBox(g, mats.stoneCarved, 0.028 * s, 1.02 * s, 0.02, px + 0.04 * s, 1.04 * s, zT + 0.05, { cast: false });
    addBox(g, mats.stoneLight, 0.32 * s, 0.11 * s, 0.14, px, 1.66 * s, zT + 0.035);
    const curl = new THREE.Mesh(
      torusGeometry(0.13 * s, 0.05 * s, 7, 18, Math.PI * 1.5, px, 1.82 * s, zT + 0.04, 0, 0, sx > 0 ? 0.4 : 2.2),
      mats.stoneLight,
    );
    curl.castShadow = true;
    g.add(curl);
  }

  // 拱券线脚（三道，由外到内）
  const arcs = [
    { rad: r - 0.05 * s, tube: 0.1 * s, mat: mats.stoneLight },
    { rad: r - 0.25 * s, tube: 0.05 * s, mat: mats.stoneTrim },
  ];
  for (const a of arcs) {
    const t = new THREE.Mesh(
      torusGeometry(a.rad, a.tube, 8, 56, Math.PI, 0, archY, zT),
      a.mat,
    );
    t.castShadow = true;
    g.add(t);
  }

  // 圆窗（眼窗）
  const ocY = archY + 0.05 * s;
  const ocZ = depth + 0.085;
  const ocR = 0.58 * s;
  const ring = new THREE.Mesh(
    torusGeometry(ocR, 0.125 * s, 10, 40, Math.PI * 2, 0, ocY, ocZ),
    mats.stoneLight,
  );
  ring.castShadow = true;
  g.add(ring);
  const innerRing = new THREE.Mesh(
    torusGeometry(ocR * 0.67, 0.045 * s, 8, 32, Math.PI * 2, 0, ocY, ocZ + 0.015),
    mats.stoneTrim,
  );
  g.add(innerRing);
  const disc = new THREE.Mesh(new THREE.CircleGeometry(ocR * 0.93, 36), mats.roofDark);
  disc.position.set(0, ocY, zT + 0.01);
  g.add(disc);
  // 圆窗内的石雕花饰：8 片花瓣 + 中心花心
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * Math.PI * 2;
    const petal = new THREE.Mesh(new THREE.SphereGeometry(0.078 * s, 12, 8), mats.stoneLight);
    petal.scale.set(1, 1.9, 0.42);
    petal.position.set(Math.cos(a) * 0.27 * s, ocY + Math.sin(a) * 0.27 * s, zT + 0.04);
    petal.rotation.z = a - Math.PI / 2;
    petal.castShadow = true;
    g.add(petal);
  }
  const ocBoss = new THREE.Mesh(new THREE.SphereGeometry(0.09 * s, 14, 10), mats.brass);
  ocBoss.scale.z = 0.5;
  ocBoss.position.set(0, ocY, zT + 0.055);
  g.add(ocBoss);

  // 肩部卷涡（大 + 小）
  const volArc = Math.PI * 1.56;
  const volutes = [
    { x: hw - 0.68 * s, y: 2.12 * s, rad: 0.43 * s, tube: 0.135 * s, right: true, rzR: 0.32 },
    { x: -(hw - 0.68 * s), y: 2.12 * s, rad: 0.43 * s, tube: 0.135 * s, right: false, rzR: 0.32 },
    { x: hw - 0.27 * s, y: 1.3 * s, rad: 0.24 * s, tube: 0.09 * s, right: true, rzR: 0.2 },
    { x: -(hw - 0.27 * s), y: 1.3 * s, rad: 0.24 * s, tube: 0.09 * s, right: false, rzR: 0.2 },
  ];
  for (const v of volutes) {
    const rz = v.right ? v.rzR : Math.PI - v.rzR - volArc;
    const t = new THREE.Mesh(
      torusGeometry(v.rad, v.tube, 9, 30, volArc, v.x, v.y, zT + 0.01, 0, 0, rz),
      mats.stoneLight,
    );
    t.castShadow = true;
    g.add(t);
    const boss = new THREE.Mesh(new THREE.SphereGeometry(v.rad * 0.34, 12, 8), mats.stoneTrim);
    boss.position.set(v.x, v.y, zT + 0.07);
    boss.scale.z = 0.5;
    boss.castShadow = true;
    g.add(boss);
  }

  // 拱顶拱心石
  addBox(g, mats.stoneLight, 0.34 * s, 0.58 * s, 0.22, 0, archY + r - 0.04 * s, zT + 0.06);
  addBox(g, mats.stoneTrim, 0.46 * s, 0.1 * s, 0.26, 0, archY + r - 0.34 * s, zT + 0.06);

  // 底部两端墩座
  for (const sx of [-1, 1]) {
    addBox(g, mats.stoneCarved, 0.72 * s, 0.34 * s, 0.34, sx * (hw - 0.38 * s), 0.17 * s, -0.12);
  }

  // 拱顶小石饰（尖顶球饰）
  addBox(g, mats.stoneTrim, 0.3 * s, 0.3 * s, 0.3, 0, archY + r + 0.12 * s, 0.0);
  const fin = new THREE.Mesh(new THREE.SphereGeometry(0.16 * s, 16, 12), mats.stoneLight);
  fin.position.set(0, archY + r + 0.39 * s, 0.0);
  fin.castShadow = true;
  g.add(fin);
  const finCone = new THREE.Mesh(new THREE.ConeGeometry(0.08 * s, 0.26 * s, 12), mats.stoneLight);
  finCone.position.set(0, archY + r + 0.64 * s, 0.0);
  finCone.castShadow = true;
  g.add(finCone);

  g.userData.height = totalH;
  return g;
}

/* ------------------------------------------------------------------ */
/* 屋顶总装                                                            */
/* ------------------------------------------------------------------ */

export function buildRoof(root, ctx, factory) {
  const { mats } = ctx;
  const g = new THREE.Group();
  g.name = 'mansard-roof';
  root.add(g);

  const eaveY = wallTop + 0.9; // 10.45
  const eave = { w: roofEaveW, d: roofEaveD };
  const mid = { w: roofMidW, d: roofMidD };
  const top = { w: roofTopW, d: roofTopD };

  // 两层屋面
  buildTier(g, mats, eaveY, eave.w, eave.d, roofMidY, mid.w, mid.d, 'mansard-lower');
  buildTier(g, mats, roofMidY, mid.w, mid.d, roofTopY, top.w, top.d, 'mansard-upper');

  // 竖向接缝肋条与斜脊（下层密、上层疏）
  addRibsAndHips(g, mats, eaveY, eave.w, eave.d, roofMidY, mid.w, mid.d, 0.64);
  addRibsAndHips(g, mats, roofMidY, mid.w, mid.d, roofTopY, top.w, top.d, 0.74);

  // 顶平台与女儿墙压顶
  addBox(g, mats.roofDark, top.w - 0.06, 0.1, top.d - 0.06, 0, roofTopY + 0.02, 0);
  const hwT = top.w / 2, hdT = top.d / 2;
  addBox(g, mats.roofEdge, top.w + 0.04, 0.13, 0.14, 0, roofTopY + 0.1, hdT - 0.04);
  addBox(g, mats.roofEdge, top.w + 0.04, 0.13, 0.14, 0, roofTopY + 0.1, -hdT + 0.04);
  addBox(g, mats.roofEdge, 0.14, 0.13, top.d + 0.04, hwT - 0.04, roofTopY + 0.1, 0);
  addBox(g, mats.roofEdge, 0.14, 0.13, top.d + 0.04, -hwT + 0.04, roofTopY + 0.1, 0);

  // 檐口收边（深色檐沟）
  const fy = eaveY + 0.025;
  addBox(g, mats.roofEdge, eave.w + 0.12, 0.17, 0.2, 0, fy, eave.d / 2 - 0.02);
  addBox(g, mats.roofEdge, eave.w + 0.12, 0.17, 0.2, 0, fy, -eave.d / 2 + 0.02);
  addBox(g, mats.roofEdge, 0.2, 0.17, eave.d + 0.12, eave.w / 2 - 0.02, fy, 0);
  addBox(g, mats.roofEdge, 0.2, 0.17, eave.d + 0.12, -eave.w / 2 + 0.02, fy, 0);

  // 顶平台四角小石饰
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    const px = sx * (hwT - 0.35);
    const pz = sz * (hdT - 0.35);
    addBox(g, mats.stoneTrim, 0.3, 0.24, 0.3, px, roofTopY + 0.2, pz);
    addSphere(g, mats.stoneLight, 0.15, px, roofTopY + 0.48, pz, { segments: 14, rings: 10 });
  }

  // 后部两座石砌烟囱 + 陶土烟囱帽
  for (const sx of [-1, 1]) {
    const cx = sx * 9.2;
    const cz = -2.8;
    addStoneBox(g, mats.wall, 0.96, 2.1, 0.74, cx, 14.25, cz);
    addBox(g, mats.stoneCarved, 1.14, 0.15, 0.92, cx, 15.33, cz);
    addBox(g, mats.stoneLight, 1.28, 0.09, 1.04, cx, 15.44, cz);
    for (const dx of [-0.27, 0, 0.27]) {
      const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.115, 0.135, 0.44, 12), mats.terracotta);
      pot.position.set(cx + dx, 15.7, cz);
      pot.castShadow = true;
      g.add(pot);
      const lip = new THREE.Mesh(new THREE.TorusGeometry(0.115, 0.025, 6, 14), mats.terracotta);
      lip.rotation.x = Math.PI / 2;
      lip.position.set(cx + dx, 15.92, cz);
      g.add(lip);
    }
  }

  // 老虎窗
  addDormers(g, ctx, factory);

  // 正立面卷涡山花（局部朝 +Z）
  const fronton = createFronton(ctx, { width: 6.6, rear: false });
  fronton.position.set(0, 10.18, 7.18);
  g.add(fronton);

  // 后立面小一号山花（局部朝 -Z）
  const rearFronton = createFronton(ctx, { width: 5.5, extrude: 0.85, rear: true });
  rearFronton.rotation.y = Math.PI;
  rearFronton.position.set(0, 10.14, -7.15);
  g.add(rearFronton);

  return g;
}
