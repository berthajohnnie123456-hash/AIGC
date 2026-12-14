import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import {
  bakeSDFColors,
  bakeTubeColors,
  meshSDF,
  sdEllipsoid,
  smoothstep,
  smin,
} from './sdf.js';

/* -------------------------------------------------------------------------- */
/*  Core cloud-rock mass                                                      */
/* -------------------------------------------------------------------------- */

/**
 * Base mass: a single smooth SDF union of cloud banks that carry the three
 * sheep. The top surfaces sit at the hoof heights so nothing floats.
 */
export function sdBaseCore(x, y, z) {
  // Broad lower bank.
  let d = sdEllipsoid(x, y, z, 0.0, 0.48, 0.12, 1.95, 0.55, 1.25);
  d = smin(d, sdEllipsoid(x, y, z, -1.15, 0.45, 0.28, 0.85, 0.46, 0.9), 0.25);
  d = smin(d, sdEllipsoid(x, y, z, 1.18, 0.42, 0.2, 0.85, 0.45, 0.9), 0.25);
  d = smin(d, sdEllipsoid(x, y, z, 0.1, 0.43, 1.0, 1.18, 0.4, 0.56), 0.25);
  d = smin(d, sdEllipsoid(x, y, z, -1.55, 0.34, 0.8, 0.62, 0.34, 0.58), 0.18);
  d = smin(d, sdEllipsoid(x, y, z, 1.55, 0.33, 0.68, 0.62, 0.33, 0.6), 0.18);
  d = smin(d, sdEllipsoid(x, y, z, 0.0, 0.45, -0.85, 1.55, 0.46, 0.65), 0.25);

  // Scalloped cloud lobes around the perimeter.
  d = smin(d, sdEllipsoid(x, y, z, -1.78, 0.55, 0.95, 0.48, 0.34, 0.48), 0.16);
  d = smin(d, sdEllipsoid(x, y, z, -0.42, 0.5, 1.3, 0.5, 0.3, 0.4), 0.16);
  d = smin(d, sdEllipsoid(x, y, z, 0.55, 0.48, 1.35, 0.42, 0.3, 0.36), 0.16);
  d = smin(d, sdEllipsoid(x, y, z, 1.45, 0.5, 1.0, 0.42, 0.3, 0.4), 0.16);
  d = smin(d, sdEllipsoid(x, y, z, -2.0, 0.5, 0.15, 0.4, 0.36, 0.5), 0.15);
  d = smin(d, sdEllipsoid(x, y, z, 2.05, 0.48, 0.2, 0.38, 0.34, 0.5), 0.15);
  d = smin(d, sdEllipsoid(x, y, z, -1.55, 0.55, -0.95, 0.55, 0.4, 0.5), 0.16);
  d = smin(d, sdEllipsoid(x, y, z, 1.5, 0.5, -0.95, 0.5, 0.38, 0.5), 0.16);

  // High cloud throne under the standing ram (also carries its hind hooves).
  d = smin(d, sdEllipsoid(x, y, z, -0.15, 1.28, -0.5, 1.15, 0.62, 0.78), 0.25);
  d = smin(d, sdEllipsoid(x, y, z, -0.82, 1.25, -0.55, 0.68, 0.62, 0.68), 0.22);
  // A rising cushion of cloud under the ram's forward hoof.
  d = smin(d, sdEllipsoid(x, y, z, 0.48, 1.63, -0.29, 0.35, 0.23, 0.3), 0.2);

  // Support under the reclining ewe and under the small lamb.
  d = smin(d, sdEllipsoid(x, y, z, -0.85, 0.7, 0.58, 1.12, 0.37, 0.74), 0.22);
  d = smin(d, sdEllipsoid(x, y, z, 1.36, 0.66, 0.13, 0.63, 0.37, 0.56), 0.2);

  // Central ridge and right/back shoulders tie the composition together.
  d = smin(d, sdEllipsoid(x, y, z, 0.36, 0.86, 0.06, 0.55, 0.38, 0.6), 0.2);
  d = smin(d, sdEllipsoid(x, y, z, 0.38, 0.92, -0.32, 0.78, 0.4, 0.68), 0.2);
  d = smin(d, sdEllipsoid(x, y, z, 1.35, 0.55, -0.55, 0.65, 0.42, 0.6), 0.2);

  // Flat underside so the sculpture sits flush on a plinth.
  return Math.max(d, -y);
}

