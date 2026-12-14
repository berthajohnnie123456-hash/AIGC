import * as THREE from 'three';
import { DIM } from './config.js';
import {
  addBox,
  addStoneBox,
  addCylinder,
  addArcSlab,
  gateWallGeometry,
  archRingGeometry,
  bowPoint,
} from './utils.js';
import { straightRailingGeometry, arcRailingGeometry, addRailing } from './iron.js';
import { addUrn, addColumn, addSconce, addRosette } from './props.js';
import { buildRoof } from './roof.js';

const {
  halfW,
  halfD,
  baseY,
  groundTop,
  wallTop,
  W,
  D,
  pavHalfW,
  pavDepth,
  pavFront,
  bowR,
  bowA,
  bowCx,
  bowZc,
  loggiaZ,
  loggiaR,
  loggiaA,
  loggiaCx,
} = DIM;

/* ================================================================== */
/* 通用立面构件                                                         */
/* ================================================================== */

function createPilaster(mats, opts = {}) {
  const { height = 8.6, width = 0.46, depth = 0.15, flutes = 3, base = true, capital = true } = opts;
  const g = new THREE.Group();
  const baseH = base ? 0.27 : 0;
  const capH = capital ? 0.56 : 0;
  const shaftH = height - baseH - capH;
  const cs = baseH + shaftH; // 柱头起点

  // 柱身
  addBox(g, mats.wallSmooth, width, shaftH, depth, 0, baseH + shaftH / 2, depth / 2);
  // 凹槽（以细窄阴缝表现）
  for (let i = 0; i < flutes; i++) {
    const fx = flutes === 1 ? 0 : (-0.5 + i / (flutes - 1)) * width * 0.56;
    addBox(g, mats.stoneCarved, 0.028, shaftH - 0.42, 0.012, fx, baseH + shaftH / 2, depth + 0.004, {
      cast: false,
    });
  }
  if (base) {
    addBox(g, mats.stoneCarved, width + 0.14, 0.12, depth + 0.08, 0, 0.06, (depth + 0.08) / 2);
    addBox(g, mats.stoneTrim, width + 0.07, 0.14, depth + 0.04, 0, 0.19, (depth + 0.04) / 2);
  }
  if (capital) {
    // 颈线
    addBox(g, mats.stoneCarved, width + 0.06, 0.07, depth + 0.05, 0, cs + 0.035, (depth + 0.05) / 2);
    // 卵圆线脚
    addBox(g, mats.stoneLight, width + 0.2, 0.14, depth + 0.12, 0, cs + 0.14, (depth + 0.12) / 2);
    // 两侧卷涡
    for (const s of [-1, 1]) {
      const vol = new THREE.Mesh(new THREE.TorusGeometry(0.108, 0.036, 8, 18), mats.stoneLight);
      vol.position.set(s * (width / 2 + 0.035), cs + 0.28, depth + 0.075);
      vol.castShadow = true;
      g.add(vol);
    }
    // 中心小饰章
    const boss = new THREE.Mesh(new THREE.SphereGeometry(0.06, 12, 8), mats.stoneLight);
    boss.position.set(0, cs + 0.285, depth + 0.085);
    boss.scale.z = 0.45;
    boss.castShadow = true;
    g.add(boss);
    // 柱头顶板
    addBox(g, mats.stoneLight, width + 0.34, 0.16, depth + 0.2, 0, cs + 0.39, (depth + 0.2) / 2);
    addBox(g, mats.stoneTrim, width + 0.4, 0.09, depth + 0.24, 0, cs + 0.515, (depth + 0.24) / 2);
  }
  return g;
}

function placePilaster(parent, group, x, y0, z, rotY = 0) {
  group.position.set(x, y0, z);
  group.rotation.y = rotY;
  parent.add(group);
  return group;
}

/** 建筑四角的交错隅石（同时包裹两个立面） */
function addQuoins(parent, mats, sx, sz, y0 = 1.06, y1 = 9.24, count = 15) {
  const gap = 0.055;
  const bh = (y1 - y0 - gap * (count - 1)) / count;
  for (let i = 0; i < count; i++) {
    const y = y0 + i * (bh + gap) + bh / 2;
    const w = i % 2 === 0 ? 0.68 : 0.46;
    addBox(parent, mats.stoneCarved, w, bh, 0.16, sx * (halfW - w / 2 + 0.04), y, sz * (halfD + 0.075));
    addBox(parent, mats.stoneTrim, 0.16, bh, w, sx * (halfW + 0.075), y, sz * (halfD - w / 2 + 0.04));
  }
}

