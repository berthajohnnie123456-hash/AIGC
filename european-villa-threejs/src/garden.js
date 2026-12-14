import * as THREE from 'three';
import { DIM } from './config.js';
import {
  addBox,
  addStoneBox,
  addCylinder,
  addSphere,
  groundPlane,
  torusGeometry,
  mergeAll,
  seededRandom,
} from './utils.js';
import { straightRailingGeometry, addRailing } from './iron.js';
import { makeFoliageGeometry, addUrn } from './props.js';

const {
  halfD,
  baseY,
  fenceX,
  fenceZ0,
  fenceZ1,
  gateZ,
  fountainZ,
} = DIM;

/* ================================================================== */
/* 小工具                                                              */
/* ================================================================== */

function flowerClusterGeometry() {
  const geos = [];
  const offsets = [
    [0, 0.02, 0],
    [0.075, 0, 0.03],
    [-0.06, 0.015, 0.055],
    [0.02, 0.03, -0.07],
    [-0.045, 0.0, -0.045],
  ];
  for (const [x, y, z] of offsets) {
    const g = new THREE.IcosahedronGeometry(0.058, 0);
    g.translate(x, y, z);
    geos.push(g);
  }
  const merged = mergeAll(geos);
  return merged;
}

function addFlowerInstances(parent, mats, { x0, x1, z0, z1, y, count, seed, mat, geo, scaleRange = [0.75, 1.35] }) {
  const rng = seededRandom(seed);
  const inst = new THREE.InstancedMesh(geo, mat, count);
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const e = new THREE.Euler();
  const p = new THREE.Vector3();
  const sc = new THREE.Vector3();
  for (let i = 0; i < count; i++) {
    // 靠边稍密，形成花境边缘更丰满的效果
    const u = rng();
    const v = rng();
    const px = x0 + 0.18 + u * (x1 - x0 - 0.36);
    const pz = z0 + 0.18 + v * (z1 - z0 - 0.36);
    const s = scaleRange[0] + rng() * (scaleRange[1] - scaleRange[0]);
    p.set(px, y + 0.02 + rng() * 0.06, pz);
    e.set(0, rng() * Math.PI * 2, 0);
    q.setFromEuler(e);
    sc.set(s, s * (0.8 + rng() * 0.4), s);
    m.compose(p, q, sc);
    inst.setMatrixAt(i, m);
  }
  inst.instanceMatrix.needsUpdate = true;
  inst.castShadow = false;
  inst.receiveShadow = true;
  inst.frustumCulled = false;
  parent.add(inst);
  return inst;
}

/** 覆盖土 + 黄杨绿篱边框 + 白/粉花丛的花坛 */
function addFlowerBed(parent, mats, { x0, x1, z0, z1, seed = 1, flowers = 170, hedge = true, flowerGeo, y = 0.06 }) {
  const cx = (x0 + x1) / 2;
  const cz = (z0 + z1) / 2;
  const w = x1 - x0;
  const d = z1 - z0;
  // 覆盖土
  addStoneBox(parent, mats.groundMulch, w, 0.06, d, cx, y, cz, { tileW: 1.7, tileH: 1.7, cast: false });
  // 绿篱边框
  if (hedge) {
    const hh = 0.26;
    const th = 0.17;
    const hy = y + hh / 2 + 0.02;
    addBox(parent, mats.hedge, w + th, hh, th, cx, hy, z0 - th / 2 + 0.02);
    addBox(parent, mats.hedge, w + th, hh, th, cx, hy, z1 + th / 2 - 0.02);
    addBox(parent, mats.hedge, th, hh, d, x0 - th / 2 + 0.02, hy, cz);
    addBox(parent, mats.hedge, th, hh, d, x1 + th / 2 - 0.02, hy, cz);
    // 四角小圆球，软化直角
    for (const [sx, sz] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
      const b = addSphere(parent, mats.leafDark, 0.19, cx + (sx * (w + th)) / 2 - sx * 0.02, hy + 0.06, cz + (sz * (d + th)) / 2 - sz * 0.02, { segments: 12, rings: 8 });
      b.scale.y = 0.85;
    }
  }
  if (flowers > 0) {
    const nWhite = Math.round(flowers * 0.72);
    const nBlush = flowers - nWhite;
    addFlowerInstances(parent, mats, {
      x0, x1, z0, z1, y: y + 0.03, count: nWhite, seed: seed * 3 + 1, mat: mats.flowerWhite, geo: flowerGeo,
    });
    addFlowerInstances(parent, mats, {
      x0, x1, z0, z1, y: y + 0.03, count: nBlush, seed: seed * 3 + 2, mat: mats.flowerBlush, geo: flowerGeo,
    });
  }
}

