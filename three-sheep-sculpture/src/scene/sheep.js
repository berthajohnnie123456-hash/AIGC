import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import {
  bakeSDFColors,
  bakeTubeColors,
  frameToLocal,
  makeFrame,
  meshSDF,
  saturate,
  sdCapsule,
  sdEllipsoid,
  sdRoundCone,
  sdSphere,
  smin,
  smoothSubtract,
  smoothstep,
} from './sdf.js';

/* -------------------------------------------------------------------------- */
/*  Shared ram head (head-local coordinates, +X muzzle, +Y up, +Z right)      */
/* -------------------------------------------------------------------------- */

// Ear frames are expressed in the unit head and computed once.
const EAR_R = makeFrame(-0.065, -0.035, 0.385, -2.2, -0.1, 0.0);
const EAR_L = makeFrame(-0.065, -0.035, -0.385, 2.2, -0.1, 0.0);
const EAR_SCRATCH = [0, 0, 0];

/** Unit-size head shape. Scale it with headSDF(). */
function headBaseSDF(x, y, z) {
  // Cranium, nasal bridge, muzzle and lower jaw.
  let d = sdEllipsoid(x, y, z, 0.0, 0.03, 0.0, 0.33, 0.3, 0.285);
  d = smin(d, sdRoundCone(x, y, z, 0.06, 0.1, 0.0, 0.48, -0.05, 0.0, 0.255, 0.175), 0.1);
  d = smin(d, sdEllipsoid(x, y, z, 0.54, -0.135, 0.0, 0.185, 0.155, 0.17), 0.08);
  d = smin(d, sdRoundCone(x, y, z, 0.04, -0.15, 0.0, 0.45, -0.245, 0.0, 0.19, 0.12), 0.1);

  // Cheeks.
  d = smin(d, sdEllipsoid(x, y, z, 0.03, -0.055, 0.15, 0.215, 0.19, 0.155), 0.12);
  d = smin(d, sdEllipsoid(x, y, z, 0.03, -0.055, -0.15, 0.215, 0.19, 0.155), 0.12);

  // Heavy brows and soft lower lids frame the eyes like the reference.
  d = smin(d, sdEllipsoid(x, y, z, 0.1, 0.19, 0.165, 0.17, 0.075, 0.095), 0.045);
  d = smin(d, sdEllipsoid(x, y, z, 0.1, 0.19, -0.165, 0.17, 0.075, 0.095), 0.045);
  d = smin(d, sdEllipsoid(x, y, z, 0.13, 0.012, 0.245, 0.105, 0.036, 0.052), 0.04);
  d = smin(d, sdEllipsoid(x, y, z, 0.13, 0.012, -0.245, 0.105, 0.036, 0.052), 0.04);

  // Leaf-like ears, swept back and outward beneath the horns.
  let e = frameToLocal(EAR_R, x, y, z, EAR_SCRATCH);
  d = smin(d, sdEllipsoid(e[0], e[1], e[2], 0, 0, 0, 0.2, 0.055, 0.108), 0.04);
  e = frameToLocal(EAR_L, x, y, z, EAR_SCRATCH);
  d = smin(d, sdEllipsoid(e[0], e[1], e[2], 0, 0, 0, 0.2, 0.055, 0.108), 0.04);

  // Horn bosses.
  d = smin(d, sdEllipsoid(x, y, z, -0.14, 0.24, 0.17, 0.16, 0.12, 0.14), 0.06);
  d = smin(d, sdEllipsoid(x, y, z, -0.14, 0.24, -0.17, 0.16, 0.12, 0.14), 0.06);

  // Eye sockets (the dark polished eyeballs are separate meshes).
  d = smoothSubtract(d, sdEllipsoid(x, y, z, 0.128, 0.088, 0.254, 0.094, 0.071, 0.082), 0.028);
  d = smoothSubtract(d, sdEllipsoid(x, y, z, 0.128, 0.088, -0.254, 0.094, 0.071, 0.082), 0.028);

  // Nostrils, lips and philtrum are cut with smooth subtraction.
  d = smoothSubtract(d, sdEllipsoid(x, y, z, 0.655, -0.155, 0.068, 0.038, 0.028, 0.03), 0.018);
  d = smoothSubtract(d, sdEllipsoid(x, y, z, 0.655, -0.155, -0.068, 0.038, 0.028, 0.03), 0.018);
  d = smoothSubtract(d, sdCapsule(x, y, z, 0.655, -0.248, 0.13, 0.655, -0.248, -0.13, 0.022), 0.012);
  d = smoothSubtract(d, sdCapsule(x, y, z, 0.672, -0.15, 0.0, 0.62, -0.255, 0.0, 0.014), 0.012);
  return d;
}