/** 齿饰：沿 X 或 Z 方向的一排小方齿（InstancedMesh） */
function addDentilLine(parent, mats, { axis, from, to, fixed, y, spacing = 0.37, w = 0.17, h = 0.16, d = 0.22 }) {
  const n = Math.max(2, Math.round((to - from) / spacing) + 1);
  const step = (to - from) / (n - 1);
  const geo = new THREE.BoxGeometry(w, h, d);
  const inst = new THREE.InstancedMesh(geo, mats.stoneTrim, n);
  inst.castShadow = true;
  inst.receiveShadow = true;
  inst.frustumCulled = false;
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  if (axis === 'z') q.setFromEuler(new THREE.Euler(0, Math.PI / 2, 0));
  const s = new THREE.Vector3(1, 1, 1);
  for (let i = 0; i < n; i++) {
    const v = from + i * step;
    const p = axis === 'x' ? new THREE.Vector3(v, y, fixed) : new THREE.Vector3(fixed, y, v);
    m.compose(p, q, s);
    inst.setMatrixAt(i, m);
  }
  inst.instanceMatrix.needsUpdate = true;
  parent.add(inst);
  return inst;
}

function addRing(parent, mats, w, h, border, depth, type, x, y, z, mat, name) {
  const mesh = new THREE.Mesh(archRingGeometry(w, h, border, depth, type), mat || mats.stoneTrim);
  mesh.position.set(x, y, z);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  if (name) mesh.name = name;
  parent.add(mesh);
  return mesh;
}

/* ================================================================== */
/* 基座、墙身与主檐口                                                    */
/* ================================================================== */

function buildShell(root, mats) {
  const g = new THREE.Group();
  g.name = 'shell';
  root.add(g);

  // 基座（略宽于墙身，向前伸出承托中央门廊）
  addBox(g, mats.plinth, W + 0.5, baseY, D + 0.9, 0, baseY / 2, 0.1);
  addBox(g, mats.stoneCarved, W + 0.76, 0.12, D + 1.16, 0, baseY - 0.06, 0.1);
  addBox(g, mats.plinthDark, W + 0.7, 0.1, D + 1.1, 0, 0.05, 0.1);

  // 主体墙身
  addStoneBox(g, mats.wall, W, wallTop - baseY, D, 0, (baseY + wallTop) / 2, 0);

  // 腰线
  addBox(g, mats.stoneTrim, W + 0.28, 0.22, D + 0.28, 0, groundTop, 0);
  addBox(g, mats.stoneLight, W + 0.42, 0.065, D + 0.42, 0, groundTop + 0.13, 0);
  addBox(g, mats.stoneCarved, W + 0.18, 0.08, D + 0.18, 0, groundTop - 0.15, 0);

  // 主檐口：额枋 / 饰带 / 垫线 / 齿饰带 / 叠涩挑檐
  addBox(g, mats.stoneTrim, W + 0.3, 0.46, D + 0.3, 0, 9.78, 0);
  addBox(g, mats.stoneLight, W + 0.56, 0.085, D + 0.56, 0, 10.05, 0);
  addBox(g, mats.stoneShade, W + 0.48, 0.16, D + 0.48, 0, 10.165, 0);
  addDentilLine(g, mats, { axis: 'x', from: -(halfW + 0.2), to: halfW + 0.2, fixed: halfD + 0.25, y: 10.165, spacing: 0.38 });
  addDentilLine(g, mats, { axis: 'x', from: -(halfW + 0.2), to: halfW + 0.2, fixed: -(halfD + 0.25), y: 10.165, spacing: 0.38 });
  addDentilLine(g, mats, { axis: 'z', from: -(halfD + 0.2), to: halfD + 0.2, fixed: halfW + 0.25, y: 10.165, spacing: 0.38 });
  addDentilLine(g, mats, { axis: 'z', from: -(halfD + 0.2), to: halfD + 0.2, fixed: -(halfW + 0.25), y: 10.165, spacing: 0.38 });
  addBox(g, mats.stoneLight, W + 1.1, 0.15, D + 1.1, 0, 10.33, 0);
  addBox(g, mats.stoneTrim, W + 1.34, 0.075, D + 1.34, 0, 10.425, 0);

  // 四角隅石
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) addQuoins(g, mats, sx, sz);

  // 侧后两面的转角壁柱（正面两角是隅石 + 面向前方的壁柱）
  for (const s of [-1, 1]) {
    const p1 = createPilaster(mats, { height: wallTop - baseY, width: 0.44, depth: 0.14 });
    placePilaster(g, p1, s * (halfW + 0.008), baseY, 5.72, (s * Math.PI) / 2);
    const p2 = createPilaster(mats, { height: wallTop - baseY, width: 0.44, depth: 0.14 });
    placePilaster(g, p2, s * (halfW + 0.008), baseY, -0.9, (s * Math.PI) / 2);
  }

  return g;
}

/* ================================================================== */
/* 正立面：中央凸出体、门廊、上窗与阳台                                  */
/* ================================================================== */

