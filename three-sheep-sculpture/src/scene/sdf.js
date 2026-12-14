import * as THREE from 'three';

/* -------------------------------------------------------------------------- */
/*  Scalar helpers                                                            */
/* -------------------------------------------------------------------------- */

export const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
export const saturate = (v) => (v < 0 ? 0 : v > 1 ? 1 : v);
export const mix = (a, b, t) => a + (b - a) * t;
export const smoothstep = (edge0, edge1, x) => {
  const t = saturate((x - edge0) / (edge1 - edge0));
  return t * t * (3 - 2 * t);
};

/* -------------------------------------------------------------------------- */
/*  Signed distance primitives (negative inside, positive outside)            */
/* -------------------------------------------------------------------------- */

export function sdSphere(x, y, z, cx, cy, cz, r) {
  const dx = x - cx;
  const dy = y - cy;
  const dz = z - cz;
  return Math.sqrt(dx * dx + dy * dy + dz * dz) - r;
}

/** Inigo Quilez's good approximation for a solid ellipsoid. */
export function sdEllipsoid(x, y, z, cx, cy, cz, rx, ry, rz) {
  const px = (x - cx) / rx;
  const py = (y - cy) / ry;
  const pz = (z - cz) / rz;
  const k0 = Math.sqrt(px * px + py * py + pz * pz);
  if (k0 < 1e-6) return -Math.min(rx, ry, rz);
  const ax = px / rx;
  const ay = py / ry;
  const az = pz / rz;
  const k1 = Math.sqrt(ax * ax + ay * ay + az * az);
  return (k0 * (k0 - 1)) / k1;
}

export function sdCapsule(x, y, z, ax, ay, az, bx, by, bz, r) {
  const pax = x - ax;
  const pay = y - ay;
  const paz = z - az;
  const bax = bx - ax;
  const bay = by - ay;
  const baz = bz - az;
  const denom = bax * bax + bay * bay + baz * baz;
  const h = denom > 1e-12 ? clamp((pax * bax + pay * bay + paz * baz) / denom, 0, 1) : 0;
  const dx = pax - bax * h;
  const dy = pay - bay * h;
  const dz = paz - baz * h;
  return Math.sqrt(dx * dx + dy * dy + dz * dz) - r;
}

/** Tapered capsule between two spheres: radius r1 at a, r2 at b. */
export function sdRoundCone(x, y, z, ax, ay, az, bx, by, bz, r1, r2) {
  const bax = bx - ax;
  const bay = by - ay;
  const baz = bz - az;
  const l2 = bax * bax + bay * bay + baz * baz;
  const rr = r1 - r2;
  const a2 = l2 - rr * rr;
  const il2 = 1 / l2;
  const pax = x - ax;
  const pay = y - ay;
  const paz = z - az;
  const yv = pax * bax + pay * bay + paz * baz;
  const zv = yv - l2;
  const xvx = pax * l2 - bax * yv;
  const xvy = pay * l2 - bay * yv;
  const xvz = paz * l2 - baz * yv;
  const x2 = xvx * xvx + xvy * xvy + xvz * xvz;
  const y2 = yv * yv * l2;
  const z2 = zv * zv * l2;
  const k = Math.sign(rr) * rr * rr * x2;
  const sy = yv < 0 ? -1 : 1;
  const sz = zv < 0 ? -1 : 1;
  if (sz * a2 * z2 > k) return Math.sqrt(x2 + z2) * il2 - r2;
  if (sy * a2 * y2 < k) return Math.sqrt(x2 + y2) * il2 - r1;
  return (Math.sqrt(x2 * a2 * il2) + yv * rr) * il2 - r1;
}

/** Smooth union (polynomial). */
export function smin(a, b, k) {
  const h = Math.max(k - Math.abs(a - b), 0) / k;
  return Math.min(a, b) - h * h * k * 0.25;
}

/** Smooth subtraction: remove b from a. */
export function smax(a, b, k) {
  return -smin(-a, -b, k);
}

export function smoothSubtract(a, b, k) {
  return -smin(-a, b, k);
}

/* -------------------------------------------------------------------------- */
/*  Rigid frames                                                              */
/*  Forward matrix R = Ry(yaw) * Rz(pitch) * Rx(roll).                         */
/*  In local space +X is forward, +Y is up, +Z is the animal's right flank.    */
/* -------------------------------------------------------------------------- */