/* -------------------------------------------------------------------------- */
/*  Ruyi cloud reliefs                                                        */
/* -------------------------------------------------------------------------- */

function backingRose(x, y, z) {
  // Shallow relief tablet so the spiral scroll stands proud of the surface.
  let d = sdEllipsoid(x, y, z, 0.0, 0.02, -0.035, 0.53, 0.46, 0.17);
  d = smin(d, sdEllipsoid(x, y, z, -0.24, -0.2, -0.02, 0.3, 0.24, 0.15), 0.14);
  d = smin(d, sdEllipsoid(x, y, z, 0.27, 0.18, -0.06, 0.29, 0.23, 0.15), 0.14);
  d = smin(d, sdEllipsoid(x, y, z, 0.12, -0.26, -0.02, 0.34, 0.2, 0.145), 0.14);
  return d;
}

function backingTwin(x, y, z) {
  let d = sdEllipsoid(x, y, z, 0.0, 0.06, -0.02, 0.35, 0.34, 0.18);
  d = smin(d, sdEllipsoid(x, y, z, -0.3, 0.0, -0.03, 0.29, 0.25, 0.16), 0.14);
  d = smin(d, sdEllipsoid(x, y, z, 0.3, 0.0, -0.03, 0.29, 0.25, 0.16), 0.14);
  d = smin(d, sdEllipsoid(x, y, z, 0.0, -0.22, -0.02, 0.38, 0.19, 0.155), 0.14);
  d = smin(d, sdEllipsoid(x, y, z, 0.0, 0.2, -0.05, 0.22, 0.2, 0.15), 0.12);
  return d;
}

function backingWave(x, y, z) {
  let d = sdEllipsoid(x, y, z, -0.42, 0.0, -0.03, 0.3, 0.25, 0.16);
  d = smin(d, sdEllipsoid(x, y, z, -0.13, 0.1, -0.02, 0.35, 0.32, 0.18), 0.14);
  d = smin(d, sdEllipsoid(x, y, z, 0.2, 0.02, -0.02, 0.31, 0.28, 0.165), 0.14);
  d = smin(d, sdEllipsoid(x, y, z, 0.5, -0.06, -0.04, 0.26, 0.19, 0.145), 0.14);
  d = smin(d, sdEllipsoid(x, y, z, -0.25, -0.16, -0.02, 0.34, 0.2, 0.145), 0.14);
  return d;
}

/** Front-most surface z of an SDF backing at (x, y), or null when outside. */
function frontSurfaceZ(sdf, x, y) {
  let lo = 0.65;
  // -0.03 is inside every backing lobe, so a point outside the silhouette is
  // rejected here and a point inside brackets the front-most surface root.
  let hi = -0.03;
  if (sdf(x, y, hi) > 0) return null;
  for (let i = 0; i < 20; i++) {
    const mid = (lo + hi) * 0.5;
    if (sdf(x, y, mid) > 0) lo = mid;
    else hi = mid;
  }
  return (lo + hi) * 0.5;
}

/**
 * Round carved tube that hugs the front surface of a cloud backing.
 * pts2D: [[x, y], ...], radii: matching tube radii.
 */