function buildCentralFront(root, ctx, factory) {
  const { mats } = ctx;
  const g = new THREE.Group();
  g.name = 'central-pavilion';
  root.add(g);
  const z = pavFront;

  // 底层：带真实拱洞的墙体
  const gate = new THREE.Mesh(
    gateWallGeometry(pavHalfW * 2, groundTop - baseY, 3.2, 3.85, pavDepth),
    mats.wall,
  );
  gate.position.set(0, baseY, halfD);
  gate.castShadow = true;
  gate.receiveShadow = true;
  g.add(gate);

  // 上层：凸出的墙盒
  addStoneBox(g, mats.wall, pavHalfW * 2, wallTop - groundTop, pavDepth, 0, (groundTop + wallTop) / 2, halfD + pavDepth / 2);

  // 底层门扇（退入墙洞 0.32 米）
  const door = factory.createDoorPanel({ width: 3.19, height: 3.84, type: 'round', variant: 2 });
  door.position.set(0, baseY, halfD + 0.006);
  g.add(door);

  // 门廊石券：两层线脚 + 拱心石 + 拱脚
  addRing(g, mats, 3.2, 3.85, 0.26, 0.2, 'round', 0, baseY, z + 0.008, mats.stoneTrim, 'portal-arch');
  addRing(g, mats, 3.2 + 0.52, 3.85 + 0.26, 0.14, 0.1, 'round', 0, baseY, z + 0.004, mats.stoneLight, 'portal-arch-outer');
  addBox(g, mats.stoneLight, 0.36, 0.52, 0.3, 0, baseY + 3.85 - 0.03, z + 0.21);
  addBox(g, mats.stoneCarved, 0.24, 0.3, 0.34, 0, baseY + 3.85 + 0.26, z + 0.16);
  for (const s of [-1, 1]) {
    addBox(g, mats.stoneTrim, 0.34, 0.17, 0.34, s * 1.7, baseY + 2.25, z + 0.14);
    addBox(g, mats.stoneCarved, 0.4, 0.07, 0.38, s * 1.7, baseY + 2.14, z + 0.14);
  }

  // 底层两侧窄窗
  for (const s of [-1, 1]) {
    const w = factory.createWindow({
      width: 0.62,
      height: 2.55,
      type: 'round',
      cols: 1,
      rows: 2,
      variant: s > 0 ? 1 : 2,
      border: 0.09,
      outerBorder: 0.06,
      hood: 'none',
      guard: true,
      guardHeight: 0.62,
      guardRings: false,
    });
    w.position.set(s * 2.82, 1.52, z + 0.006);
    g.add(w);
  }

  // 上层中央大圆拱窗
  const mainWin = factory.createWindow({
    width: 3.1,
    height: 3.42,
    type: 'round',
    cols: 3,
    rows: 3,
    variant: 0,
    border: 0.22,
    outerBorder: 0.12,
    hood: 'none',
  });
  mainWin.position.set(0, 5.78, z + 0.006);
  g.add(mainWin);

  // 上层两侧窄拱窗 + 顶部小饰章
  for (const s of [-1, 1]) {
    const w = factory.createWindow({
      width: 0.74,
      height: 2.78,
      type: 'round',
      cols: 1,
      rows: 2,
      variant: s > 0 ? 2 : 1,
      border: 0.11,
      outerBorder: 0.07,
      hood: 'none',
    });
    w.position.set(s * 2.8, 5.86, z + 0.006);
    g.add(w);
    addRosette(g, mats, s * 2.8, 9.12, z + 0.035, { radius: 0.13 });
  }

  // 巨柱式壁柱
  for (const s of [-1, 1]) {
    const p = createPilaster(mats, { height: wallTop - baseY, width: 0.5, depth: 0.17, flutes: 3 });
    placePilaster(g, p, s * 3.58, baseY, z, 0);
  }

  // 底层窄窗上方的小壁灯
  for (const s of [-1, 1]) addSconce(g, mats, s * 2.82, 4.55, z + 0.012, 0, 0.8);

  // 中央叠涩檐口（局部前凸）
  addBox(g, mats.stoneTrim, 8.04, 0.46, 0.28, 0, 9.78, z + 0.02);
  addBox(g, mats.stoneLight, 8.2, 0.085, 0.34, 0, 10.05, z + 0.06);
  addBox(g, mats.stoneShade, 8.0, 0.16, 0.22, 0, 10.165, z + 0.065);
  addDentilLine(g, mats, { axis: 'x', from: -3.85, to: 3.85, fixed: z + 0.2, y: 10.165, spacing: 0.36 });
  addBox(g, mats.stoneLight, 8.3, 0.15, 0.6, 0, 10.33, z + 0.064);
  addBox(g, mats.stoneTrim, 8.5, 0.075, 0.68, 0, 10.425, z + 0.064);
  // 饰带上的小方饰
  for (let i = 0; i < 9; i++) {
    addBox(g, mats.stoneCarved, 0.2, 0.22, 0.07, -3.6 + i * 0.9, 9.78, z + 0.19);
  }

  // 上层阳台
  const slabY = 5.14;
  addBox(g, mats.stoneTrim, 5.25, 0.24, 1.16, 0, slabY, 7.42);
  addBox(g, mats.stoneCarved, 5.05, 0.12, 1.04, 0, slabY - 0.16, 7.4);
  addBox(g, mats.stoneLight, 5.36, 0.075, 0.15, 0, 5.255, 7.985);
  for (const s of [-1, 1]) {
    addBox(g, mats.stoneLight, 0.15, 0.075, 1.16, s * 2.63, 5.255, 7.42);
    // 牛腿
    for (const x of [-2.05, -0.68, 0.68, 2.05]) {
      addBox(g, mats.stoneCarved, 0.22, 0.46, 0.5, x, slabY - 0.36, 7.38);
      addBox(g, mats.stoneLight, 0.16, 0.16, 0.64, x, slabY - 0.2, 7.46);
      const scroll = new THREE.Mesh(new THREE.TorusGeometry(0.12, 0.045, 8, 16), mats.stoneCarved);
      scroll.position.set(x, slabY - 0.5, 7.66);
      scroll.castShadow = true;
      g.add(scroll);
    }
  }
  const frontRail = straightRailingGeometry(5.18, 1.04, {
    barSpacing: 0.16,
    finials: true,
    rings: true,
    medallion: true,
  });
  addRailing(g, frontRail, mats.iron, 0, 5.255, 7.965, 0, 'balcony-front-rail');
  const sideRail = straightRailingGeometry(1.04, 1.04, {
    barSpacing: 0.16,
    finials: true,
    rings: true,
    medallion: false,
  });
  for (const s of [-1, 1]) {
    addRailing(g, sideRail, mats.iron, s * 2.58, 5.255, 7.43, Math.PI / 2, 'balcony-side-rail');
  }
  addBox(g, mats.stoneTrim, 5.86, 0.22, 0.14, 0, 5.15, z + 0.07);
  addBox(g, mats.stoneLight, 6.0, 0.065, 0.2, 0, 5.27, z + 0.09);

  return g;
}