/** 球形/锥形修剪灌木（地栽） */
function addTopiaryTree(parent, mats, x, z, opts = {}) {
  const { radius = 1.3, trunkH = 1.75, seed = 1, baseY: by = 0.06, cone = false, height = 2.5 } = opts;
  if (cone) {
    addCylinder(parent, mats.trunk, 0.075, 0.11, 0.46, x, by + 0.23, z, { segments: 10 });
    const geo = new THREE.ConeGeometry(radius, height, 18, 8);
    const pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const px = pos.getX(i);
      const py = pos.getY(i);
      const pz = pos.getZ(i);
      const n = 1 + 0.07 * Math.sin(py * 7 + seed) + 0.05 * Math.sin(px * 11 + pz * 9 + seed * 2);
      pos.setXYZ(i, px * n, py, pz * n);
    }
    geo.computeVertexNormals();
    const m = new THREE.Mesh(geo, mats.leafMid);
    m.position.set(x, by + 0.4 + height / 2, z);
    m.rotation.y = seed;
    m.castShadow = true;
    m.receiveShadow = true;
    parent.add(m);
    // 顶部一小簇亮叶
    const top = new THREE.Mesh(makeFoliageGeometry(radius * 0.22, 1, seed + 2, 0.07), mats.leafLight);
    top.position.set(x, by + 0.4 + height - radius * 0.1, z);
    top.castShadow = true;
    parent.add(top);
    return;
  }
  const tH = trunkH + radius * 0.4;
  addCylinder(parent, mats.trunk, 0.105, 0.16, tH, x, by + tH / 2, z, { segments: 12 });
  // 树干根部的小叶丛
  const base = new THREE.Mesh(makeFoliageGeometry(0.62, 1, seed + 5, 0.09), mats.leafDark);
  base.position.set(x, by + 0.32, z);
  base.scale.y = 0.7;
  base.castShadow = true;
  parent.add(base);
  const ballY = by + trunkH + radius * 0.82;
  const ball = new THREE.Mesh(makeFoliageGeometry(radius, 4, seed, 0.06), mats.leafMid);
  ball.position.set(x, ballY, z);
  ball.rotation.y = seed * 0.7;
  ball.castShadow = true;
  ball.receiveShadow = true;
  parent.add(ball);
  // 顶部受光小半球，给球形一点层次
  const crown = new THREE.Mesh(makeFoliageGeometry(radius * 0.52, 2, seed + 7, 0.08), mats.leafLight);
  crown.position.set(x + radius * 0.12, ballY + radius * 0.72, z + radius * 0.1);
  crown.castShadow = true;
  parent.add(crown);
}

/* ================================================================== */
/* 入口台阶                                                            */
/* ================================================================== */

function buildFrontSteps(root, mats) {
  const g = new THREE.Group();
  g.name = 'front-steps';
  root.add(g);

  const stepW = 5.3;
  const n = 5;
  const rise = baseY / n; // 0.19
  const run = 0.43;
  const topFront = 7.15; // 最高一级的踏步前缘
  for (let i = 0; i < n; i++) {
    const topY = (i + 1) * rise;
    const zFront = topFront + (n - 1 - i) * run;
    addBox(g, mats.stoneTrim, stepW, topY, run + 0.03, 0, topY / 2, zFront - run / 2);
    // 踏步前缘的浅色鼻线
    addBox(g, mats.stoneLight, stepW + 0.06, 0.045, 0.075, 0, topY - 0.022, zFront + 0.012);
  }
  // 顶部平台与入口门槛
  addBox(g, mats.stoneTrim, stepW, baseY, 0.72, 0, baseY / 2, 7.02);
  addBox(g, mats.stoneLight, 3.4, 0.045, 0.7, 0, baseY + 0.022, 6.95);
  // 台阶两侧的矮墙与基座
  const cheekZ0 = 7.12;
  const cheekZ1 = 8.9;
  for (const s of [-1, 1]) {
    const x = s * 3.05;
    addBox(g, mats.stoneCarved, 0.34, 0.82, cheekZ1 - cheekZ0 + 0.5, x, 0.41, (cheekZ0 + cheekZ1) / 2 + 0.12);
    addBox(g, mats.stoneLight, 0.42, 0.09, cheekZ1 - cheekZ0 + 0.62, x, 0.855, (cheekZ0 + cheekZ1) / 2 + 0.12);
    // 前端方墩
    addBox(g, mats.stoneTrim, 0.58, 1.03, 0.58, x, 0.515, cheekZ1 + 0.28);
    addBox(g, mats.stoneLight, 0.68, 0.11, 0.68, x, 1.08, cheekZ1 + 0.28);
    addBox(g, mats.stoneCarved, 0.62, 0.08, 0.62, x, 0.06, cheekZ1 + 0.28);
    addUrn(g, mats, x, 1.135, cheekZ1 + 0.28, {
      scale: 1.0, radius: 0.42, seed: s > 0 ? 11 : 12, leafMat: mats.leafMid,
    });
  }
  // 台阶下方的门前小灯（晚上会亮）
  for (const s of [-1, 1]) {
    addSphere(g, mats.bulb, 0.055, s * 3.05, 0.12, 9.34, { segments: 10, rings: 8 });
  }
  return g;
}

/* ================================================================== */
/* 喷泉                                                                */
/* ================================================================== */

function latheFromProfile(points, segments = 48) {
  return new THREE.LatheGeometry(
    points.map(([r, y]) => new THREE.Vector2(r, y)),
    segments,
  );
}