export function makeFrame(cx, cy, cz, yaw = 0, pitch = 0, roll = 0) {
  const cyaw = Math.cos(yaw);
  const syaw = Math.sin(yaw);
  const cp = Math.cos(pitch);
  const sp = Math.sin(pitch);
  const cr = Math.cos(roll);
  const sr = Math.sin(roll);

  // R = Ry * Rz * Rx (row-major)
  const m00 = cyaw * cp;
  const m01 = -cyaw * sp * cr + syaw * sr;
  const m02 = cyaw * sp * sr + syaw * cr;
  const m10 = sp;
  const m11 = cp * cr;
  const m12 = -cp * sr;
  const m20 = -syaw * cp;
  const m21 = syaw * sp * cr + cyaw * sr;
  const m22 = -syaw * sp * sr + cyaw * cr;

  return {
    cx, cy, cz,
    m00, m01, m02, m10, m11, m12, m20, m21, m22,
    // Inverse = transpose
    i00: m00, i01: m10, i02: m20,
    i10: m01, i11: m11, i12: m21,
    i20: m02, i21: m12, i22: m22,
    toWorld(x, y, z, out = [0, 0, 0]) {
      out[0] = cx + m00 * x + m01 * y + m02 * z;
      out[1] = cy + m10 * x + m11 * y + m12 * z;
      out[2] = cz + m20 * x + m21 * y + m22 * z;
      return out;
    },
  };
}

export function frameToLocal(frame, px, py, pz, out = [0, 0, 0]) {
  const dx = px - frame.cx;
  const dy = py - frame.cy;
  const dz = pz - frame.cz;
  out[0] = frame.i00 * dx + frame.i01 * dy + frame.i02 * dz;
  out[1] = frame.i10 * dx + frame.i11 * dy + frame.i12 * dz;
  out[2] = frame.i20 * dx + frame.i21 * dy + frame.i22 * dz;
  return out;
}

/* -------------------------------------------------------------------------- */
/*  Noise                                                                     */
/* -------------------------------------------------------------------------- */

function hash3(ix, iy, iz) {
  let h = Math.imul(ix | 0, 374761393) ^ Math.imul(iy | 0, 668265263) ^ Math.imul(iz | 0, 1274126177);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967295;
}

/** Smooth value noise in [0, 1]. */
export function valueNoise3(x, y, z) {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const iz = Math.floor(z);
  let fx = x - ix;
  let fy = y - iy;
  let fz = z - iz;
  fx = fx * fx * (3 - 2 * fx);
  fy = fy * fy * (3 - 2 * fy);
  fz = fz * fz * (3 - 2 * fz);

  const n000 = hash3(ix, iy, iz);
  const n100 = hash3(ix + 1, iy, iz);
  const n010 = hash3(ix, iy + 1, iz);
  const n110 = hash3(ix + 1, iy + 1, iz);
  const n001 = hash3(ix, iy, iz + 1);
  const n101 = hash3(ix + 1, iy, iz + 1);
  const n011 = hash3(ix, iy + 1, iz + 1);
  const n111 = hash3(ix + 1, iy + 1, iz + 1);

  const nx00 = n000 + (n100 - n000) * fx;
  const nx10 = n010 + (n110 - n010) * fx;
  const nx01 = n001 + (n101 - n001) * fx;
  const nx11 = n011 + (n111 - n011) * fx;
  const nxy0 = nx00 + (nx10 - nx00) * fy;
  const nxy1 = nx01 + (nx11 - nx01) * fy;
  return nxy0 + (nxy1 - nxy0) * fz;
}

export function fbm3(x, y, z, octaves = 3) {
  let amp = 0.5;
  let freq = 1;
  let sum = 0;
  let norm = 0;
  for (let o = 0; o < octaves; o++) {
    sum += amp * valueNoise3(x * freq, y * freq, z * freq);
    norm += amp;
    amp *= 0.5;
    freq *= 2.03;
  }
  return sum / norm;
}

/* -------------------------------------------------------------------------- */
/*  Palette helpers                                                           */
/* -------------------------------------------------------------------------- */