/* ================================================================== */
/* 正立面：两侧弧形凸窗                                                  */
/* ================================================================== */

function buildBow(root, ctx, factory, sign) {
  const { mats } = ctx;
  const g = new THREE.Group();
  g.name = `bow-${sign > 0 ? 'right' : 'left'}`;
  root.add(g);
  const cx = sign * bowCx;
  const R = bowR;
  const A = bowA;
  const zc = bowZc;

  // 弧形基座与压顶
  addArcSlab(g, mats.plinth, {
    cx, cz: zc, rIn: R - 0.36, rOut: R + 0.04, halfAngle: A, yTop: baseY, thickness: baseY, segments: 44,
  });
  addArcSlab(g, mats.stoneCarved, {
    cx, cz: zc, rIn: R - 0.05, rOut: R + 0.1, halfAngle: A + 0.006, yTop: baseY + 0.055, thickness: 0.07, segments: 44,
  });

  // 弧面墙体
  const wallH = wallTop - baseY;
  const wall = new THREE.Mesh(new THREE.CylinderGeometry(R, R, wallH, 56, 1, true, -A, A), mats.wallSmooth);
  wall.position.set(cx, baseY + wallH / 2, zc);
  wall.castShadow = true;
  wall.receiveShadow = true;
  wall.name = 'bow-wall';
  g.add(wall);

  // 弧面与平墙相接处的竖向壁柱
  for (const s of [-1, 1]) {
    const ex = cx + s * R * Math.sin(A);
    const p = createPilaster(mats, { height: wallTop - baseY, width: 0.3, depth: 0.12, flutes: 2 });
    placePilaster(g, p, ex, baseY, halfD, 0);
  }

  const addBowWindow = (a, yBase, opts) => {
    const win = factory.createWindow(opts);
    const [px, pz] = bowPoint(cx, zc, R + 0.006, a);
    win.position.set(px, yBase, pz);
    win.rotation.y = a;
    g.add(win);
    return win;
  };

  const angleSide = 0.36;
  const variants = sign > 0 ? [0, 1, 2] : [1, 2, 0];

  // 底层三窗
  addBowWindow(0, 1.52, {
    width: 1.55, height: 2.8, type: 'round', cols: 2, rows: 2, variant: variants[0],
    border: 0.12, outerBorder: 0.07, hood: 'none',
  });
  addBowWindow(-angleSide, 1.52, {
    width: 0.88, height: 2.45, type: 'round', cols: 1, rows: 2, variant: variants[1],
    border: 0.11, outerBorder: 0.065, hood: 'none',
  });
  addBowWindow(angleSide, 1.52, {
    width: 0.88, height: 2.45, type: 'round', cols: 1, rows: 2, variant: variants[2],
    border: 0.11, outerBorder: 0.065, hood: 'none',
  });

  // 上层三窗：中央弧形山花
  addBowWindow(0, 5.84, {
    width: 1.5, height: 2.95, type: 'round', cols: 2, rows: 2, variant: variants[1],
    border: 0.12, outerBorder: 0.08, hood: 'segmental',
  });
  addBowWindow(-angleSide, 5.84, {
    width: 0.86, height: 2.58, type: 'round', cols: 1, rows: 2, variant: variants[2],
    border: 0.11, outerBorder: 0.07, hood: 'none',
  });
  addBowWindow(angleSide, 5.84, {
    width: 0.86, height: 2.58, type: 'round', cols: 1, rows: 2, variant: variants[0],
    border: 0.11, outerBorder: 0.07, hood: 'none',
  });

  // 底层窗台线脚 + 半高护窗铁栏
  addArcSlab(g, mats.stoneTrim, {
    cx, cz: zc, rIn: R - 0.04, rOut: R + 0.22, halfAngle: A, yTop: 1.6, thickness: 0.12, segments: 44,
  });
  const guard = arcRailingGeometry(R + 0.17, A - 0.045, 0.72, {
    barSpacing: 0.18, finials: true, rings: false, tube: 0.021,
  });
  addRailing(g, guard, mats.iron, cx, 1.6, zc, 0, 'bow-ground-guard');

  // 上层弧形阳台板 + 线脚
  addArcSlab(g, mats.stoneCarved, {
    cx, cz: zc, rIn: R - 0.04, rOut: R + 0.24, halfAngle: A + 0.004, yTop: 5.08, thickness: 0.09, segments: 44,
  });
  addArcSlab(g, mats.stoneTrim, {
    cx, cz: zc, rIn: R - 0.22, rOut: R + 0.98, halfAngle: A + 0.018, yTop: 5.26, thickness: 0.23, segments: 48,
  });
  addArcSlab(g, mats.stoneLight, {
    cx, cz: zc, rIn: R + 0.88, rOut: R + 0.985, halfAngle: A + 0.018, yTop: 5.265, thickness: 0.085, segments: 48,
  });

  // 阳台牛腿
  for (const a of [-0.5, -0.26, 0, 0.26, 0.5]) {
    const [px, pz] = bowPoint(cx, zc, R + 0.42, a);
    addBox(g, mats.stoneCarved, 0.22, 0.46, 0.42, px, 4.86, pz, { ry: a });
    const [px2, pz2] = bowPoint(cx, zc, R + 0.66, a);
    addBox(g, mats.stoneLight, 0.17, 0.15, 0.2, px2, 4.98, pz2, { ry: a });
  }

  // 上层弧形铁艺栏杆（带中央圆形饰章）
  const rail = arcRailingGeometry(R + 0.88, A - 0.012, 1.03, {
    barSpacing: 0.16, finials: true, rings: true, medallion: true, tube: 0.03,
  });
  addRailing(g, rail, mats.iron, cx, 5.26, zc, 0, 'bow-balcony-rail');

  // 弧形凸窗顶部的叠层檐口
  addArcSlab(g, mats.stoneTrim, {
    cx, cz: zc, rIn: R - 0.2, rOut: R + 0.14, halfAngle: A, yTop: 9.82, thickness: 0.27, segments: 48,
  });
  addArcSlab(g, mats.stoneLight, {
    cx, cz: zc, rIn: R - 0.2, rOut: R + 0.32, halfAngle: A + 0.005, yTop: 10.37, thickness: 0.15, segments: 48,
  });
  addArcSlab(g, mats.stoneTrim, {
    cx, cz: zc, rIn: R - 0.25, rOut: R + 0.4, halfAngle: A + 0.015, yTop: 10.465, thickness: 0.09, segments: 48,
  });

  return g;
}