function buildFountain(root, ctx) {
  const { mats } = ctx;
  const g = new THREE.Group();
  g.name = 'fountain';
  g.position.set(0, 0, fountainZ);
  root.add(g);

  // 外圈基座
  const baseStep = new THREE.Mesh(new THREE.CylinderGeometry(2.18, 2.24, 0.1, 64), mats.plinth);
  baseStep.position.y = 0.05;
  baseStep.receiveShadow = true;
  baseStep.castShadow = true;
  g.add(baseStep);
  const baseStep2 = new THREE.Mesh(new THREE.CylinderGeometry(2.02, 2.08, 0.1, 64), mats.stoneCarved);
  baseStep2.position.y = 0.15;
  baseStep2.receiveShadow = true;
  g.add(baseStep2);

  // 大水池
  const basin = new THREE.Mesh(new THREE.CylinderGeometry(1.86, 1.96, 0.44, 64), mats.stoneTrim);
  basin.position.y = 0.36;
  basin.castShadow = true;
  basin.receiveShadow = true;
  g.add(basin);
  const basinBand = new THREE.Mesh(new THREE.TorusGeometry(1.9, 0.065, 8, 64), mats.stoneCarved);
  basinBand.rotation.x = Math.PI / 2;
  basinBand.position.y = 0.2;
  g.add(basinBand);
  const rim = new THREE.Mesh(new THREE.TorusGeometry(1.85, 0.1, 10, 64), mats.stoneLight);
  rim.rotation.x = Math.PI / 2;
  rim.position.y = 0.59;
  rim.castShadow = true;
  g.add(rim);

  // 池水
  const waterMain = new THREE.Mesh(new THREE.CircleGeometry(1.7, 64), mats.water);
  waterMain.rotation.x = -Math.PI / 2;
  waterMain.position.y = 0.535;
  waterMain.receiveShadow = true;
  g.add(waterMain);

  // 基座与下柱
  const pedestal = new THREE.Mesh(
    latheFromProfile([
      [0.0, 0.55], [0.58, 0.55], [0.62, 0.66], [0.5, 0.74], [0.36, 0.82],
      [0.28, 0.92], [0.26, 1.22], [0.36, 1.3], [0.0, 1.3],
    ], 40),
    mats.stoneCarved,
  );
  pedestal.castShadow = true;
  pedestal.receiveShadow = true;
  g.add(pedestal);

  // 下层水盘
  const bowlLow = new THREE.Mesh(
    latheFromProfile([
      [0.0, 1.27], [0.2, 1.27], [0.32, 1.36], [0.64, 1.42], [0.9, 1.52], [1.05, 1.64],
      [1.1, 1.72], [1.08, 1.765], [1.01, 1.77], [0.93, 1.69], [0.73, 1.6], [0.46, 1.55], [0.0, 1.53],
    ], 56),
    mats.stoneLight,
  );
  bowlLow.castShadow = true;
  bowlLow.receiveShadow = true;
  g.add(bowlLow);
  const waterLow = new THREE.Mesh(new THREE.CircleGeometry(0.95, 48), mats.water);
  waterLow.rotation.x = -Math.PI / 2;
  waterLow.position.y = 1.705;
  g.add(waterLow);

  // 上柱与上层水盘
  const bowlUp = new THREE.Mesh(
    latheFromProfile([
      [0.0, 1.45], [0.19, 1.45], [0.22, 1.62], [0.14, 1.76], [0.16, 1.96], [0.3, 2.07],
      [0.5, 2.17], [0.62, 2.33], [0.645, 2.44], [0.62, 2.47], [0.55, 2.47], [0.48, 2.38],
      [0.3, 2.3], [0.0, 2.27],
    ], 48),
    mats.stoneLight,
  );
  bowlUp.castShadow = true;
  bowlUp.receiveShadow = true;
  g.add(bowlUp);
  const waterMid = new THREE.Mesh(new THREE.CircleGeometry(0.55, 40), mats.water);
  waterMid.rotation.x = -Math.PI / 2;
  waterMid.position.y = 2.425;
  g.add(waterMid);

  // 顶部花饰
  const finial = new THREE.Mesh(
    latheFromProfile([
      [0.0, 2.42], [0.1, 2.42], [0.12, 2.5], [0.06, 2.6], [0.09, 2.72], [0.17, 2.82],
      [0.19, 2.9], [0.11, 2.98], [0.06, 3.04], [0.13, 3.12], [0.12, 3.18], [0.0, 3.22],
    ], 32),
    mats.stoneCarved,
  );
  finial.castShadow = true;
  g.add(finial);

  // 细水柱（半透明）+ 水花冠
  const jet = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.048, 0.66, 10, 1, true), mats.waterJet);
  jet.position.y = 3.54;
  g.add(jet);
  const splash = new THREE.Mesh(new THREE.TorusGeometry(0.075, 0.022, 6, 16), mats.waterJet);
  splash.rotation.x = Math.PI / 2;
  splash.position.y = 3.88;
  g.add(splash);
  const midStream = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.06, 0.3, 10, 1, true), mats.waterJet);
  midStream.position.y = 2.53;
  g.add(midStream);

  // 弧线水流：顶部 → 上盘，上盘 → 下盘
  const streamGeos = [];
  const topSpouts = 8;
  const lowerSpouts = 8;
  for (let i = 0; i < topSpouts; i++) {
    const a = (i / topSpouts) * Math.PI * 2 + 0.2;
    const curve = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(Math.cos(a) * 0.04, 3.08, Math.sin(a) * 0.04),
      new THREE.Vector3(Math.cos(a) * 0.38, 3.46, Math.sin(a) * 0.38),
      new THREE.Vector3(Math.cos(a) * 0.56, 2.46, Math.sin(a) * 0.56),
    );
    streamGeos.push(new THREE.TubeGeometry(curve, 18, 0.017, 5, false));
  }
  for (let i = 0; i < lowerSpouts; i++) {
    const a = (i / lowerSpouts) * Math.PI * 2 + 0.55;
    const curve = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(Math.cos(a) * 0.64, 2.45, Math.sin(a) * 0.64),
      new THREE.Vector3(Math.cos(a) * 0.99, 2.44, Math.sin(a) * 0.99),
      new THREE.Vector3(Math.cos(a) * 0.98, 1.73, Math.sin(a) * 0.98),
    );
    streamGeos.push(new THREE.TubeGeometry(curve, 18, 0.016, 5, false));
  }
  const streams = new THREE.Mesh(mergeAll(streamGeos), mats.waterJet);
  streams.name = 'fountain-streams';
  g.add(streams);

  // 水珠粒子（解析曲线上的循环运动，无状态累积）
  const rng = seededRandom(401);
  const seeds = [];
  // 中央喷泉
  for (let i = 0; i < 34; i++) {
    seeds.push({
      type: 0,
      offset: rng(),
      speed: 0.85 + rng() * 0.3,
      vx: (rng() - 0.5) * 0.5,
      vz: (rng() - 0.5) * 0.5,
      vy: 2.25 + rng() * 0.75,
      life: 0.5 + rng() * 0.1,
    });
  }
  // 顶部弧线水珠
  for (let s = 0; s < topSpouts; s++) {
    const a = (s / topSpouts) * Math.PI * 2 + 0.2;
    for (let j = 0; j < 11; j++) {
      seeds.push({ type: 1, angle: a, offset: rng(), speed: 0.8 + rng() * 0.35, jitter: (rng() - 0.5) * 0.06 });
    }
  }
  // 下层弧线水珠
  for (let s = 0; s < lowerSpouts; s++) {
    const a = (s / lowerSpouts) * Math.PI * 2 + 0.55;
    for (let j = 0; j < 8; j++) {
      seeds.push({ type: 2, angle: a, offset: rng(), speed: 0.72 + rng() * 0.3, jitter: (rng() - 0.5) * 0.07 });
    }
  }
  const count = seeds.length;
  const positions = new Float32Array(count * 3);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  const points = new THREE.Points(geo, mats.droplet);
  points.frustumCulled = false;
  points.name = 'fountain-droplets';
  g.add(points);

  const tmp = new THREE.Vector3();
  function update(dt, elapsed) {
    // 水面细波
    mats.water.normalMap.offset.x = elapsed * 0.017;
    mats.water.normalMap.offset.y = elapsed * 0.024;
    // 水花轻微呼吸
    jet.scale.x = 1 + Math.sin(elapsed * 5.2) * 0.1;
    jet.scale.z = jet.scale.x;
    const arr = geo.attributes.position.array;
    for (let i = 0; i < count; i++) {
      const sp = seeds[i];
      let t;
      let x;
      let y;
      let z;
      if (sp.type === 0) {
        t = ((elapsed * sp.speed + sp.offset) % 1) * sp.life;
        x = sp.vx * t;
        z = sp.vz * t;
        y = 3.22 + sp.vy * t - 4.9 * t * t;
      } else if (sp.type === 1) {
        t = (elapsed * sp.speed + sp.offset) % 1;
        const omt = 1 - t;
        const r = omt * omt * 0.04 + 2 * omt * t * 0.38 + t * t * 0.56 + sp.jitter * Math.sin(t * Math.PI);
        y = omt * omt * 3.08 + 2 * omt * t * 3.46 + t * t * 2.46 + Math.sin(t * Math.PI) * 0.04;
        x = Math.cos(sp.angle) * r;
        z = Math.sin(sp.angle) * r;
      } else {
        t = (elapsed * sp.speed + sp.offset) % 1;
        const omt = 1 - t;
        const r = omt * omt * 0.64 + 2 * omt * t * 0.99 + t * t * 0.98 + sp.jitter * Math.sin(t * Math.PI);
        y = omt * omt * 2.45 + 2 * omt * t * 2.44 + t * t * 1.73;
        x = Math.cos(sp.angle) * r;
        z = Math.sin(sp.angle) * r;
      }
      arr[i * 3] = x;
      arr[i * 3 + 1] = y;
      arr[i * 3 + 2] = z;
    }
    geo.attributes.position.needsUpdate = true;
    tmp.set(0, 0, 0);
  }

  // 池沿四周的小地灯
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * Math.PI * 2 + Math.PI / 4;
    addSphere(g, mats.bulb, 0.055, Math.cos(a) * 2.02, 0.16, Math.sin(a) * 2.02, { segments: 10, rings: 8 });
  }

  return { group: g, update };
}