const srgb = (hex) => new THREE.Color(hex); // Color(hex) converts sRGB -> linear working space

export const BRONZE_PALETTE = {
  deep: srgb(0x1f1109),
  dark: srgb(0x362012),
  mid: srgb(0x624128),
  warm: srgb(0x7f5735),
  light: srgb(0xa27a50),
  glint: srgb(0xbd9869),
};

/* -------------------------------------------------------------------------- */
/*  Marching tetrahedra                                                       */
/* -------------------------------------------------------------------------- */

// Kuhn triangulation of a cube into 6 tetrahedra (corner order: 000,100,010,001,110,101,011,111)
const TETS = [
  [0, 1, 4, 7],
  [0, 1, 5, 7],
  [0, 2, 4, 7],
  [0, 2, 6, 7],
  [0, 3, 5, 7],
  [0, 3, 6, 7],
];

/**
 * Mesh a signed distance function with marching tetrahedra.
 * Returns a non-indexed BufferGeometry with position, normal and box-projected uv.
 */
export function meshSDF({ sdf, min, max, cell, uvScale = 0.55, uvOffset = [0, 0] }) {
  const nx = Math.max(2, Math.ceil((max[0] - min[0]) / cell));
  const ny = Math.max(2, Math.ceil((max[1] - min[1]) / cell));
  const nz = Math.max(2, Math.ceil((max[2] - min[2]) / cell));
  const dx = (max[0] - min[0]) / nx;
  const dy = (max[1] - min[1]) / ny;
  const dz = (max[2] - min[2]) / nz;
  const sx = nx + 1;
  const sy = ny + 1;
  const sz = nz + 1;
  const total = sx * sy * sz;

  const values = new Float32Array(total);
  for (let k = 0, o = 0; k < sz; k++) {
    const z = min[2] + k * dz;
    for (let j = 0; j < sy; j++) {
      const y = min[1] + j * dy;
      for (let i = 0; i < sx; i++, o++) values[o] = sdf(min[0] + i * dx, y, z);
    }
  }

  const gx = new Float32Array(total);
  const gy = new Float32Array(total);
  const gz = new Float32Array(total);
  const strideX = 1;
  const strideY = sx;
  const strideZ = sx * sy;
  for (let k = 0; k < sz; k++) {
    for (let j = 0; j < sy; j++) {
      for (let i = 0; i < sx; i++) {
        const o = i + sx * j + strideZ * k;
        const i0 = i > 0 ? o - 1 : o;
        const i1 = i < nx ? o + 1 : o;
        const j0 = j > 0 ? o - strideY : o;
        const j1 = j < ny ? o + strideY : o;
        const k0 = k > 0 ? o - strideZ : o;
        const k1 = k < nz ? o + strideZ : o;
        const iSpan = i > 0 && i < nx ? 2 : 1;
        const jSpan = j > 0 && j < ny ? 2 : 1;
        const kSpan = k > 0 && k < nz ? 2 : 1;
        gx[o] = (values[i1] - values[i0]) / (iSpan * dx);
        gy[o] = (values[j1] - values[j0]) / (jSpan * dy);
        gz[o] = (values[k1] - values[k0]) / (kSpan * dz);
      }
    }
  }

  const positions = [];
  const normals = [];
  const cornerVals = new Float32Array(8);
  // crossing cache: keyed by edge (a*8+b), value = {x,y,z,nx,ny,nz}
  const crossings = new Array(64).fill(null);
  const inside = new Int32Array(4);
  const outside = new Int32Array(4);
  let baseX = 0;
  let baseY = 0;
  let baseZ = 0;

  function crossing(ia, ib, va, vb) {
    const ca = ia.corner;
    const cb = ib.corner;
    const key = ca < cb ? ca * 8 + cb : cb * 8 + ca;
    let c = crossings[key];
    if (c) return c;
    const t = va / (va - vb);
    const ax = baseX + ia.x * dx;
    const ay = baseY + ia.y * dy;
    const az = baseZ + ia.z * dz;
    const bx = baseX + ib.x * dx;
    const by = baseY + ib.y * dy;
    const bz = baseZ + ib.z * dz;
    let nxv = gx[ia.idx] + (gx[ib.idx] - gx[ia.idx]) * t;
    let nyv = gy[ia.idx] + (gy[ib.idx] - gy[ia.idx]) * t;
    let nzv = gz[ia.idx] + (gz[ib.idx] - gz[ia.idx]) * t;
    const len = Math.sqrt(nxv * nxv + nyv * nyv + nzv * nzv) || 1;
    nxv /= len;
    nyv /= len;
    nzv /= len;
    c = { x: ax + (bx - ax) * t, y: ay + (by - ay) * t, z: az + (bz - az) * t, nx: nxv, ny: nyv, nz: nzv };
    crossings[key] = c;
    return c;
  }

  function emitTri(a, b, c) {
    // Orient so the face normal agrees with the SDF gradient (outward).
    const ux = b.x - a.x, uy = b.y - a.y, uz = b.z - a.z;
    const vx = c.x - a.x, vy = c.y - a.y, vz = c.z - a.z;
    const fx = uy * vz - uz * vy;
    const fy = uz * vx - ux * vz;
    const fz = ux * vy - uy * vx;
    if (fx * fx + fy * fy + fz * fz < 1e-18) return;
    const nxAvg = a.nx + b.nx + c.nx;
    const nyAvg = a.ny + b.ny + c.ny;
    const nzAvg = a.nz + b.nz + c.nz;
    if (fx * nxAvg + fy * nyAvg + fz * nzAvg >= 0) {
      positions.push(a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z);
      normals.push(a.nx, a.ny, a.nz, b.nx, b.ny, b.nz, c.nx, c.ny, c.nz);
    } else {
      positions.push(a.x, a.y, a.z, c.x, c.y, c.z, b.x, b.y, b.z);
      normals.push(a.nx, a.ny, a.nz, c.nx, c.ny, c.nz, b.nx, b.ny, b.nz);
    }
  }

  // Corner descriptors reused across cubes.
  const cornerOffsets = [
    [0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1],
    [1, 1, 0], [1, 0, 1], [0, 1, 1], [1, 1, 1],
  ];
  const cornerInfo = cornerOffsets.map(([ox, oy, oz], corner) => ({ corner, x: ox, y: oy, z: oz, idx: 0 }));

  for (let k = 0; k < nz; k++) {
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        const o000 = i + sx * j + strideZ * k;
        baseX = min[0] + i * dx;
        baseY = min[1] + j * dy;
        baseZ = min[2] + k * dz;
        // Fill corners [000,100,010,001,110,101,011,111]
        cornerInfo[0].idx = o000;
        cornerInfo[1].idx = o000 + strideX;
        cornerInfo[2].idx = o000 + strideY;
        cornerInfo[3].idx = o000 + strideZ;
        cornerInfo[4].idx = o000 + strideX + strideY;
        cornerInfo[5].idx = o000 + strideX + strideZ;
        cornerInfo[6].idx = o000 + strideY + strideZ;
        cornerInfo[7].idx = o000 + strideX + strideY + strideZ;
        let neg = 0;
        for (let q = 0; q < 8; q++) {
          const v = values[cornerInfo[q].idx];
          cornerVals[q] = v;
          if (v < 0) neg++;
        }
        if (neg === 0 || neg === 8) continue;

        for (let ti = 0; ti < 6; ti++) {
          const tet = TETS[ti];
          let inCount = 0;
          let outCount = 0;
          for (let q = 0; q < 4; q++) {
            const vi = tet[q];
            if (cornerVals[vi] < 0) inside[inCount++] = vi;
            else outside[outCount++] = vi;
          }
          if (inCount === 0 || inCount === 4) continue;
          if (inCount === 1) {
            const a = inside[0];
            const c1 = crossing(cornerInfo[a], cornerInfo[outside[0]], cornerVals[a], cornerVals[outside[0]]);
            const c2 = crossing(cornerInfo[a], cornerInfo[outside[1]], cornerVals[a], cornerVals[outside[1]]);
            const c3 = crossing(cornerInfo[a], cornerInfo[outside[2]], cornerVals[a], cornerVals[outside[2]]);
            emitTri(c1, c2, c3);
          } else if (inCount === 3) {
            const d = outside[0];
            const c1 = crossing(cornerInfo[inside[0]], cornerInfo[d], cornerVals[inside[0]], cornerVals[d]);
            const c2 = crossing(cornerInfo[inside[1]], cornerInfo[d], cornerVals[inside[1]], cornerVals[d]);
            const c3 = crossing(cornerInfo[inside[2]], cornerInfo[d], cornerVals[inside[2]], cornerVals[d]);
            emitTri(c1, c2, c3);
          } else {
            const a = inside[0], b = inside[1], c = outside[0], d = outside[1];
            const ac = crossing(cornerInfo[a], cornerInfo[c], cornerVals[a], cornerVals[c]);
            const ad = crossing(cornerInfo[a], cornerInfo[d], cornerVals[a], cornerVals[d]);
            const bd = crossing(cornerInfo[b], cornerInfo[d], cornerVals[b], cornerVals[d]);
            const bc = crossing(cornerInfo[b], cornerInfo[c], cornerVals[b], cornerVals[c]);
            emitTri(ac, ad, bd);
            emitTri(ac, bd, bc);
          }
        }
        // Reset the tiny crossing cache for this cube.
        crossings.fill(null);
      }
    }
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(positions), 3));
  geometry.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(normals), 3));
  applyBoxUV(geometry, uvScale, uvOffset);
  geometry.computeBoundingBox();
  geometry.computeBoundingSphere();
  return geometry;
}

