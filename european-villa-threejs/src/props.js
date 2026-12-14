import * as THREE from 'three';
import { addBox, addCylinder, addSphere, setShadowRecursive } from './utils.js';

/** 带轻微不规则起伏的球形灌木几何体（避免完美球体的塑料感） */
export function makeFoliageGeometry(radius = 1, detail = 3, seed = 1, amp = 0.075) {
  const geo = new THREE.IcosahedronGeometry(radius, detail);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const n =
      1 +
      amp * Math.sin(x * 4.1 / radius + seed) * Math.cos(y * 3.7 / radius + seed * 1.3) +
      amp * 0.7 * Math.sin(z * 5.3 / radius + seed * 2.1) * Math.cos(x * 2.9 / radius + seed);
    pos.setXYZ(i, x * n, y * n, z * n);
  }
  geo.computeVertexNormals();
  return geo;
}

/** 石质花钵 + 球形/锥形修剪灌木。y 为花钵底面高度 */
export function addUrn(parent, mats, x, y, z, opts = {}) {
  const { scale = 1, plant = true, leafMat = mats.leafMid, seed = 1, cone = false, radius = 0.36 } = opts;
  const g = new THREE.Group();
  g.position.set(x, y, z);
  g.scale.setScalar(scale);

  const profile = [
    [0.0, 0.0],
    [0.3, 0.0],
    [0.34, 0.05],
    [0.24, 0.11],
    [0.19, 0.28],
    [0.25, 0.36],
    [0.4, 0.46],
    [0.45, 0.57],
    [0.42, 0.62],
    [0.34, 0.57],
    [0.32, 0.5],
  ].map(([px, py]) => new THREE.Vector2(px, py));
  const urnGeo = new THREE.LatheGeometry(profile, 24);
  const urn = new THREE.Mesh(urnGeo, mats.stoneTrim);
  urn.castShadow = true;
  urn.receiveShadow = true;
  g.add(urn);
  // 钵口一圈线脚
  const rim = new THREE.Mesh(new THREE.TorusGeometry(0.44, 0.035, 8, 26), mats.stoneLight);
  rim.rotation.x = Math.PI / 2;
  rim.position.y = 0.6;
  rim.castShadow = true;
  g.add(rim);
  // 盆土
  const dirt = new THREE.Mesh(new THREE.CircleGeometry(0.34, 20), mats.soil);
  dirt.rotation.x = -Math.PI / 2;
  dirt.position.y = 0.575;
  g.add(dirt);

  if (plant) {
    // 主干
    addCylinder(g, mats.trunk, 0.045, 0.06, 0.55, 0, 0.82, 0, { segments: 8 });
    if (cone) {
      const geo = new THREE.ConeGeometry(radius * 0.85, radius * 2.1, 14, 5);
      const pos = geo.attributes.position;
      for (let i = 0; i < pos.count; i++) {
        const n = 1 + 0.06 * Math.sin(pos.getY(i) * 9 + seed) + 0.04 * Math.sin(pos.getX(i) * 13 + seed);
        pos.setXYZ(i, pos.getX(i) * n, pos.getY(i), pos.getZ(i) * n);
      }
      geo.computeVertexNormals();
      const coneMesh = new THREE.Mesh(geo, leafMat);
      coneMesh.position.y = 1.55;
      coneMesh.castShadow = true;
      g.add(coneMesh);
    } else {
      const geo = makeFoliageGeometry(radius, 2, seed, 0.07);
      const ball = new THREE.Mesh(geo, leafMat);
      ball.position.y = 1.42;
      ball.castShadow = true;
      ball.receiveShadow = true;
      g.add(ball);
      // 一点亮色小芽
      const tip = new THREE.Mesh(makeFoliageGeometry(radius * 0.45, 1, seed + 3, 0.06), mats.leafLight);
      tip.position.set(radius * 0.25, 1.42 + radius * 0.72, radius * 0.12);
      tip.castShadow = true;
      g.add(tip);
    }
  }

  setShadowRecursive(g);
  parent.add(g);
  return g;
}