/* ================================================================== */
/* 复古路灯                                                            */
/* ================================================================== */

function createLampPost(ctx, parent, x, z) {
  const { mats } = ctx;
  const g = new THREE.Group();
  g.name = 'lamp-post';
  g.position.set(x, 0, z);

  // 基座
  addBox(g, mats.stoneCarved, 0.5, 0.14, 0.5, 0, 0.07, 0);
  addBox(g, mats.stoneTrim, 0.42, 0.1, 0.42, 0, 0.19, 0);
  addCylinder(g, mats.iron, 0.14, 0.19, 0.34, 0, 0.41, 0, { segments: 16 });
  addCylinder(g, mats.iron, 0.1, 0.14, 0.12, 0, 0.64, 0, { segments: 16 });
  // 灯杆（下粗上细）
  addCylinder(g, mats.iron, 0.052, 0.085, 3.05, 0, 2.22, 0, { segments: 14 });
  // 装饰环
  for (const y of [0.96, 1.55, 2.92]) {
    const r = new THREE.Mesh(new THREE.TorusGeometry(y > 2.5 ? 0.075 : 0.095, 0.028, 6, 18), mats.iron);
    r.rotation.x = Math.PI / 2;
    r.position.y = y;
    g.add(r);
  }
  // 灯臂与卷草
  for (const s of [-1, 1]) {
    const arm = new THREE.Mesh(new THREE.TorusGeometry(0.22, 0.024, 6, 18, Math.PI * 0.75), mats.iron);
    arm.position.set(s * 0.18, 3.38, 0);
    arm.rotation.z = s > 0 ? -Math.PI * 0.35 : Math.PI * 1.1;
    g.add(arm);
  }
  // 灯托
  addCylinder(g, mats.iron, 0.17, 0.07, 0.12, 0, 3.44, 0, { segments: 16 });
  addBox(g, mats.iron, 0.5, 0.055, 0.055, 0, 3.46, 0);

  // 灯笼玻璃：四棱台（旋转 45° 让一个面朝前）
  const glass = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.17, 0.52, 4, 1, true), mats.lampGlass);
  glass.rotation.y = Math.PI / 4;
  glass.position.y = 3.76;
  glass.castShadow = false;
  g.add(glass);
  // 灯笼框架：四根角柱 + 上下框
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * Math.PI * 2 + Math.PI / 4;
    const bottom = new THREE.Vector3(Math.cos(a) * 0.155, 3.51, Math.sin(a) * 0.155);
    const top = new THREE.Vector3(Math.cos(a) * 0.225, 4.01, Math.sin(a) * 0.225);
    const len = bottom.distanceTo(top);
    const bar = new THREE.Mesh(new THREE.BoxGeometry(0.028, len, 0.028), mats.iron);
    bar.position.copy(bottom).add(top).multiplyScalar(0.5);
    bar.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), top.clone().sub(bottom).normalize());
    bar.castShadow = true;
    g.add(bar);
  }
  const topFrame = new THREE.Mesh(new THREE.TorusGeometry(0.225, 0.026, 6, 4), mats.iron);
  topFrame.rotation.x = Math.PI / 2;
  topFrame.rotation.z = Math.PI / 4;
  topFrame.position.y = 4.01;
  g.add(topFrame);
  const bottomFrame = new THREE.Mesh(new THREE.TorusGeometry(0.155, 0.028, 6, 4), mats.iron);
  bottomFrame.rotation.x = Math.PI / 2;
  bottomFrame.rotation.z = Math.PI / 4;
  bottomFrame.position.y = 3.51;
  g.add(bottomFrame);
  // 灯帽
  const cap = new THREE.Mesh(new THREE.ConeGeometry(0.36, 0.28, 4), mats.iron);
  cap.rotation.y = Math.PI / 4;
  cap.position.y = 4.15;
  cap.castShadow = true;
  g.add(cap);
  addCylinder(g, mats.iron, 0.05, 0.07, 0.07, 0, 4.03, 0, { segments: 12 });
  const finial = new THREE.Mesh(new THREE.SphereGeometry(0.055, 12, 8), mats.iron);
  finial.position.y = 4.32;
  g.add(finial);
  // 灯帽下的四个小卷耳
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * Math.PI * 2 + Math.PI / 4;
    const curl = new THREE.Mesh(new THREE.TorusGeometry(0.065, 0.016, 5, 12, Math.PI * 1.3), mats.iron);
    curl.position.set(Math.cos(a) * 0.29, 4.06, Math.sin(a) * 0.29);
    curl.rotation.y = -a;
    g.add(curl);
  }

  // 暖光点光源
  const light = new THREE.PointLight(0xffb766, 0, 13, 2);
  light.position.set(0, 3.76, 0);
  light.userData.baseIntensity = 30;
  light.userData.kind = 'lamp';
  g.add(light);
  ctx.lampLights.push(light);
  ctx.lampGlowAnchors.push(new THREE.Vector3(x, 3.76, z));

  parent.add(g);
  return g;
}