/** Head SDF placed in sheep-local space, optionally scaled. */
function makeHeadSdf(frame, headScale) {
  const { cx, cy, cz, i00, i01, i02, i10, i11, i12, i20, i21, i22 } = frame;
  const inv = 1 / headScale;
  return (x, y, z) => {
    const dx = x - cx;
    const dy = y - cy;
    const dz = z - cz;
    const hx = (i00 * dx + i01 * dy + i02 * dz) * inv;
    const hy = (i10 * dx + i11 * dy + i12 * dz) * inv;
    const hz = (i20 * dx + i21 * dy + i22 * dz) * inv;
    return headBaseSDF(hx, hy, hz) * headScale;
  };
}

/** Matrix mapping unit-head-local coordinates to sheep-local coordinates. */
function headMatrix(frame) {
  return new THREE.Matrix4().set(
    frame.m00, frame.m01, frame.m02, frame.cx,
    frame.m10, frame.m11, frame.m12, frame.cy,
    frame.m20, frame.m21, frame.m22, frame.cz,
    0, 0, 0, 1,
  );
}

/* -------------------------------------------------------------------------- */
/*  Horns                                                                     */
/* -------------------------------------------------------------------------- */

// Spiral ram horn in unit head-local coordinates (x, y, z, radius).
// It starts behind the brow, sweeps back and down, then coils forward into a tip.
const HORN_CURVE = [
  [-0.13, 0.22, 0.14, 0.12],
  [-0.29, 0.31, 0.255, 0.137],
  [-0.48, 0.24, 0.305, 0.135],
  [-0.575, 0.055, 0.325, 0.123],
  [-0.535, -0.14, 0.335, 0.106],
  [-0.385, -0.255, 0.335, 0.086],
  [-0.21, -0.235, 0.325, 0.064],
  [-0.1, -0.12, 0.3, 0.046],
  [-0.105, 0.015, 0.285, 0.03],
  [-0.175, 0.065, 0.278, 0.013],
];

function sampleCatmullRomScalar(values, u) {
  const n = values.length;
  const p = u * (n - 1);
  const i = Math.min(n - 2, Math.floor(p));
  const f = p - i;
  const p0 = values[Math.max(0, i - 1)];
  const p1 = values[i];
  const p2 = values[i + 1];
  const p3 = values[Math.min(n - 1, i + 2)];
  return 0.5 * ((2 * p1) + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f
    + (-p0 + 3 * p1 - 3 * p2 + p3) * f * f * f);
}

/**
 * One ridged ram horn. The tube is built around a Catmull-Rom spiral with a
 * radius profile that grows a little and tapers towards the tip. Transverse
 * rings are radius modulation along the curve, baked as darker valleys.
 */