/* ================================================================== */
/* 正立面：两处转角、壁柱与壁灯                                           */
/* ================================================================== */

function buildFrontCorners(root, mats) {
  const g = new THREE.Group();
  g.name = 'front-corners';
  root.add(g);
  for (const s of [-1, 1]) {
    // 近转角处的巨型壁柱
    const p = createPilaster(mats, { height: wallTop - baseY, width: 0.44, depth: 0.14 });
    placePilaster(g, p, s * 10.3, baseY, halfD, 0);
    // 外侧壁灯
    addSconce(g, mats, s * 9.9, 3.4, halfD + 0.012, 0, 0.95);
  }
  return g;
}

/* ================================================================== */
/* 右侧：两层半圆敞廊                                                    */
/* ================================================================== */

function buildLoggia(root, ctx, factory) {
  const { mats } = ctx;
  const g = new THREE.Group();
  g.name = 'side-loggia';
  root.add(g);
  const R = loggiaR;
  const A = loggiaA;
  const cx = loggiaCx;
  const zc = loggiaZ;
  const rotY = Math.PI / 2; // 弧朝 +X
  const arc = (mat, opts) => addArcSlab(g, mat, { cx, cz: zc, halfAngle: A, rotY, segments: 40, ...opts });

  // 弧形基座
  arc(mats.plinth, { rIn: R - 0.36, rOut: R + 0.04, yTop: baseY, thickness: baseY });
  arc(mats.stoneCarved, { rIn: R - 0.05, rOut: R + 0.09, halfAngle: A + 0.006, yTop: baseY + 0.055, thickness: 0.065 });

  // 楼板、顶板
  arc(mats.stoneCarved, { rIn: R - 0.04, rOut: R + 0.24, halfAngle: A + 0.004, yTop: 5.08, thickness: 0.09 });
  arc(mats.stoneTrim, { rIn: R - 0.36, rOut: R + 0.1, yTop: 5.26, thickness: 0.24, halfAngle: A + 0.018 });
  arc(mats.stoneLight, { rIn: R + 0.02, rOut: R + 0.115, yTop: 5.265, thickness: 0.085, halfAngle: A + 0.018 });
  arc(mats.stoneTrim, { rIn: R - 0.36, rOut: R + 0.09, yTop: 9.55, thickness: 0.34, halfAngle: A + 0.01 });

  // 圆柱：下层 4 根，上层 4 根
  const colAngles = [-0.465, -0.155, 0.155, 0.465];
  for (const a of colAngles) {
    const px = cx + (R - 0.16) * Math.cos(a);
    const pz = zc + (R - 0.16) * Math.sin(a);
    addColumn(g, mats, px, pz, baseY, 5.02, { radius: 0.175 });
    addColumn(g, mats, px, pz, 5.26, 9.22, { radius: 0.175 });
  }

  // 上层两段弧形铁艺栏板，中央留出观景开口
  const segHalf = (A - 0.15) / 2;
  for (const s of [-1, 1]) {
    const ac = s * (0.15 + segHalf);
    const rail = arcRailingGeometry(R + 0.02, segHalf, 1.0, {
      barSpacing: 0.17, finials: true, rings: true, medallion: false, tube: 0.028,
    });
    addRailing(g, rail, mats.iron, cx, 5.26, zc, Math.PI / 2 - ac, 'loggia-rail');
  }

  // 后墙（主体右立面）上的门窗：朝 +X
  const addSideOpening = (zPos, yBase, opts, ringOpts) => {
    const win = factory.createWindow(opts);
    win.position.set(halfW + 0.006, yBase, zPos);
    win.rotation.y = Math.PI / 2;
    g.add(win);
    if (ringOpts) {
      addRing(g, mats, ringOpts.w, ringOpts.h, ringOpts.b, 0.14, 'round', halfW + 0.008, yBase, zPos, mats.stoneLight)
        .rotation.y = Math.PI / 2;
    }
    return win;
  };

  // 下层门扇 + 圆拱石套
  const door = factory.createDoorPanel({ width: 1.78, height: 3.0, type: 'round', variant: 2 });
  door.position.set(halfW + 0.006, 1.04, zc);
  door.rotation.y = Math.PI / 2;
  g.add(door);
  addRing(g, mats, 1.78, 3.0, 0.16, 0.15, 'round', halfW + 0.008, 1.04, zc, mats.stoneLight).rotation.y = Math.PI / 2;
  addBox(g, mats.stoneTrim, 0.26, 0.12, 2.1, halfW + 0.12, 1.02, zc);
  // 上层大圆拱窗
  addSideOpening(
    zc,
    5.76,
    {
      width: 1.72, height: 2.78, type: 'round', cols: 2, rows: 3, variant: 1,
      border: 0.15, outerBorder: 0.09, hood: 'flat',
    },
    { w: 1.72, h: 2.78, b: 0.28 },
  );

  // 敞廊内的壁灯
  for (const s of [-1, 1]) {
    addSconce(g, mats, halfW + 0.012, 3.05, zc + s * 1.42, Math.PI / 2, 0.9);
  }

  // 上层吊灯
  const chX = cx + (R - 0.85);
  const chZ = zc;
  const ch = new THREE.Group();
  ch.name = 'loggia-chandelier';
  ch.position.set(chX, 0, chZ);
  g.add(ch);
  addCylinder(ch, mats.iron, 0.022, 0.022, 0.92, 0, 8.78, 0, { segments: 8 });
  const ring1 = new THREE.Mesh(new THREE.TorusGeometry(0.48, 0.035, 8, 32), mats.iron);
  ring1.rotation.x = Math.PI / 2;
  ring1.position.y = 8.42;
  ring1.castShadow = true;
  ch.add(ring1);
  const ring2 = new THREE.Mesh(new THREE.TorusGeometry(0.3, 0.025, 8, 28), mats.iron);
  ring2.rotation.x = Math.PI / 2;
  ring2.position.y = 8.72;
  ring2.castShadow = true;
  ch.add(ring2);
  for (const s of [-1, 1]) {
    const rod = new THREE.Mesh(
      new THREE.CylinderGeometry(0.014, 0.014, 0.57, 6),
      mats.iron,
    );
    rod.position.set(s * 0.24, 8.71, 0);
    rod.rotation.z = s * 1.3;
    ch.add(rod);
  }
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    const x = Math.cos(a) * 0.48;
    const z = Math.sin(a) * 0.48;
    addCylinder(ch, mats.iron, 0.035, 0.055, 0.055, x, 8.48, z, { segments: 10 });
    addCylinder(ch, mats.brass, 0.022, 0.03, 0.14, x, 8.58, z, { segments: 8 });
    const b = new THREE.Mesh(new THREE.SphereGeometry(0.058, 12, 8), mats.bulb);
    b.position.set(x, 8.71, z);
    b.scale.y = 1.35;
    ch.add(b);
  }
  const boss = new THREE.Mesh(new THREE.SphereGeometry(0.07, 12, 8), mats.iron);
  boss.position.y = 8.42;
  ch.add(boss);

  // 敞廊地面两侧的石钵小树
  for (const s of [-1, 1]) {
    const px = cx + (R - 1.02) * Math.cos(0.42);
    const pz = zc + s * (R - 1.02) * Math.sin(0.42);
    addUrn(g, mats, px, baseY, pz, { scale: 0.72, radius: 0.3, seed: 41 + s });
  }

  return g;
}