function buildCloudTube(backingSdf, pts2D, radii, options = {}) {
  // Smooth the 2D scroll in the plane first, then drape the tube directly on
  // the backing surface at every ring. Projecting only a few control points
  // would let the 3D spline sink into convex lobes between them.
  const planeCurve = new THREE.CatmullRomCurve3(
    pts2D.map(([x, y]) => new THREE.Vector3(x, y, 0)),
    false,
    'centripetal',
    0.5,
  );
  const rings = options.rings ?? Math.max(48, Math.round(pts2D.length * 8));
  const radial = options.radial ?? 10;
  const columns = radial + 1;
  const ringCount = rings + 1;
  const startIdx = ringCount * columns;
  const endIdx = startIdx + 1;
  const vertexCount = endIdx + 1;
  const positions = new Float32Array(vertexCount * 3);
  const uvs = new Float32Array(vertexCount * 2);
  const p = new THREE.Vector3();
  const t = new THREE.Vector3();
  const b = new THREE.Vector3();
  const n = new THREE.Vector3();
  const zRef = new THREE.Vector3(0, 0, 1);
  const failed = [];

  // Smooth radius interpolation along the arc length.
  const radiusAt = (u) => {
    const f = u * (radii.length - 1);
    const i = Math.min(radii.length - 2, Math.floor(f));
    const k = f - i;
    const p0 = radii[Math.max(0, i - 1)];
    const p1 = radii[i];
    const p2 = radii[i + 1];
    const p3 = radii[Math.min(radii.length - 1, i + 2)];
    const v = 0.5 * ((2 * p1) + (-p0 + p2) * k + (2 * p0 - 5 * p1 + 4 * p2 - p3) * k * k
      + (-p0 + 3 * p1 - 3 * p2 + p3) * k * k * k);
    return Math.max(0.008, v);
  };

  const cx = new Float32Array(ringCount);
  const cy = new Float32Array(ringCount);
  const cz = new Float32Array(ringCount);
  const cr = new Float32Array(ringCount);
  for (let i = 0; i < ringCount; i++) {
    const u = i / rings;
    planeCurve.getPointAt(u, p);
    const r = radiusAt(u);
    const z = frontSurfaceZ(backingSdf, p.x, p.y);
    if (z === null) failed.push([+p.x.toFixed(2), +p.y.toFixed(2)]);
    cx[i] = p.x;
    cy[i] = p.y;
    cz[i] = (z === null ? 0.04 : z) + r * 0.7;
    cr[i] = r;
  }

  for (let i = 0; i < ringCount; i++) {
    const prev = Math.max(0, i - 1);
    const next = Math.min(rings, i + 1);
    t.set(cx[next] - cx[prev], cy[next] - cy[prev], cz[next] - cz[prev]).normalize();
    b.copy(zRef).addScaledVector(t, -t.z);
    if (b.lengthSq() < 1e-5) b.set(0, 1, 0).addScaledVector(t, -t.y);
    b.normalize();
    n.crossVectors(b, t).normalize();
    const radius = cr[i];
    for (let j = 0; j < columns; j++) {
      const a = (j / radial) * Math.PI * 2;
      const ca = Math.cos(a);
      const sa = Math.sin(a);
      const idx = i * columns + j;
      positions[idx * 3] = cx[i] + (b.x * ca + n.x * sa) * radius;
      positions[idx * 3 + 1] = cy[i] + (b.y * ca + n.y * sa) * radius;
      positions[idx * 3 + 2] = cz[i] + (b.z * ca + n.z * sa) * radius;
      uvs[idx * 2] = j / radial;
      uvs[idx * 2 + 1] = (i / rings) * 3.0;
    }
  }

  // Rounded end caps.
  t.set(cx[1] - cx[0], cy[1] - cy[0], cz[1] - cz[0]).normalize();
  positions[startIdx * 3] = cx[0] - t.x * cr[0] * 0.5;
  positions[startIdx * 3 + 1] = cy[0] - t.y * cr[0] * 0.5;
  positions[startIdx * 3 + 2] = cz[0] - t.z * cr[0] * 0.5;
  t.set(cx[rings] - cx[rings - 1], cy[rings] - cy[rings - 1], cz[rings] - cz[rings - 1]).normalize();
  positions[endIdx * 3] = cx[rings] + t.x * cr[rings] * 0.5;
  positions[endIdx * 3 + 1] = cy[rings] + t.y * cr[rings] * 0.5;
  positions[endIdx * 3 + 2] = cz[rings] + t.z * cr[rings] * 0.5;
  uvs[startIdx * 2] = 0.5;
  uvs[startIdx * 2 + 1] = 0;
  uvs[endIdx * 2] = 0.5;
  uvs[endIdx * 2 + 1] = 3.0;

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
  for (let j = 0; j < radial; j++) {
    indices.push(j, j + 1, startIdx);
    indices.push(rings * columns + j, endIdx, rings * columns + j + 1);
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  const nonIndexed = geometry.toNonIndexed();
  geometry.dispose();
  bakeTubeColors(nonIndexed, {
    baseAo: 0.93,
    exposure: 0.99,
    warmBias: 0.03,
  });
  return { geometry: nonIndexed, failed };
}

function spiralPath(cx, cy, radius0, radius1, theta0, turns, samples, sx = 1, sy = 1, rPower = 0.9) {
  const pts = [];
  const ts = [];
  for (let i = 0; i < samples; i++) {
    const t = i / (samples - 1);
    const theta = theta0 + t * turns * Math.PI * 2;
    const r = radius0 + (radius1 - radius0) * Math.pow(t, rPower);
    pts.push([cx + r * Math.cos(theta) * sx, cy + r * Math.sin(theta) * sy]);
    ts.push(t);
  }
  return { pts, ts };
}

function radiiProfile(ts, r0, r1, taper = 0.88) {
  return ts.map((t) => {
    const grow = r0 + (r1 - r0) * smoothstep(0, 0.78, t);
    return grow * (1 - (1 - taper) * smoothstep(0.86, 1, t));
  });
}

function buildCloudVariant(kind) {
  const backings = { rose: backingRose, twin: backingTwin, wave: backingWave };
  const bounds = {
    rose: { min: [-0.62, -0.52, -0.26], max: [0.62, 0.5, 0.24] },
    twin: { min: [-0.64, -0.46, -0.26], max: [0.64, 0.45, 0.24] },
    wave: { min: [-0.8, -0.43, -0.26], max: [0.8, 0.5, 0.24] },
  }[kind];
  const sdf = backings[kind];
  const backing = meshSDF({
    sdf,
    min: bounds.min,
    max: bounds.max,
    cell: 0.068,
    uvScale: 1.15,
    uvOffset: kind === 'twin' ? [2.2, 6.1] : kind === 'wave' ? [5.3, 2.8] : [8.1, 4.4],
  });
  bakeSDFColors(backing, sdf, {
    aoDistances: [0.03, 0.065, 0.12, 0.19],
    aoStrength: 1.0,
    aoFloor: 0.35,
    exposure: 0.98,
    warmBias: 0.03,
  });

  const tubeDefs = [];
  if (kind === 'rose') {
    const spiral = spiralPath(-0.01, 0.02, 0.035, 0.385, -0.35, 1.95, 24, 1.0, 0.86, 0.86);
    tubeDefs.push({ pts: spiral.pts, radii: radiiProfile(spiral.ts, 0.03, 0.086, 0.42) });
    // A small crest scroll nesting in the upper left.
    const small = spiralPath(-0.27, 0.2, 0.02, 0.11, 2.4, 1.2, 10, 1.0, 0.9, 1.0);
    tubeDefs.push({ pts: small.pts, radii: radiiProfile(small.ts, 0.02, 0.048, 0.45) });
  } else if (kind === 'twin') {
    const left = spiralPath(-0.29, 0.015, 0.025, 0.2, 0.8, 1.42, 18, 1.0, 0.9, 0.9);
    tubeDefs.push({ pts: left.pts, radii: radiiProfile(left.ts, 0.022, 0.068, 0.45) });
    const right = spiralPath(0.29, 0.015, 0.025, 0.2, Math.PI - 0.8, -1.42, 18, 1.0, 0.9, 0.9);
    tubeDefs.push({ pts: right.pts, radii: radiiProfile(right.ts, 0.022, 0.068, 0.45) });
    const center = spiralPath(0.0, 0.045, 0.02, 0.155, -Math.PI / 2, 1.25, 14, 1.0, 0.95, 0.9);
    tubeDefs.push({ pts: center.pts, radii: radiiProfile(center.ts, 0.02, 0.06, 0.42) });
  } else {
    const main = spiralPath(-0.12, 0.09, 0.028, 0.22, 0.2, 1.8, 22, 1.06, 0.9, 0.9);
    tubeDefs.push({ pts: main.pts, radii: radiiProfile(main.ts, 0.025, 0.074, 0.45) });
    const tailPts = [
      [0.06, 0.24], [0.2, 0.27], [0.36, 0.2], [0.5, 0.06], [0.6, -0.08],
      [0.57, -0.2], [0.46, -0.23], [0.37, -0.15], [0.41, -0.06],
    ];
    tubeDefs.push({ pts: tailPts, radii: [0.08, 0.078, 0.073, 0.066, 0.058, 0.05, 0.042, 0.033, 0.024] });
    const small = spiralPath(-0.42, -0.01, 0.02, 0.13, 1.0, 1.35, 12, 1.0, 0.95, 0.95);
    tubeDefs.push({ pts: small.pts, radii: radiiProfile(small.ts, 0.02, 0.048, 0.45) });
  }

  const parts = [backing];
  for (const def of tubeDefs) {
    const { geometry } = buildCloudTube(sdf, def.pts, def.radii, {
      rings: Math.max(28, def.pts.length * 4),
      radial: 6,
    });
    parts.push(geometry);
  }
  const merged = mergeGeometries(parts, false);
  parts.forEach((g) => g !== merged && g.dispose());
  merged.computeBoundingBox();
  merged.computeBoundingSphere();
  return { geometry: merged, variant: kind };
}

/* -------------------------------------------------------------------------- */
/*  Public assembly                                                           */
/* -------------------------------------------------------------------------- */

export function createBase(materials) {
  const coreSdf = sdBaseCore;
  const coreGeometry = meshSDF({
    sdf: coreSdf,
    min: [-2.48, -0.08, -1.62],
    max: [2.48, 1.98, 1.82],
    cell: 0.08,
    uvScale: 0.34,
    uvOffset: [0.6, 2.7],
  });
  bakeSDFColors(coreGeometry, coreSdf, {
    aoDistances: [0.06, 0.13, 0.24, 0.4],
    aoStrength: 0.9,
    aoFloor: 0.38,
    exposure: 0.96,
    warmBias: 0.0,
  });

  const group = new THREE.Group();
  group.name = 'cloud-base';

  const core = new THREE.Mesh(coreGeometry, materials.bronze);
  core.name = 'cloud-base-core';
  core.castShadow = true;
  core.receiveShadow = true;
  group.add(core);

  const variantGeometries = {
    rose: buildCloudVariant('rose').geometry,
    twin: buildCloudVariant('twin').geometry,
    wave: buildCloudVariant('wave').geometry,
  };

  // [variant, x, y, z, scale, rotX, rotY, rotZ]
  const placements = [
    // Front lower row, facing the camera.
    ['rose', -1.6, 0.62, 1.07, 0.98, -0.1, -0.42, 0.04],
    ['twin', -0.93, 0.63, 1.36, 1.04, -0.1, -0.16, -0.04],
    ['rose', 0.0, 0.56, 1.43, 1.1, -0.08, 0.02, 0.02],
    ['wave', 0.8, 0.62, 1.36, 0.94, -0.1, 0.2, -0.08],
    ['twin', 1.6, 0.59, 1.08, 1.0, -0.1, 0.46, 0.05],
    // Small low accents that break up the bottom silhouette.
    ['twin', -0.47, 0.31, 1.49, 0.58, -0.16, -0.05, 0.0],
    ['rose', 1.2, 0.31, 1.46, 0.56, -0.18, 0.3, 0.08],
    // Sides (visible when orbiting).
    ['rose', -2.1, 0.52, 0.38, 0.9, -0.05, -1.15, 0.05],
    ['rose', 2.1, 0.5, 0.3, 0.86, -0.05, 1.15, -0.05],
    // Mid-level swirls tucked under the animals.
    ['twin', 0.34, 1.45, 0.22, 0.86, -0.32, -0.08, 0.0],
    ['rose', -1.55, 0.98, 0.77, 0.84, -0.1, -0.8, 0.05],
    ['twin', 1.8, 0.86, 0.44, 0.78, -0.1, 0.95, 0.0],
    ['rose', 0.56, 1.18, 0.51, 0.72, -0.15, 0.3, 0.06],
    ['wave', 0.98, 1.27, 0.42, 0.64, -0.16, 0.22, -0.06],
    // Back row, so the sculpture reads from every side.
    ['twin', -1.55, 0.62, -1.2, 1.0, -0.1, -2.65, 0.04],
    ['rose', -0.15, 0.7, -1.35, 1.06, -0.12, Math.PI - 0.05, 0.02],
    ['twin', 1.25, 0.64, -1.27, 0.98, -0.1, Math.PI - 0.62, -0.04],
    ['rose', -2.0, 0.54, -0.55, 0.84, -0.06, -2.5, 0.0],
    ['wave', 2.02, 0.54, -0.5, 0.82, -0.06, 2.5, 0.05],
    ['rose', -1.05, 1.08, -1.12, 0.82, -0.22, Math.PI + 0.18, 0.0],
    ['twin', -0.2, 1.58, -1.05, 0.84, -0.18, Math.PI + 0.12, 0.03],
    // Cloud scrolls lying on top of the high throne, visible while orbiting.
    ['rose', -0.25, 1.78, -0.47, 0.8, -1.22, -0.25, 0.05],
    ['twin', 0.55, 1.55, -0.58, 0.7, -1.05, 0.55, -0.05],
  ];

  // Bucket placements per variant and render them as three InstancedMeshes.
  // The scrolls are shallow reliefs; skipping their shadow pass keeps the
  // frame budget for the sheep and the cloud core.
  const buckets = { rose: [], twin: [], wave: [] };
  for (const [kind, x, y, z, scale, rx, ry, rz] of placements) {
    const matrix = new THREE.Matrix4().compose(
      new THREE.Vector3(x, y, z),
      new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz, 'YXZ')),
      new THREE.Vector3(scale, scale, scale),
    );
    buckets[kind].push(matrix);
  }
  let cloudTriangles = 0;
  for (const kind of Object.keys(buckets)) {
    const matrices = buckets[kind];
    if (!matrices.length) continue;
    const geometry = variantGeometries[kind];
    const instances = new THREE.InstancedMesh(geometry, materials.bronze, matrices.length);
    instances.name = `ruyi-clouds-${kind}`;
    for (let i = 0; i < matrices.length; i++) instances.setMatrixAt(i, matrices[i]);
    instances.instanceMatrix.needsUpdate = true;
    instances.castShadow = false;
    instances.receiveShadow = true;
    instances.frustumCulled = false;
    group.add(instances);
    cloudTriangles += (geometry.getAttribute('position').count / 3) * matrices.length;
  }

  let triangles = coreGeometry.getAttribute('position').count / 3 + cloudTriangles;
  return { group, triangles, variants: variantGeometries, coreMesh: core };
}