/** Box-projected UVs so tiling grain textures work without a UV unwrap. */
export function applyBoxUV(geometry, scale = 0.55, offset = [0, 0]) {
  const pos = geometry.getAttribute('position');
  const nor = geometry.getAttribute('normal');
  const uvs = new Float32Array(pos.count * 2);
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const ax = Math.abs(nor.getX(i)), ay = Math.abs(nor.getY(i)), az = Math.abs(nor.getZ(i));
    let u, v;
    if (ax >= ay && ax >= az) {
      u = z * scale + offset[0];
      v = y * scale + offset[1];
    } else if (ay >= az) {
      u = x * scale + offset[0];
      v = z * scale + offset[1];
    } else {
      u = x * scale + offset[0];
      v = y * scale + offset[1];
    }
    uvs[i * 2] = u;
    uvs[i * 2 + 1] = v;
  }
  geometry.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
}

/* -------------------------------------------------------------------------- */
/*  Patina colour baking                                                      */
/* -------------------------------------------------------------------------- */

function readPalette(palette = BRONZE_PALETTE) {
  return {
    deep: palette.deep || BRONZE_PALETTE.deep,
    dark: palette.dark || BRONZE_PALETTE.dark,
    mid: palette.mid || BRONZE_PALETTE.mid,
    warm: palette.warm || BRONZE_PALETTE.warm,
    light: palette.light || BRONZE_PALETTE.light,
    glint: palette.glint || BRONZE_PALETTE.glint,
  };
}

