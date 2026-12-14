import * as THREE from 'three';
import {
  mergeAll,
  boxGeometry,
  torusGeometry,
  coneGeometry,
} from './utils.js';

class ArcCurve extends THREE.Curve {
  constructor(radius, y, halfAngle) {
    super();
    this.radius = radius;
    this.y = y;
    this.halfAngle = halfAngle;
  }
  getPoint(t, target = new THREE.Vector3()) {
    const a = -this.halfAngle + 2 * this.halfAngle * t;
    return target.set(this.radius * Math.sin(a), this.y, this.radius * Math.cos(a));
  }
}

/** 直线铁艺栏杆（局部沿 X 展开，正面朝 +Z，底边 y=0） */
export function straightRailingGeometry(length, height, opts = {}) {
  const {
    barSpacing = 0.165,
    finials = true,
    rings = true,
    medallion = false,
    ringScale = 1,
    tube = 0.03,
  } = opts;
  const geos = [];
  const half = length / 2;
  const topY = height - tube;
  const topT = tube * 2.0;
  const botY = 0.07;

  geos.push(boxGeometry(length, topT, topT * 1.05, 0, topY, 0));
  geos.push(boxGeometry(length, tube * 1.7, tube * 1.7, 0, botY, 0));
  // 上横档下方的一道细饰条
  geos.push(boxGeometry(length, tube * 1.1, tube * 1.1, 0, height * 0.88, 0));

  const n = Math.max(2, Math.round(length / barSpacing));
  const step = length / n;

  for (let i = 1; i < n; i++) {
    const x = -half + i * step;
    geos.push(boxGeometry(tube * 0.92, height - 0.1, tube * 0.92, x, (height - 0.1) / 2 + 0.04, 0));
    if (finials) geos.push(coneGeometry(tube * 1.65, tube * 5.2, 4, x, height + tube * 1.6, 0, Math.PI / 4));
  }
  // 两端立柱略微加粗，并带矛尖
  for (const x of [-half + 0.025, half - 0.025]) {
    geos.push(boxGeometry(tube * 1.6, height + 0.02, tube * 1.6, x, height / 2, 0));
    if (finials) geos.push(coneGeometry(tube * 2.2, tube * 6.8, 4, x, height + tube * 3.2, 0, Math.PI / 4));
  }

  if (rings) {
    const r = Math.min(step * 0.42, 0.092) * ringScale;
    const ry = height * 0.69;
    for (let i = 0; i < n; i++) {
      const x = -half + (i + 0.5) * step;
      if (medallion && Math.abs(x) < step * 1.1) continue;
      geos.push(torusGeometry(r, tube * 0.72, 6, 16, Math.PI * 2, x, ry, 0));
      if (step > 0.16) {
        geos.push(torusGeometry(r * 0.44, tube * 0.62, 6, 12, Math.PI * 2, x, ry, 0));
      }
    }
  }

  if (medallion) {
    const ry = height * 0.62;
    const mr = Math.min(height * 0.22, 0.2);
    geos.push(torusGeometry(mr, tube * 1.1, 8, 28, Math.PI * 2, 0, ry, 0));
    geos.push(torusGeometry(mr * 0.58, tube * 0.9, 8, 24, Math.PI * 2, 0, ry, 0));
    geos.push(boxGeometry(tube * 0.8, mr * 1.95, tube * 0.8, 0, ry, 0));
    geos.push(boxGeometry(mr * 1.95, tube * 0.8, tube * 0.8, 0, ry, 0));
  }

  return mergeAll(geos);
}

/** 弧形铁艺栏杆（局部圆心在原点，弧朝 +Z，角度 ±halfAngle，底边 y=0） */
export function arcRailingGeometry(radius, halfAngle, height, opts = {}) {
  const {
    barSpacing = 0.165,
    finials = true,
    rings = true,
    medallion = false,
    ringScale = 1,
    tube = 0.03,
  } = opts;
  const geos = [];
  const arcLen = 2 * halfAngle * radius;
  const segs = Math.max(14, Math.round(arcLen / 0.1));
  const topY = height - tube;
  const botY = 0.07;

  geos.push(new THREE.TubeGeometry(new ArcCurve(radius, topY, halfAngle), segs, tube * 1.0, 6, false));
  geos.push(new THREE.TubeGeometry(new ArcCurve(radius, botY, halfAngle), segs, tube * 0.86, 6, false));
  geos.push(new THREE.TubeGeometry(new ArcCurve(radius, height * 0.88, halfAngle), segs, tube * 0.56, 6, false));

  const n = Math.max(3, Math.round(arcLen / barSpacing));
  for (let i = 0; i <= n; i++) {
    const a = -halfAngle + (i / n) * 2 * halfAngle;
    const x = radius * Math.sin(a);
    const z = radius * Math.cos(a);
    const end = i === 0 || i === n;
    const bw = tube * (end ? 1.5 : 0.92);
    geos.push(boxGeometry(bw, height - (end ? 0.02 : 0.1), bw, x, (height - (end ? 0.02 : 0.1)) / 2 + (end ? 0 : 0.04), z, 0, a, 0));
    if (finials) {
      geos.push(coneGeometry(tube * (end ? 2.15 : 1.6), tube * (end ? 6.5 : 5.0), 4, x, height + tube * (end ? 2.9 : 1.5), z, a + Math.PI / 4));
    }
  }

  if (rings) {
    const r = Math.min((arcLen / n) * 0.42, 0.09) * ringScale;
    const ry = height * 0.69;
    for (let i = 0; i < n; i++) {
      const a = -halfAngle + ((i + 0.5) / n) * 2 * halfAngle;
      if (medallion && Math.abs(a) < (1.2 / n) * 2 * halfAngle) continue;
      const x = radius * Math.sin(a);
      const z = radius * Math.cos(a);
      geos.push(torusGeometry(r, tube * 0.7, 6, 16, Math.PI * 2, x, ry, z, 0, a, 0));
      geos.push(torusGeometry(r * 0.44, tube * 0.6, 6, 12, Math.PI * 2, x, ry, z, 0, a, 0));
    }
  }

  if (medallion) {
    const ry = height * 0.62;
    const mr = Math.min(height * 0.22, 0.2);
    geos.push(torusGeometry(mr, tube * 1.05, 8, 28, Math.PI * 2, 0, ry, radius));
    geos.push(torusGeometry(mr * 0.58, tube * 0.85, 8, 24, Math.PI * 2, 0, ry, radius));
    geos.push(boxGeometry(tube * 0.8, mr * 1.95, tube * 0.8, 0, ry, radius));
    geos.push(boxGeometry(mr * 1.95, tube * 0.8, tube * 0.8, 0, ry, radius));
  }

  return mergeAll(geos);
}

/** 放置一段栏杆，返回 Mesh */
export function addRailing(parent, geo, mat, x, y, z, rotY = 0, name = '') {
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.set(x, y, z);
  mesh.rotation.y = rotY;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  if (name) mesh.name = name;
  parent.add(mesh);
  return mesh;
}