/* ================================================================== */
/* 左右侧立面                                                           */
/* ================================================================== */

function buildSides(root, ctx, factory) {
  const { mats } = ctx;
  const g = new THREE.Group();
  g.name = 'side-elevations';
  root.add(g);

  const sideZ = [3.75, 0.28];
  const variants = [0, 1, 2];

  // 巨型壁柱（两侧相同位置）
  for (const s of [-1, 1]) {
    for (const pz of [1.98, -1.14]) {
      const p = createPilaster(mats, { height: wallTop - baseY, width: 0.44, depth: 0.15, flutes: 3 });
      placePilaster(g, p, s * (halfW + 0.006), baseY, pz, (s * Math.PI) / 2);
    }
  }

  // 右侧（+X）：前两间平窗 + 后段圆廊
  for (const s of [-1, 1]) {
    for (let i = 0; i < sideZ.length; i++) {
      const pz = sideZ[i];
      const zPos = s > 0 ? pz : pz; // 两侧同样的开间位置
      // 只给右侧和左侧都放平窗；右侧后段由圆廊处理
      // 底层平窗
      const gw = factory.createWindow({
        width: 1.1, height: 2.65, type: 'flat', cols: 2, rows: 2,
        variant: variants[(i + (s > 0 ? 0 : 1)) % 3],
        border: 0.12, outerBorder: 0.08, hood: i === 0 ? 'flat' : 'none',
        guard: true, guardHeight: 0.7, guardRings: false,
      });
      gw.position.set(s * (halfW + 0.006), 1.52, zPos);
      gw.rotation.y = (s * Math.PI) / 2;
      g.add(gw);
      // 上层平窗（三角 / 弧形山花交替）
      const uw = factory.createWindow({
        width: 1.14, height: 2.76, type: 'flat', cols: 2, rows: 2,
        variant: variants[(i + (s > 0 ? 1 : 2)) % 3],
        border: 0.12, outerBorder: 0.085, hood: i === 0 ? 'triangle' : 'segmental',
        guard: true, guardHeight: 0.82, guardRings: true,
      });
      uw.position.set(s * (halfW + 0.006), 5.84, zPos);
      uw.rotation.y = (s * Math.PI) / 2;
      g.add(uw);
    }
  }

  // 左侧（-X）后段第三间：平窗 + 铁艺小阳台
  {
    const pz = loggiaZ;
    const gw = factory.createWindow({
      width: 1.1, height: 2.7, type: 'round', cols: 2, rows: 2, variant: 2,
      border: 0.13, outerBorder: 0.085, hood: 'none',
      guard: true, guardHeight: 0.72, guardRings: true,
    });
    gw.position.set(-(halfW + 0.006), 1.52, pz);
    gw.rotation.y = -Math.PI / 2;
    g.add(gw);
    const uw = factory.createWindow({
      width: 1.16, height: 2.78, type: 'round', cols: 2, rows: 2, variant: 0,
      border: 0.13, outerBorder: 0.085, hood: 'segmental',
    });
    uw.position.set(-(halfW + 0.006), 5.84, pz);
    uw.rotation.y = -Math.PI / 2;
    g.add(uw);
    // 外挑铁艺小阳台
    addBox(g, mats.stoneTrim, 0.95, 0.2, 1.85, -(halfW + 0.48), 5.14, pz);
    addBox(g, mats.stoneCarved, 0.8, 0.1, 1.65, -(halfW + 0.44), 4.99, pz);
    const rail = straightRailingGeometry(1.9, 1.0, {
      barSpacing: 0.16, finials: true, rings: true, medallion: true, tube: 0.03,
    });
    addRailing(g, rail, mats.iron, -(halfW + 0.95), 5.24, pz, Math.PI / 2, 'left-side-balcony-rail');
    for (const dz of [-0.75, 0, 0.75]) {
      addBox(g, mats.stoneCarved, 0.44, 0.42, 0.2, -(halfW + 0.25), 4.84, pz + dz);
    }
  }

  // 右侧后段圆廊
  buildLoggia(root, ctx, factory);

  return g;
}