function patinaColor(x, y, z, ao, palette, options, out) {
  const n1 = fbm3(x * 1.35 + 4.2, y * 1.35 + 1.7, z * 1.35 + 9.3, 3);
  const n2 = fbm3(x * 4.1 + 17.1, y * 4.1 + 2.3, z * 4.1 + 6.8, 2);
  const n3 = valueNoise3(x * 15.0, y * 15.0, z * 15.0);
  const patina = saturate((n1 - 0.36) * 1.75 + (n2 - 0.5) * 0.28);
  const glint = saturate((n3 - 0.6) * 2.6) * 0.16;

  // Base bronze tone: dark umber in patina, warm bronze elsewhere.
  const r0 = mix(palette.mid.r, palette.dark.r, patina * 0.68);
  const g0 = mix(palette.mid.g, palette.dark.g, patina * 0.68);
  const b0 = mix(palette.mid.b, palette.dark.b, patina * 0.68);
  const warmth = saturate((fbm3(x * 0.8 + 31.0, y * 0.8 + 12.0, z * 0.8 + 3.0, 2) - 0.34) * 1.55
    + (options.warmBias || 0));
  let r = mix(r0, palette.warm.r, warmth * 0.46);
  let g = mix(g0, palette.warm.g, warmth * 0.46);
  let b = mix(b0, palette.warm.b, warmth * 0.46);

  // Raised, polished zones catch more light.
  const exposed = saturate((ao - 0.55) / 0.45);
  r = mix(r, palette.light.r, exposed * 0.27 + glint * 0.2);
  g = mix(g, palette.light.g, exposed * 0.27 + glint * 0.2);
  b = mix(b, palette.light.b, exposed * 0.27 + glint * 0.2);

  // Crevices collect dark oxidation.
  const cavity = 1 - ao;
  const shade = mix(1, 0.42, Math.pow(cavity, 0.85));
  const deepMix = saturate((cavity - 0.55) * 1.8) * 0.34;
  r = mix(r * shade, palette.deep.r, deepMix);
  g = mix(g * shade, palette.deep.g, deepMix);
  b = mix(b * shade, palette.deep.b, deepMix);

  const exposure = options.exposure || 1.0;
  out[0] = r * exposure;
  out[1] = g * exposure;
  out[2] = b * exposure;
  return out;
}