/* ================================================================== */
/* 铁艺围栏与侧门                                                       */
/* ================================================================== */

function addPier(root, mats, x, z, { tall = false } = {}) {
  const w = tall ? 0.58 : 0.5;
  const h = tall ? 2.28 : 2.06;
  addBox(root, mats.stoneCarved, w + 0.12, 0.32, w + 0.12, x, 0.16, z);
  addBox(root, mats.stoneTrim, w, h, w, x, 0.32 + (h - 0.32) / 2 + 0.0, z);
  addBox(root, mats.stoneLight, w + 0.14, 0.11, w + 0.14, x, h + 0.055, z);
  addBox(root, mats.stoneTrim, w + 0.04, 0.07, w + 0.04, x, h + 0.145, z);
  const capY = h + 0.18;
  if (tall) {
    const cap = new THREE.Mesh(new THREE.ConeGeometry(w * 0.72, 0.26, 4), mats.stoneLight);
    cap.rotation.y = Math.PI / 4;
    cap.position.set(x, capY + 0.1, z);
    cap.castShadow = true;
    root.add(cap);
    addSphere(root, mats.stoneLight, 0.12, x, capY + 0.34, z, { segments: 14, rings: 10 });
  } else {
    const cap = new THREE.Mesh(new THREE.ConeGeometry(w * 0.68, 0.24, 4), mats.stoneLight);
    cap.rotation.y = Math.PI / 4;
    cap.position.set(x, capY + 0.08, z);
    cap.castShadow = true;
    root.add(cap);
  }
}