function buildHornGeometry(headFrame, hornScale, side, options = {}) {
  const rings = options.rings ?? 240;
  const radial = options.radial ?? 20;
  const ridgeCount = options.ridges ?? 20;
  const controls = HORN_CURVE.map(([x, y, z, r]) => {
    const p = headFrame.toWorld(x * hornScale, y * hornScale, side * z * hornScale);
    return { x: p[0], y: p[1], z: p[2], r: r * hornScale };
  });
  const curve = new THREE.CatmullRomCurve3(
    controls.map((c) => new THREE.Vector3(c.x, c.y, c.z)),
    false,
    'centripetal',
    0.5,
  );
  const radii = controls.map((c) => c.r);
  const columns = radial + 1;
  const ringCount = rings + 1;
  const tipIndex = ringCount * columns;
  const vertexCount = tipIndex + 1;

  const positions = new Float32Array(vertexCount * 3);
  const uvs = new Float32Array(vertexCount * 2);
  const ridgeAttr = new Float32Array(vertexCount);
  const p = new THREE.Vector3();
  const t = new THREE.Vector3();
  const b = new THREE.Vector3();
  const n = new THREE.Vector3();
  const zRef = new THREE.Vector3(0, 0, 1);

  for (let i = 0; i < ringCount; i++) {
    const u = i / rings;
    curve.getPointAt(u, p);
    curve.getTangentAt(u, t).normalize();
    // Stable frame: keep the flattened axis roughly aligned with +Z (outward).
    b.copy(zRef).addScaledVector(t, -t.z);
    if (b.lengthSq() < 1e-5) b.set(0, 1, 0).addScaledVector(t, -t.y);
    b.normalize();
    n.crossVectors(b, t).normalize();

    const base = Math.max(0.006, sampleCatmullRomScalar(radii, u));
    const envelope = smoothstep(0.0, 0.07, u) * (1 - smoothstep(0.8, 0.995, u));
    const phase = u * ridgeCount * Math.PI * 2 + 0.55;
    const wave = Math.sin(phase);
    const micro = Math.sin(phase * 2 + 1.4);
    const modulation = 1 + envelope * (0.07 * wave + 0.013 * micro);
    const radius = base * modulation;
    const crest = saturate(0.5 + 0.5 * wave) * (0.45 + 0.55 * envelope);

    for (let j = 0; j < columns; j++) {
      const a = (j / radial) * Math.PI * 2;
      const ca = Math.cos(a);
      const sa = Math.sin(a);
      const idx = i * columns + j;
      // Slightly flattened across the outward axis for a carved, horn-like section.
      positions[idx * 3] = p.x + (b.x * ca * 0.94 + n.x * sa) * radius;
      positions[idx * 3 + 1] = p.y + (b.y * ca * 0.94 + n.y * sa) * radius;
      positions[idx * 3 + 2] = p.z + (b.z * ca * 0.94 + n.z * sa) * radius;
      uvs[idx * 2] = j / radial;
      uvs[idx * 2 + 1] = u * 6.0;
      ridgeAttr[idx] = crest;
    }
  }

  // (Rounded tip cap follows below.)
  curve.getPointAt(1, p);
  curve.getTangentAt(1, t).normalize();
  positions[tipIndex * 3] = p.x + t.x * 0.006 * hornScale;
  positions[tipIndex * 3 + 1] = p.y + t.y * 0.006 * hornScale;
  positions[tipIndex * 3 + 2] = p.z + t.z * 0.006 * hornScale;
  uvs[tipIndex * 2] = 0.5;
  uvs[tipIndex * 2 + 1] = 6.0;
  ridgeAttr[tipIndex] = 0.2;

  const indices = [];
  for (let i = 0; i < rings; i++) {
    for (let j = 0; j < radial; j++) {
      const a = i * columns + j;
      const bb = (i + 1) * columns + j;
      const c = i * columns + j + 1;
      const d = (i + 1) * columns + j + 1;
      indices.push(a, bb, c, c, bb, d);
    }
  }
  const lastRing = rings * columns;
  for (let j = 0; j < radial; j++) {
    indices.push(lastRing + j, tipIndex, lastRing + j + 1);
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
  geometry.setAttribute('ridge', new THREE.BufferAttribute(ridgeAttr, 1));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

function buildHorns(headFrame, hornScale, options = {}) {
  const geometries = [-1, 1].map((side) => {
    const geometry = buildHornGeometry(headFrame, hornScale, side, options);
    bakeTubeColors(geometry, {
      ridgeFactor: 'ridge',
      ridgeValleyAo: 0.56,
      baseAo: 0.97,
      exposure: options.exposure ?? 0.98,
      warmBias: 0.03,
    });
    geometry.deleteAttribute('ridge');
    return geometry;
  });
  return mergeGeometries(geometries, false);
}

/* -------------------------------------------------------------------------- */
/*  Eyes                                                                      */
/* -------------------------------------------------------------------------- */

function buildEyesGeometry(headFrame, headScale) {
  const matrix = headMatrix(headFrame);
  const eyeGeometry = [];
  for (const side of [-1, 1]) {
    const g = new THREE.SphereGeometry(1, 20, 12);
    g.scale(0.071 * headScale, 0.056 * headScale, 0.047 * headScale);
    g.translate(0.128 * headScale, 0.086 * headScale, side * 0.253 * headScale);
    g.applyMatrix4(matrix);
    eyeGeometry.push(g);
  }
  return mergeGeometries(eyeGeometry, false);
}

/* -------------------------------------------------------------------------- */
/*  Sheep 1 — the large standing ram                                          */
/* -------------------------------------------------------------------------- */

const BIG_HEAD = makeFrame(0.65, 0.9, 0.2, -0.34, -0.44, 0.05);
const BIG_HEAD_SCALE = 0.93;

function sdBigRam(x, y, z) {
  // Barrel, chest, rump and belly.
  let d = sdEllipsoid(x, y, z, 0.0, 0.03, 0.0, 0.98, 0.67, 0.63);
  d = smin(d, sdEllipsoid(x, y, z, 0.43, 0.1, 0.0, 0.57, 0.63, 0.58), 0.22);
  d = smin(d, sdEllipsoid(x, y, z, -0.57, 0.06, 0.0, 0.56, 0.67, 0.61), 0.22);
  d = smin(d, sdEllipsoid(x, y, z, 0.06, -0.21, 0.0, 0.66, 0.55, 0.57), 0.18);

  // Sculpted shoulder and haunch masses.
  d = smin(d, sdEllipsoid(x, y, z, 0.46, 0.26, 0.17, 0.36, 0.43, 0.34), 0.16);
  d = smin(d, sdEllipsoid(x, y, z, 0.46, 0.26, -0.17, 0.36, 0.43, 0.34), 0.16);
  d = smin(d, sdEllipsoid(x, y, z, -0.52, 0.0, 0.31, 0.4, 0.5, 0.28), 0.16);
  d = smin(d, sdEllipsoid(x, y, z, -0.52, 0.0, -0.31, 0.4, 0.5, 0.28), 0.16);

  // Tail: droops to the viewer's side so it reads as a sculpted tuft from
  // behind instead of a centered peg.
  d = smin(d, sdRoundCone(x, y, z, -1.06, 0.27, 0.03, -1.24, 0.05, 0.11, 0.16, 0.07), 0.1);
  d = smin(d, sdEllipsoid(x, y, z, -1.24, 0.02, 0.13, 0.085, 0.1, 0.075), 0.08);

  // Neck: thick, arched and blending into the shoulders.
  d = smin(d, sdRoundCone(x, y, z, 0.48, 0.3, 0.02, 0.63, 0.83, 0.16, 0.48, 0.35), 0.18);
  d = smin(d, sdEllipsoid(x, y, z, 0.56, 0.5, 0.1, 0.4, 0.36, 0.36), 0.16);

  // Near foreleg (towards the viewer), stepped forward with a gentle S-bend
  // so the hoof lands on the cloud just right of the reclining ewe's head.
  let leg = sdRoundCone(x, y, z, 0.5, -0.1, 0.28, 0.72, -0.54, 0.33, 0.27, 0.188);
  leg = smin(leg, sdRoundCone(x, y, z, 0.72, -0.54, 0.33, 0.76, -0.8, 0.3, 0.188, 0.125), 0.07);
  leg = smin(leg, sdRoundCone(x, y, z, 0.76, -0.8, 0.3, 0.745, -1.14, 0.26, 0.122, 0.104), 0.05);
  leg = smin(leg, sdSphere(x, y, z, 0.77, -1.205, 0.265, 0.112), 0.05);
  leg = smin(leg, sdEllipsoid(x, y, z, 0.84, -1.238, 0.265, 0.148, 0.085, 0.122), 0.035);
  d = smin(d, leg, 0.1);

  // Far foreleg, set back so the pose reads clearly from the reference angle.
  leg = sdRoundCone(x, y, z, 0.38, -0.12, -0.29, 0.46, -0.55, -0.33, 0.255, 0.18);
  leg = smin(leg, sdRoundCone(x, y, z, 0.46, -0.55, -0.33, 0.44, -0.8, -0.31, 0.18, 0.122), 0.07);
  leg = smin(leg, sdRoundCone(x, y, z, 0.44, -0.8, -0.31, 0.46, -1.14, -0.29, 0.118, 0.102), 0.05);
  leg = smin(leg, sdSphere(x, y, z, 0.485, -1.205, -0.285, 0.11), 0.05);
  leg = smin(leg, sdEllipsoid(x, y, z, 0.55, -1.238, -0.285, 0.145, 0.085, 0.12), 0.035);
  d = smin(d, leg, 0.1);

  // Near hind leg.
  leg = sdRoundCone(x, y, z, -0.52, 0.05, 0.32, -0.48, -0.36, 0.38, 0.33, 0.228);
  leg = smin(leg, sdRoundCone(x, y, z, -0.48, -0.36, 0.38, -0.67, -0.7, 0.36, 0.228, 0.162), 0.08);
  leg = smin(leg, sdRoundCone(x, y, z, -0.67, -0.7, 0.36, -0.63, -1.12, 0.33, 0.158, 0.106), 0.05);
  leg = smin(leg, sdSphere(x, y, z, -0.61, -1.195, 0.325, 0.11), 0.05);
  leg = smin(leg, sdEllipsoid(x, y, z, -0.55, -1.238, 0.325, 0.14, 0.082, 0.116), 0.035);
  d = smin(d, leg, 0.1);

  // Far hind leg.
  leg = sdRoundCone(x, y, z, -0.48, 0.05, -0.32, -0.42, -0.36, -0.38, 0.315, 0.216);
  leg = smin(leg, sdRoundCone(x, y, z, -0.42, -0.36, -0.38, -0.6, -0.7, -0.35, 0.216, 0.156), 0.08);
  leg = smin(leg, sdRoundCone(x, y, z, -0.6, -0.7, -0.35, -0.56, -1.12, -0.32, 0.152, 0.102), 0.05);
  leg = smin(leg, sdSphere(x, y, z, -0.54, -1.195, -0.32, 0.108), 0.05);
  leg = smin(leg, sdEllipsoid(x, y, z, -0.48, -1.238, -0.32, 0.135, 0.082, 0.114), 0.035);
  d = smin(d, leg, 0.1);

  // Head.
  d = smin(d, headSDFBig(x, y, z), 0.16);
  return d;
}

const headSDFBig = makeHeadSdf(BIG_HEAD, BIG_HEAD_SCALE);

/* -------------------------------------------------------------------------- */
/*  Sheep 2 — the reclining ewe on the left                                   */
/* -------------------------------------------------------------------------- */

const EWE_HEAD = makeFrame(0.66, 0.65, 0.1, -0.4, -0.24, 0.06);
const EWE_HEAD_SCALE = 0.9;
const headSDFEwe = makeHeadSdf(EWE_HEAD, EWE_HEAD_SCALE);

function sdLyingEwe(x, y, z) {
  // Recumbent body, rounded like a river stone.
  let d = sdEllipsoid(x, y, z, 0.0, -0.05, 0.0, 0.99, 0.61, 0.63);
  d = smin(d, sdEllipsoid(x, y, z, -0.46, -0.1, 0.02, 0.57, 0.57, 0.58), 0.22);
  d = smin(d, sdEllipsoid(x, y, z, 0.42, 0.0, 0.02, 0.53, 0.52, 0.53), 0.22);
  d = smin(d, sdEllipsoid(x, y, z, 0.02, -0.28, 0.02, 0.74, 0.42, 0.6), 0.18);
  // Near haunch swelling, a signature shape of the reclining pose.
  d = smin(d, sdEllipsoid(x, y, z, -0.4, -0.16, 0.34, 0.46, 0.42, 0.27), 0.16);

  // The reclining ewe has a clean rounded rump; no protruding tail.

  // Neck rising towards the head.
  d = smin(d, sdRoundCone(x, y, z, 0.43, 0.18, 0.05, 0.62, 0.6, 0.1, 0.4, 0.3), 0.16);

  // Folded near foreleg: elbow, forearm and a small hoof curling forward.
  let leg = sdRoundCone(x, y, z, 0.44, -0.2, 0.34, 0.64, -0.48, 0.42, 0.245, 0.175);
  leg = smin(leg, sdRoundCone(x, y, z, 0.64, -0.48, 0.42, 0.87, -0.5, 0.36, 0.175, 0.115), 0.06);
  leg = smin(leg, sdRoundCone(x, y, z, 0.87, -0.5, 0.36, 0.99, -0.44, 0.3, 0.11, 0.085), 0.05);
  leg = smin(leg, sdEllipsoid(x, y, z, 1.035, -0.43, 0.28, 0.085, 0.07, 0.075), 0.035);
  d = smin(d, leg, 0.1);

  // Folded far foreleg, mostly hidden behind the chest.
  leg = sdRoundCone(x, y, z, 0.4, -0.22, -0.34, 0.58, -0.46, -0.4, 0.22, 0.16);
  leg = smin(leg, sdRoundCone(x, y, z, 0.58, -0.46, -0.4, 0.8, -0.48, -0.35, 0.16, 0.105), 0.06);
  leg = smin(leg, sdEllipsoid(x, y, z, 0.9, -0.45, -0.32, 0.1, 0.075, 0.08), 0.05);
  d = smin(d, leg, 0.1);

  // Hind leg folded snugly under the belly, with its hoof peeking out at the front.
  leg = sdRoundCone(x, y, z, -0.36, -0.34, 0.33, 0.02, -0.47, 0.34, 0.2, 0.12);
  leg = smin(leg, sdRoundCone(x, y, z, 0.02, -0.47, 0.34, 0.15, -0.45, 0.34, 0.118, 0.09), 0.05);
  leg = smin(leg, sdEllipsoid(x, y, z, 0.18, -0.435, 0.34, 0.085, 0.068, 0.072), 0.04);
  d = smin(d, leg, 0.09);

  d = smin(d, headSDFEwe(x, y, z), 0.15);
  return d;
}

/* -------------------------------------------------------------------------- */
/*  Sheep 3 — the small standing lamb on the right                            */
/* -------------------------------------------------------------------------- */

const LAMB_S = 0.78;
const LAMB_HEAD = makeFrame(0.42 * LAMB_S, 0.92 * LAMB_S, 0.085, 0.34, -0.25, 0.04);
const LAMB_HEAD_SCALE = 0.64;
const headSDFLamb = makeHeadSdf(LAMB_HEAD, LAMB_HEAD_SCALE);

function sdSmallLamb(x, y, z) {
  const S = LAMB_S;
  // Chubby, upright lamb body.
  let d = sdEllipsoid(x, y, z, 0.0, 0.0, 0.0, 0.49 * S, 0.53 * S, 0.47 * S);
  d = smin(d, sdEllipsoid(x, y, z, 0.22 * S, 0.05 * S, 0.0, 0.33 * S, 0.43 * S, 0.4 * S), 0.16 * S);
  d = smin(d, sdEllipsoid(x, y, z, -0.23 * S, 0.04 * S, 0.0, 0.35 * S, 0.45 * S, 0.41 * S), 0.16 * S);
  d = smin(d, sdEllipsoid(x, y, z, 0.02 * S, -0.14 * S, 0.0, 0.36 * S, 0.35 * S, 0.37 * S), 0.14 * S);

  // Little tail.
  d = smin(d, sdRoundCone(x, y, z, -0.52 * S, 0.14 * S, 0.0, -0.66 * S, -0.01 * S, 0.02 * S, 0.16 * S, 0.06 * S), 0.09 * S);
  d = smin(d, sdEllipsoid(x, y, z, -0.67 * S, -0.03 * S, 0.02 * S, 0.07 * S, 0.085 * S, 0.07 * S), 0.06 * S);

  // Short, thick upright neck.
  d = smin(d, sdRoundCone(x, y, z, 0.22 * S, 0.27 * S, 0.02 * S, 0.35 * S, 0.74 * S, 0.07 * S, 0.31 * S, 0.225 * S), 0.14 * S);
  d = smin(d, sdEllipsoid(x, y, z, 0.27 * S, 0.52 * S, 0.04 * S, 0.26 * S, 0.3 * S, 0.25 * S), 0.12 * S);

  // Near foreleg.
  let leg = sdRoundCone(x, y, z, 0.24 * S, -0.1 * S, 0.21 * S, 0.31 * S, -0.42 * S, 0.25 * S, 0.2 * S, 0.14 * S);
  leg = smin(leg, sdRoundCone(x, y, z, 0.31 * S, -0.42 * S, 0.25 * S, 0.31 * S, -0.6 * S, 0.215 * S, 0.14 * S, 0.1 * S), 0.06 * S);
  leg = smin(leg, sdRoundCone(x, y, z, 0.31 * S, -0.6 * S, 0.215 * S, 0.31 * S, -0.88 * S, 0.18 * S, 0.1 * S, 0.074 * S), 0.045 * S);
  leg = smin(leg, sdSphere(x, y, z, 0.33 * S, -0.9 * S, 0.178 * S, 0.078 * S), 0.045 * S);
  leg = smin(leg, sdEllipsoid(x, y, z, 0.37 * S, -0.948 * S, 0.178 * S, 0.105 * S, 0.075 * S, 0.085 * S), 0.035 * S);
  d = smin(d, leg, 0.09 * S);

  // Far foreleg.
  leg = sdRoundCone(x, y, z, 0.14 * S, -0.1 * S, -0.21 * S, 0.16 * S, -0.44 * S, -0.25 * S, 0.19 * S, 0.13 * S);
  leg = smin(leg, sdRoundCone(x, y, z, 0.16 * S, -0.44 * S, -0.25 * S, 0.12 * S, -0.62 * S, -0.22 * S, 0.13 * S, 0.095 * S), 0.06 * S);
  leg = smin(leg, sdRoundCone(x, y, z, 0.12 * S, -0.62 * S, -0.22 * S, 0.1 * S, -0.88 * S, -0.19 * S, 0.095 * S, 0.07 * S), 0.045 * S);
  leg = smin(leg, sdSphere(x, y, z, 0.12 * S, -0.9 * S, -0.188 * S, 0.074 * S), 0.045 * S);
  leg = smin(leg, sdEllipsoid(x, y, z, 0.155 * S, -0.948 * S, -0.188 * S, 0.1 * S, 0.075 * S, 0.082 * S), 0.035 * S);
  d = smin(d, leg, 0.09 * S);

  // Near hind leg.
  leg = sdRoundCone(x, y, z, -0.22 * S, 0.02 * S, 0.22 * S, -0.34 * S, -0.42 * S, 0.26 * S, 0.25 * S, 0.15 * S);
  leg = smin(leg, sdRoundCone(x, y, z, -0.34 * S, -0.42 * S, 0.26 * S, -0.31 * S, -0.6 * S, 0.225 * S, 0.15 * S, 0.095 * S), 0.06 * S);
  leg = smin(leg, sdRoundCone(x, y, z, -0.31 * S, -0.6 * S, 0.225 * S, -0.3 * S, -0.88 * S, 0.2 * S, 0.095 * S, 0.072 * S), 0.045 * S);
  leg = smin(leg, sdSphere(x, y, z, -0.28 * S, -0.9 * S, 0.198 * S, 0.076 * S), 0.045 * S);
  leg = smin(leg, sdEllipsoid(x, y, z, -0.23 * S, -0.948 * S, 0.198 * S, 0.102 * S, 0.075 * S, 0.083 * S), 0.035 * S);
  d = smin(d, leg, 0.09 * S);

  // Far hind leg.
  leg = sdRoundCone(x, y, z, -0.2 * S, 0.02 * S, -0.22 * S, -0.31 * S, -0.42 * S, -0.26 * S, 0.24 * S, 0.145 * S);
  leg = smin(leg, sdRoundCone(x, y, z, -0.31 * S, -0.42 * S, -0.26 * S, -0.28 * S, -0.6 * S, -0.225 * S, 0.145 * S, 0.092 * S), 0.06 * S);
  leg = smin(leg, sdRoundCone(x, y, z, -0.28 * S, -0.6 * S, -0.225 * S, -0.27 * S, -0.88 * S, -0.2 * S, 0.092 * S, 0.07 * S), 0.045 * S);
  leg = smin(leg, sdEllipsoid(x, y, z, -0.2 * S, -0.948 * S, -0.198 * S, 0.1 * S, 0.075 * S, 0.08 * S), 0.035 * S);
  d = smin(d, leg, 0.09 * S);

  d = smin(d, headSDFLamb(x, y, z), 0.13);
  return d;
}

/* -------------------------------------------------------------------------- */
/*  Public builders                                                           */
/* -------------------------------------------------------------------------- */

function finalizeSheepGroup(group, spec) {
  group.name = spec.name;
  group.position.set(spec.position[0], spec.position[1], spec.position[2]);
  group.rotation.y = spec.rotationY || 0;
  return group;
}

function triangleCount(geometry) {
  return (geometry.index ? geometry.index.count : geometry.getAttribute('position').count) / 3;
}

function addMeshes(group, bodyGeometry, hornGeometry, eyeGeometry, materials, name) {
  const body = new THREE.Mesh(bodyGeometry, materials.bronze);
  body.name = `${name}-body`;
  body.castShadow = true;
  body.receiveShadow = true;
  group.add(body);

  const horns = new THREE.Mesh(hornGeometry, materials.bronze);
  horns.name = `${name}-horns`;
  horns.castShadow = true;
  horns.receiveShadow = true;
  group.add(horns);

  const eyes = new THREE.Mesh(eyeGeometry, materials.eye);
  eyes.name = `${name}-eyes`;
  eyes.castShadow = false;
  eyes.receiveShadow = false;
  group.add(eyes);
}

export function createBigRam(materials) {
  const bounds = { min: [-1.58, -1.48, -1.04], max: [1.58, 1.58, 1.04] };
  const bodyGeometry = meshSDF({ sdf: sdBigRam, min: bounds.min, max: bounds.max, cell: 0.04, uvScale: 0.62, uvOffset: [1.3, 4.1] });
  bakeSDFColors(bodyGeometry, sdBigRam, {
    aoDistances: [0.035, 0.075, 0.14, 0.25],
    aoStrength: 0.92,
    aoFloor: 0.4,
    exposure: 1.0,
  });
  const hornGeometry = buildHorns(BIG_HEAD, 0.98, { ridges: 20, rings: 180, radial: 12 });
  const eyeGeometry = buildEyesGeometry(BIG_HEAD, BIG_HEAD_SCALE);

  const group = new THREE.Group();
  addMeshes(group, bodyGeometry, hornGeometry, eyeGeometry, materials, 'big-ram');
  finalizeSheepGroup(group, {
    name: 'big-ram',
    position: [-0.34, 3.14, -0.56],
    rotationY: 0,
  });
  return {
    group,
    triangles: triangleCount(bodyGeometry) + triangleCount(hornGeometry) + triangleCount(eyeGeometry),
  };
}

export function createLyingEwe(materials) {
  const bounds = { min: [-1.46, -0.82, -0.84], max: [1.42, 1.08, 0.92] };
  const bodyGeometry = meshSDF({ sdf: sdLyingEwe, min: bounds.min, max: bounds.max, cell: 0.04, uvScale: 0.62, uvOffset: [5.2, 1.7] });
  bakeSDFColors(bodyGeometry, sdLyingEwe, {
    aoDistances: [0.03, 0.065, 0.125, 0.22],
    aoStrength: 0.95,
    aoFloor: 0.4,
    exposure: 1.0,
  });
  const hornGeometry = buildHorns(EWE_HEAD, 0.78, { rings: 150, radial: 10, ridges: 17, exposure: 0.98 });
  const eyeGeometry = buildEyesGeometry(EWE_HEAD, EWE_HEAD_SCALE);

  const group = new THREE.Group();
  addMeshes(group, bodyGeometry, hornGeometry, eyeGeometry, materials, 'lying-ewe');
  finalizeSheepGroup(group, {
    name: 'lying-ewe',
    position: [-0.88, 1.68, 0.56],
    rotationY: 0,
  });
  return {
    group,
    triangles: triangleCount(bodyGeometry) + triangleCount(hornGeometry) + triangleCount(eyeGeometry),
  };
}

export function createSmallLamb(materials) {
  const bounds = { min: [-0.66, -0.86, -0.56], max: [0.92, 1.04, 0.58] };
  const bodyGeometry = meshSDF({ sdf: sdSmallLamb, min: bounds.min, max: bounds.max, cell: 0.038, uvScale: 0.7, uvOffset: [7.7, 2.9] });
  bakeSDFColors(bodyGeometry, sdSmallLamb, {
    aoDistances: [0.028, 0.06, 0.115, 0.2],
    aoStrength: 0.92,
    aoFloor: 0.4,
    exposure: 1.03,
  });
  const hornGeometry = buildHorns(LAMB_HEAD, 0.57, { rings: 130, radial: 10, ridges: 14, exposure: 0.98 });
  const eyeGeometry = buildEyesGeometry(LAMB_HEAD, LAMB_HEAD_SCALE);

  const group = new THREE.Group();
  addMeshes(group, bodyGeometry, hornGeometry, eyeGeometry, materials, 'small-lamb');
  finalizeSheepGroup(group, {
    name: 'small-lamb',
    position: [1.42, 1.82, 0.14],
    rotationY: Math.PI,
  });
  return {
    group,
    triangles: triangleCount(bodyGeometry) + triangleCount(hornGeometry) + triangleCount(eyeGeometry),
  };
}

export {
  BIG_HEAD,
  EWE_HEAD,
  LAMB_HEAD,
  sdBigRam,
  sdLyingEwe,
  sdSmallLamb,
  headBaseSDF,
  buildHornGeometry,
};