/* ================================================================== */
/* 后立面                                                              */
/* ================================================================== */

function buildRear(root, ctx, factory) {
  const { mats } = ctx;
  const g = new THREE.Group();
  g.name = 'rear-elevation';
  root.add(g);
  const zProj = halfD + 0.28; // 后凸出体后表面到 z 轴的距离
  const zFace = -zProj;

  // 后中央凸出体
  addStoneBox(g, mats.wall, pavHalfW * 2, wallTop - baseY, 0.28, 0, (baseY + wallTop) / 2, -(halfD + 0.14));

  // 中央门扇与石套
  const door = factory.createDoorPanel({ width: 2.88, height: 3.55, type: 'round', variant: 2 });
  door.position.set(0, 1.05, zFace - 0.006);
  door.rotation.y = Math.PI;
  g.add(door);
  addRing(g, mats, 2.88, 3.55, 0.17, 0.16, 'round', 0, 1.05, zFace - 0.008, mats.stoneLight).rotation.y = Math.PI;
  addRing(g, mats, 2.88 + 0.34, 3.55 + 0.17, 0.09, 0.08, 'round', 0, 1.05, zFace - 0.004, mats.stoneTrim).rotation.y = Math.PI;
  addBox(g, mats.stoneLight, 0.3, 0.44, 0.26, 0, 1.05 + 3.55 - 0.02, zFace - 0.17);
  addBox(g, mats.stoneTrim, 2.1, 0.14, 0.7, 0, 1.0, zFace - 0.22);

  // 中央上层大窗
  const mainWin = factory.createWindow({
    width: 2.9, height: 3.15, type: 'round', cols: 3, rows: 3, variant: 0,
    border: 0.2, outerBorder: 0.11, hood: 'none',
  });
  mainWin.position.set(0, 5.8, zFace - 0.006);
  mainWin.rotation.y = Math.PI;
  g.add(mainWin);

  // 中央两侧窄窗
  for (const s of [-1, 1]) {
    const gw = factory.createWindow({
      width: 0.66, height: 2.58, type: 'round', cols: 1, rows: 2, variant: s > 0 ? 1 : 2,
      border: 0.09, outerBorder: 0.06, hood: 'none', guard: true, guardHeight: 0.62, guardRings: false,
    });
    gw.position.set(s * 2.84, 1.55, zFace - 0.006);
    gw.rotation.y = Math.PI;
    g.add(gw);
    const uw = factory.createWindow({
      width: 0.72, height: 2.72, type: 'round', cols: 1, rows: 2, variant: s > 0 ? 2 : 0,
      border: 0.1, outerBorder: 0.07, hood: 'none',
    });
    uw.position.set(s * 2.84, 5.86, zFace - 0.006);
    uw.rotation.y = Math.PI;
    g.add(uw);
    addRosette(g, mats, s * 2.84, 9.02, zFace - 0.035, { radius: 0.12 });
  }

  // 后凸出体壁柱
  for (const s of [-1, 1]) {
    const p = createPilaster(mats, { height: wallTop - baseY, width: 0.46, depth: 0.15 });
    placePilaster(g, p, s * 3.58, baseY, zFace, Math.PI);
  }

  // 后中央铁艺阳台
  addBox(g, mats.stoneTrim, 4.5, 0.22, 0.98, 0, 5.14, -halfD - 0.66);
  addBox(g, mats.stoneCarved, 4.3, 0.1, 0.88, 0, 4.99, -halfD - 0.64);
  const rail = straightRailingGeometry(4.42, 1.02, {
    barSpacing: 0.16, finials: true, rings: true, medallion: true,
  });
  addRailing(g, rail, mats.iron, 0, 5.25, -halfD - 1.12, 0, 'rear-balcony-rail');
  for (const x of [-1.7, -0.56, 0.56, 1.7]) {
    addBox(g, mats.stoneCarved, 0.2, 0.42, 0.44, x, 4.84, -halfD - 0.62);
  }

  // 两翼窗（每侧 2 开间 × 2 层）
  const wingX = [-8.65, -5.65, 5.65, 8.65];
  for (let i = 0; i < wingX.length; i++) {
    const x = wingX[i];
    const outer = Math.abs(x) > 7;
    const gw = factory.createWindow({
      width: 1.05, height: 2.66, type: 'flat', cols: 2, rows: 2, variant: variantsFor(i),
      border: 0.12, outerBorder: 0.08, hood: 'none', guard: true, guardHeight: 0.68, guardRings: false,
    });
    gw.position.set(x, 1.52, -halfD - 0.006);
    gw.rotation.y = Math.PI;
    g.add(gw);
    const uw = factory.createWindow({
      width: 1.08, height: 2.76, type: 'flat', cols: 2, rows: 2, variant: variantsFor(i + 1),
      border: 0.12, outerBorder: 0.085, hood: outer ? 'triangle' : 'segmental',
      guard: true, guardHeight: 0.82, guardRings: true,
    });
    uw.position.set(x, 5.84, -halfD - 0.006);
    uw.rotation.y = Math.PI;
    g.add(uw);
  }

  // 后门两侧壁灯
  for (const s of [-1, 1]) addSconce(g, mats, s * 2.02, 3.72, zFace - 0.012, Math.PI, 0.9);

  return g;
}

function variantsFor(i) {
  return [0, 2, 1, 0, 2][i % 5];
}

/* ================================================================== */
/* 总装                                                                */
/* ================================================================== */

export function buildVilla(scene, ctx) {
  const { mats } = ctx;
  const root = new THREE.Group();
  root.name = 'villa';
  scene.add(root);

  buildShell(root, mats);
  buildCentralFront(root, ctx, ctx.windowFactory);
  buildBow(root, ctx, ctx.windowFactory, -1);
  buildBow(root, ctx, ctx.windowFactory, 1);
  buildFrontCorners(root, mats);
  buildSides(root, ctx, ctx.windowFactory);
  buildRear(root, ctx, ctx.windowFactory);
  buildRoof(root, ctx, ctx.windowFactory);

  return root;
}