/**
 * Bake cavity darkening + mottled bronze patina into vertex colours.
 * AO is evaluated directly against the SDF along the surface normal.
 */
export function bakeSDFColors(geometry, sdf, options = {}) {
  const palette = readPalette(options.palette);
  const pos = geometry.getAttribute('position');
  const nor = geometry.getAttribute('normal');
  const colors = new Float32Array(pos.count * 3);
  const aoDistances = options.aoDistances || [0.035, 0.075, 0.14, 0.24];
  const aoStrength = options.aoStrength ?? 0.85;
  const aoFloor = options.aoFloor ?? 0.42;
  const tmp = [0, 0, 0];
  // Marching tetrahedra emits unshared vertices. Bake each surface point once
  // and reuse its colour for coincident vertices to avoid redundant SDF samples.
  const cache = new Map();
  const QUANT = 12000;

  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const key = `${Math.round(x * QUANT)}_${Math.round(y * QUANT)}_${Math.round(z * QUANT)}`;
    const cached = cache.get(key);
    if (cached) {
      colors[i * 3] = cached[0];
      colors[i * 3 + 1] = cached[1];
      colors[i * 3 + 2] = cached[2];
      continue;
    }
    const nx = nor.getX(i), ny = nor.getY(i), nz = nor.getZ(i);
    let cavity = 0;
    for (let s = 0; s < aoDistances.length; s++) {
      const dist = aoDistances[s];
      const d = sdf(x + nx * dist, y + ny * dist, z + nz * dist);
      cavity += 1 - saturate(d / dist);
    }
    cavity /= aoDistances.length;
    const ao = 1 - saturate(cavity * aoStrength);
    patinaColor(x, y, z, ao, palette, options, tmp);
    const entry = [tmp[0], tmp[1], tmp[2]];
    cache.set(key, entry);
    colors[i * 3] = entry[0];
    colors[i * 3 + 1] = entry[1];
    colors[i * 3 + 2] = entry[2];
  }
  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));
}

/** Vertex colours for tube geometry (horns / cloud scrolls) without SDF AO. */
export function bakeTubeColors(geometry, options = {}) {
  const palette = readPalette(options.palette);
  const pos = geometry.getAttribute('position');
  const colors = new Float32Array(pos.count * 3);
  const ridge = options.ridgeFactor ? geometry.getAttribute(options.ridgeFactor) : null;
  const tmp = [0, 0, 0];
  const baseAo = options.baseAo ?? 0.86;
  const exposure = options.exposure || 1.0;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    let ao = baseAo;
    if (ridge) {
      const r = ridge.getX(i); // 0 = valley, 1 = crest
      ao = mix(options.ridgeValleyAo ?? 0.62, baseAo, r);
    }
    if (options.aoArray) ao *= options.aoArray[i];
    patinaColor(x, y, z, ao, palette, options, tmp);
    colors[i * 3] = tmp[0] * exposure;
    colors[i * 3 + 1] = tmp[1] * exposure;
    colors[i * 3 + 2] = tmp[2] * exposure;
  }
  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));
}

/** Gamma-safe multiply of existing vertex colours (used for extra AO passes). */
export function multiplyVertexColors(geometry, factorArray) {
  const col = geometry.getAttribute('color');
  if (!col) return;
  for (let i = 0; i < col.count; i++) {
    const f = factorArray[i];
    col.setXYZ(i, col.getX(i) * f, col.getY(i) * f, col.getZ(i) * f);
  }
  col.needsUpdate = true;
}