function addFenceSide(root, mats, sign) {
  const x = sign * fenceX;
  const rotY = (sign * Math.PI) / 2;
  const piers = [fenceZ0, 12.55, 14.2, 17.4, 21.1, 24.75, fenceZ1];
  const gateA = 14.2;
  const gateB = 17.4;

  // 石墩
  for (const z of piers) addPier(root, mats, x, z, { tall: z === gateA || z === gateB });

  // 栏杆面板与石基座
  for (let i = 0; i < piers.length - 1; i++) {
    const a = piers[i];
    const b = piers[i + 1];
    if (Math.abs(a - gateA) < 0.01 && Math.abs(b - gateB) < 0.01) continue; // 门洞
    const len = b - a - 0.52;
    const zc = (a + b) / 2;
    addBox(root, mats.stoneCarved, 0.28, 0.32, len + 0.2, x, 0.16, zc);
    addBox(root, mats.stoneLight, 0.36, 0.065, len + 0.24, x, 0.355, zc);
    const geo = straightRailingGeometry(len, 1.48, {
      barSpacing: 0.165, finials: true, rings: true, tube: 0.028,
    });
    addRailing(root, geo, mats.iron, x, 0.385, zc, rotY, 'fence-panel');
  }

  // 侧门：双扇闭合铁门 + 拱形门冠
  const leafW = 1.27;
  const leafGeo = straightRailingGeometry(leafW, 1.68, {
    barSpacing: 0.15, finials: true, rings: true, medallion: true, tube: 0.03,
  });
  for (const d of [-0.64, 0.64]) {
    addRailing(root, leafGeo, mats.iron, x, 0.38, gateZ + d, rotY, 'garden-gate-leaf');
    const arch = new THREE.Mesh(torusGeometry(leafW / 2, 0.034, 7, 28, Math.PI, x, 2.06, gateZ + d, 0, Math.PI / 2, 0), mats.iron);
    arch.castShadow = true;
    root.add(arch);
    addBox(root, mats.iron, 0.08, 0.08, 0.08, x, 2.07, gateZ + d + (d > 0 ? -leafW / 2 + 0.02 : leafW / 2 - 0.02));
    addSphere(root, mats.brass, 0.07, x + sign * 0.04, 1.28, gateZ + d + (d > 0 ? -0.08 : 0.08), { segments: 12, rings: 8 });
  }
  // 门槛
  addBox(root, mats.paversDark, 0.4, 0.06, gateB - gateA - 0.5, x, 0.035, gateZ);
  // 门柱上的小灯球
  for (const z of [gateA, gateB]) {
    addSphere(root, mats.bulb, 0.06, x + sign * 0.0, 2.78, z, { segments: 10, rings: 8 });
  }
}

/* ================================================================== */
/* 远景：外围绿篱与树列，用来收束地平线、衬托建筑轮廓                    */
/* ================================================================== */

function addBackdropTree(parent, mats, x, z, opts = {}) {
  const { height = 8, radius = 1, seed = 1, round = false, scaleX = 1 } = opts;
  if (round) {
    // 远景阔叶/球形树：粗干 + 三团深色树冠
    const th = height * 0.42;
    addCylinder(parent, mats.trunk, 0.2, 0.34, th, x, th / 2, z, { segments: 8 });
    const lo = new THREE.Mesh(makeFoliageGeometry(radius, 2, seed, 0.09), mats.leafBackdrop);
    lo.position.set(x, th + radius * 0.55, z);
    lo.scale.set(1, 0.92, 1);
    lo.castShadow = true;
    lo.receiveShadow = true;
    parent.add(lo);
    const hi = new THREE.Mesh(makeFoliageGeometry(radius * 0.7, 2, seed + 2, 0.09), mats.leafBackdropLight);
    hi.position.set(x - radius * 0.25, th + radius * 1.2, z + radius * 0.15);
    hi.castShadow = true;
    parent.add(hi);
    const side = new THREE.Mesh(makeFoliageGeometry(radius * 0.62, 2, seed + 4, 0.09), mats.leafBackdrop);
    side.position.set(x + radius * 0.55, th + radius * 0.5, z - radius * 0.2);
    side.castShadow = true;
    parent.add(side);
    return;
  }
  // 远景柱形/意大利柏树：细干 + 三层拉长的团块
  addCylinder(parent, mats.trunk, 0.12, 0.2, height * 0.3, x, height * 0.15, z, { segments: 8 });
  const layers = [
    { r: radius, h: height * 0.3, y: height * 0.27, mat: mats.leafBackdrop },
    { r: radius * 0.82, h: height * 0.27, y: height * 0.52, mat: mats.leafBackdropLight },
    { r: radius * 0.58, h: height * 0.25, y: height * 0.75, mat: mats.leafBackdrop },
  ];
  layers.forEach((L, i) => {
    const geo = makeFoliageGeometry(1, 2, seed + i * 3, 0.08);
    const m = new THREE.Mesh(geo, L.mat);
    m.position.set(x, L.y, z);
    m.scale.set(L.r * scaleX, L.h, L.r * scaleX);
    m.rotation.y = seed + i * 0.7;
    m.castShadow = true;
    m.receiveShadow = true;
    parent.add(m);
  });
}

function addBackdrop(root, mats) {
  const g = new THREE.Group();
  g.name = 'backdrop';
  root.add(g);

  // 外围高绿篱：后侧与左右两侧，构成庭院边界
  addBox(g, mats.leafBackdrop, 56, 2.7, 1.3, 0, 1.35, -25.0, { cast: false });
  addBox(g, mats.leafBackdrop, 1.3, 2.7, 38, -27.6, 1.35, -6.2, { cast: false });
  addBox(g, mats.leafBackdrop, 1.3, 2.7, 38, 27.6, 1.35, -6.2, { cast: false });
  // 绿篱压顶的一线亮色
  addBox(g, mats.leafBackdropLight, 56, 0.18, 1.0, 0, 2.76, -25.0, { cast: false });
  addBox(g, mats.leafBackdropLight, 1.0, 0.18, 38, -27.6, 2.76, -6.2, { cast: false });
  addBox(g, mats.leafBackdropLight, 1.0, 0.18, 38, 27.6, 2.76, -6.2, { cast: false });

  // 柱形树列（高矮错落，左右近似对称）
  const cypress = [
    [-18.4, -7.2, 7.6, 0.95, 1],
    [18.4, -7.2, 7.6, 0.95, 2],
    [-25.0, -2.4, 8.6, 1.05, 3],
    [25.0, -2.4, 8.6, 1.05, 4],
    [-22.4, -14.2, 9.4, 1.1, 5],
    [22.4, -14.2, 9.4, 1.1, 6],
    [-17.6, -19.2, 7.2, 0.92, 7],
    [17.6, -19.2, 7.2, 0.92, 8],
    [-14.2, -21.8, 6.4, 0.84, 9],
    [14.2, -21.8, 6.4, 0.84, 10],
    [-4.4, -27.2, 8.4, 1.05, 11],
    [5.2, -27.4, 8.0, 1.0, 12],
  ];
  for (const [x, z, h, r, seed] of cypress) addBackdropTree(g, mats, x, z, { height: h, radius: r, seed });

  // 几棵更远的圆冠树，补足树冠层次
  const rounds = [
    [-26.4, 4.6, 6.2, 2.25, 21],
    [26.4, 4.6, 6.2, 2.25, 22],
    [-24.0, -20.8, 6.8, 2.4, 23],
    [24.0, -20.8, 6.8, 2.4, 24],
    [-10.6, -28.8, 6.6, 2.4, 25],
    [10.8, -29.0, 6.9, 2.5, 26],
  ];
  for (const [x, z, h, r, seed] of rounds) addBackdropTree(g, mats, x, z, { height: h, radius: r, seed, round: true });

  return g;
}