/** 古典圆柱：带方形柱础、圆柱柱身与叠层柱头。y0 为柱础底面 */
export function addColumn(parent, mats, x, z, y0, y1, opts = {}) {
  const { radius = 0.17 } = opts;
  const g = new THREE.Group();
  g.position.set(x, y0, z);
  const h = y1 - y0;
  const baseH = 0.24;
  const capH = 0.42;
  const shaftH = h - baseH - capH;

  // 方形柱础
  addBox(g, mats.stoneCarved, radius * 3.1, 0.11, radius * 3.1, 0, 0.055, 0);
  addBox(g, mats.stoneTrim, radius * 2.75, 0.07, radius * 2.75, 0, 0.145, 0);
  // 圆础
  addCylinder(g, mats.stoneLight, radius * 1.28, radius * 1.48, 0.1, 0, baseH - 0.035, 0, { segments: 24 });
  // 柱身（略微收分）
  const shaft = addCylinder(g, mats.stoneLight, radius * 0.9, radius, shaftH, 0, baseH + shaftH / 2, 0, {
    segments: 24,
  });
  shaft.name = 'column-shaft';
  // 柱头
  const cy = baseH + shaftH;
  addCylinder(g, mats.stoneTrim, radius * 1.04, radius * 0.92, 0.08, 0, cy + 0.04, 0, { segments: 24 });
  addCylinder(g, mats.stoneLight, radius * 1.48, radius * 1.03, 0.17, 0, cy + 0.165, 0, { segments: 24 });
  addBox(g, mats.stoneLight, radius * 3.15, 0.11, radius * 3.15, 0, y1 - y0 - 0.055, 0);
  // 四面小卷涡
  for (let k = 0; k < 4; k++) {
    const a = (k * Math.PI) / 2;
    const rr = radius * 1.34;
    const vx = Math.sin(a) * rr;
    const vz = Math.cos(a) * rr;
    const vol = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.24, radius * 0.24, 0.08, 12), mats.stoneCarved);
    vol.rotation.z = Math.PI / 2;
    vol.rotation.y = a;
    vol.position.set(vx, cy + 0.19, vz);
    vol.castShadow = true;
    g.add(vol);
  }

  setShadowRecursive(g);
  parent.add(g);
  return g;
}

/** 壁灯（局部朝 +Z，原点为贴墙点，y 为灯中心） */
export function addSconce(parent, mats, x, y, z, rotY = 0, scale = 1) {
  const g = new THREE.Group();
  g.position.set(x, y, z);
  g.rotation.y = rotY;
  g.scale.setScalar(scale);
  // 背板与卷臂
  addBox(g, mats.iron, 0.16, 0.36, 0.045, 0, 0, 0.025);
  addBox(g, mats.stoneCarved, 0.2, 0.06, 0.05, 0, 0.2, 0.025);
  addBox(g, mats.stoneCarved, 0.2, 0.06, 0.05, 0, -0.2, 0.025);
  addBox(g, mats.iron, 0.055, 0.055, 0.24, 0, 0.03, 0.16);
  addCylinder(g, mats.iron, 0.075, 0.06, 0.05, 0, 0.085, 0.27, { segments: 12 });
  addCylinder(g, mats.iron, 0.055, 0.07, 0.085, 0, 0.145, 0.27, { segments: 12 });
  // 磨砂灯罩
  const globe = new THREE.Mesh(new THREE.SphereGeometry(0.095, 16, 12), mats.sconceGlow);
  globe.position.set(0, 0.25, 0.27);
  globe.scale.set(1, 1.25, 1);
  globe.castShadow = false;
  g.add(globe);
  // 小顶盖
  const cap = new THREE.Mesh(new THREE.ConeGeometry(0.075, 0.06, 12), mats.iron);
  cap.position.set(0, 0.385, 0.27);
  g.add(cap);
  // 装饰卷
  const scroll = new THREE.Mesh(new THREE.TorusGeometry(0.06, 0.018, 6, 14, Math.PI * 1.5), mats.iron);
  scroll.position.set(0, -0.07, 0.2);
  scroll.rotation.y = Math.PI / 2;
  g.add(scroll);

  parent.add(g);
  return g;
}

/** 墙面圆形饰章 / 圆窗套（局部朝 +Z） */
export function addRosette(parent, mats, x, y, z, opts = {}) {
  const { radius = 0.14, rotY = 0, mat = mats.stoneLight } = opts;
  const g = new THREE.Group();
  g.position.set(x, y, z);
  g.rotation.y = rotY;
  const ring = new THREE.Mesh(new THREE.TorusGeometry(radius, radius * 0.26, 8, 22), mat);
  ring.castShadow = true;
  g.add(ring);
  const boss = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.55, 14, 10), mat);
  boss.scale.z = 0.42;
  boss.position.z = 0.02;
  boss.castShadow = true;
  g.add(boss);
  parent.add(g);
  return g;
}