/* ================================================================== */
/* 庭院总装                                                            */
/* ================================================================== */

export function buildGarden(scene, ctx) {
  const { mats } = ctx;
  const root = new THREE.Group();
  root.name = 'garden';
  scene.add(root);

  const flowerGeo = flowerClusterGeometry();

  /* ---------- 草地基底 ---------- */
  groundPlane(root, mats.lawn, 120, 120, 0, -0.012, -4, mats.lawnUV);

  /* ---------- 中央铺地与前庭 ---------- */
  const paveY = 0.035;
  // 中央前庭
  groundPlane(root, mats.pavers, 15.0, 22.8, 0, paveY, 17.8, mats.paverUV);
  // 通往两侧小门的横向步道
  for (const s of [-1, 1]) {
    groundPlane(root, mats.pavers, 6.4, 2.25, s * 10.7, paveY + 0.003, gateZ, mats.paverUV);
  }
  // 边界压边石（兼作铺地与草地的收口）
  addStoneBox(root, mats.paversDark, 0.24, 0.07, 22.3, -7.5, 0.07, 17.85, { tileW: 2.6, tileH: 2.6 });
  addStoneBox(root, mats.paversDark, 0.24, 0.07, 22.3, 7.5, 0.07, 17.85, { tileW: 2.6, tileH: 2.6 });
  addStoneBox(root, mats.paversDark, 15.1, 0.07, 0.24, 0, 0.07, 29.05, { tileW: 2.6, tileH: 2.6 });
  for (const s of [-1, 1]) {
    addStoneBox(root, mats.paversDark, 6.4, 0.07, 0.2, s * 10.7, 0.07, gateZ - 1.125, { tileW: 2.6, tileH: 2.6 });
    addStoneBox(root, mats.paversDark, 6.4, 0.07, 0.2, s * 10.7, 0.07, gateZ + 1.125, { tileW: 2.6, tileH: 2.6 });
  }
  // 通向门廊的中轴黑石镶边
  addStoneBox(root, mats.paversDark, 0.26, 0.06, 1.35, -1.25, 0.072, 9.78, { tileW: 2.6, tileH: 2.6 });
  addStoneBox(root, mats.paversDark, 0.26, 0.06, 1.35, 1.25, 0.072, 9.78, { tileW: 2.6, tileH: 2.6 });
  // 喷泉外的同心镶边
  const inlayOuter = new THREE.Mesh(new THREE.RingGeometry(2.42, 2.8, 72), mats.paversDark);
  inlayOuter.rotation.x = -Math.PI / 2;
  inlayOuter.position.set(0, 0.073, fountainZ);
  inlayOuter.receiveShadow = true;
  root.add(inlayOuter);
  const inlayInner = new THREE.Mesh(new THREE.RingGeometry(2.3, 2.42, 72), mats.stoneLight);
  inlayInner.rotation.x = -Math.PI / 2;
  inlayInner.position.set(0, 0.075, fountainZ);
  root.add(inlayInner);
  // 中轴上的菱形黑石镶嵌
  const diamond = new THREE.Mesh(new THREE.PlaneGeometry(1.6, 1.6), mats.paversDark);
  diamond.rotation.x = -Math.PI / 2;
  diamond.rotation.z = Math.PI / 4;
  diamond.position.set(0, 0.074, 19.2);
  diamond.receiveShadow = true;
  root.add(diamond);
  const diamondIn = new THREE.Mesh(new THREE.PlaneGeometry(1.02, 1.02), mats.stoneLight);
  diamondIn.rotation.x = -Math.PI / 2;
  diamondIn.rotation.z = Math.PI / 4;
  diamondIn.position.set(0, 0.076, 19.2);
  diamondIn.receiveShadow = true;
  root.add(diamondIn);

  /* ---------- 入口台阶 ---------- */
  buildFrontSteps(root, mats);

  /* ---------- 喷泉 ---------- */
  const fountain = buildFountain(root, ctx);

  /* ---------- 立面基座前的花坛（左右镜像） ---------- */
  for (const s of [-1, 1]) {
    addFlowerBed(root, mats, {
      x0: s > 0 ? 4.35 : -9.85, x1: s > 0 ? 9.85 : -4.35, z0: 6.95, z1: 8.2,
      seed: 21 + s, flowers: 150, hedge: false, flowerGeo, y: 0.07,
    });
  }

  /* ---------- 两侧花园：草坪花坛、修剪灌木 ---------- */
  const beds = [
    // [z0, z1, flowers, seed]
    [9.3, 13.55, 190, 1],
    [17.35, 21.0, 150, 2],
    [22.0, 27.75, 170, 3],
  ];
  for (const s of [-1, 1]) {
    for (const [z0, z1, flowers, seed] of beds) {
      const x0 = s > 0 ? 8.0 : -13.45;
      const x1 = s > 0 ? 13.45 : -8.0;
      addFlowerBed(root, mats, {
        x0, x1, z0, z1, seed: seed * 7 + (s > 0 ? 3 : 11), flowers, hedge: true, flowerGeo, y: 0.06,
      });
    }
    // 大型球形修剪树（靠建筑一侧，最醒目的两棵）
    addTopiaryTree(root, mats, s * 11.98, 11.25, {
      radius: 1.27, trunkH: 1.82, seed: s > 0 ? 31 : 37, baseY: 0.08,
    });
    // 步道尽端 / 花坛中的锥形与球形灌木
    addTopiaryTree(root, mats, s * 11.3, 19.15, {
      radius: 0.62, height: 2.55, seed: s > 0 ? 43 : 47, cone: true, baseY: 0.08,
    });
    addTopiaryTree(root, mats, s * 10.8, 24.9, {
      radius: 0.98, trunkH: 1.35, seed: s > 0 ? 51 : 53, baseY: 0.08,
    });
    // 花坛角上的小灌木球
    addTopiaryTree(root, mats, s * 8.72, 13.05, {
      radius: 0.52, trunkH: 0.52, seed: s > 0 ? 61 : 63, baseY: 0.08,
    });
    addTopiaryTree(root, mats, s * 8.72, 17.85, {
      radius: 0.5, trunkH: 0.5, seed: s > 0 ? 65 : 67, baseY: 0.08,
    });
    addTopiaryTree(root, mats, s * 12.45, 22.5, {
      radius: 0.54, trunkH: 0.54, seed: s > 0 ? 69 : 71, baseY: 0.08,
    });
    addTopiaryTree(root, mats, s * 8.75, 27.15, {
      radius: 0.55, trunkH: 0.55, seed: s > 0 ? 73 : 75, baseY: 0.08,
    });
  }

  /* ---------- 前庭铺地上的石钵小树 ---------- */
  for (const s of [-1, 1]) {
    addUrn(root, mats, s * 6.55, 0.02, 14.15, { scale: 1.12, radius: 0.42, seed: s > 0 ? 81 : 83 });
    addUrn(root, mats, s * 6.55, 0.02, 24.35, { scale: 1.12, radius: 0.42, seed: s > 0 ? 85 : 87 });
  }

  /* ---------- 两盏复古路灯（分列入口两侧） ---------- */
  createLampPost(ctx, root, -6.55, 9.85);
  createLampPost(ctx, root, 6.55, 9.85);

  /* ---------- 两侧黑铁围栏与小门 ---------- */
  for (const s of [-1, 1]) addFenceSide(root, mats, s);

  /* ---------- 远景绿篱与树列 ---------- */
  addBackdrop(root, mats);

  /* ---------- 后花园：平台、台阶与简洁花坛 ---------- */
  const rear = new THREE.Group();
  rear.name = 'rear-garden';
  root.add(rear);
  // 后平台
  groundPlane(rear, mats.pavers, 15.0, 6.2, 0, 0.04, -9.75, mats.paverUV);
  addStoneBox(rear, mats.paversDark, 15.12, 0.07, 0.22, 0, 0.075, -12.85, { tileW: 2.6, tileH: 2.6 });
  for (const s of [-1, 1]) {
    addStoneBox(rear, mats.paversDark, 0.22, 0.07, 6.2, s * 7.55, 0.075, -9.75, { tileW: 2.6, tileH: 2.6 });
  }
  // 后台阶（4 级）
  const rearRun = 0.42;
  for (let i = 0; i < 5; i++) {
    const topY = (i + 1) * (baseY / 5);
    const zFront = -6.95 - (4 - i) * rearRun;
    addBox(rear, mats.stoneTrim, 4.5, topY, rearRun + 0.03, 0, topY / 2, zFront - rearRun / 2);
    addBox(rear, mats.stoneLight, 4.56, 0.045, 0.07, 0, topY - 0.022, zFront + 0.005);
  }
  addBox(rear, mats.stoneLight, 3.1, 0.05, 0.62, 0, baseY + 0.025, -6.9);
  for (const s of [-1, 1]) {
    const x = s * 2.45;
    addBox(rear, mats.stoneCarved, 0.3, 0.82, 2.05, x, 0.41, -7.92);
    addBox(rear, mats.stoneLight, 0.38, 0.085, 2.15, x, 0.855, -7.92);
    addBox(rear, mats.stoneTrim, 0.56, 1.0, 0.56, x, 0.5, -8.98);
    addBox(rear, mats.stoneLight, 0.66, 0.1, 0.66, x, 1.05, -8.98);
    addUrn(rear, mats, x, 1.1, -8.98, { scale: 0.92, radius: 0.38, seed: s > 0 ? 91 : 93 });
  }
  // 后平台两侧花坛
  for (const s of [-1, 1]) {
    addFlowerBed(rear, mats, {
      x0: s > 0 ? 8.2 : -13.2, x1: s > 0 ? 13.2 : -8.2, z0: -12.7, z1: -8.3,
      seed: 120 + s, flowers: 150, hedge: true, flowerGeo, y: 0.05,
    });
    addTopiaryTree(rear, mats, s * 10.7, -10.6, {
      radius: 0.95, trunkH: 1.3, seed: s > 0 ? 101 : 103, baseY: 0.07,
    });
    addTopiaryTree(rear, mats, s * 8.85, -11.5, {
      radius: 0.56, height: 2.35, seed: s > 0 ? 105 : 107, cone: true, baseY: 0.08,
    });
    addUrn(rear, mats, s * 6.4, 0.08, -12.2, { scale: 0.95, radius: 0.38, seed: s > 0 ? 109 : 111 });
  }

  return { root, fountain };
}
