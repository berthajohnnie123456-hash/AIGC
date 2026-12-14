import * as THREE from 'three';
import { fbm3, saturate, valueNoise3 } from './sdf.js';

function makeCanvasTexture(size, fillPixel, anisotropy) {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  const image = ctx.createImageData(size, size);
  const data = image.data;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const i = (y * size + x) * 4;
      const [r, g, b] = fillPixel(x / size, y / size);
      data[i] = r;
      data[i + 1] = g;
      data[i + 2] = b;
      data[i + 3] = 255;
    }
  }
  ctx.putImageData(image, 0, 0);
  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.colorSpace = THREE.NoColorSpace;
  tex.anisotropy = anisotropy;
  tex.needsUpdate = true;
  return tex;
}

/**
 * Tiling, tileable-ish grain maps for cast bronze: slight pitting + waxed
 * brushed finish. UVs are box projected, so the texture repeats in object space.
 */
export function createBronzeTextures(renderer) {
  const size = 512;
  const aniso = Math.min(8, renderer.capabilities.getMaxAnisotropy());

  // Periodic noise sampling on a torus-like lattice keeps tiling seams invisible.
  const periodic = (u, v, scale, seed, octaves = 3) => {
    const a = u * Math.PI * 2;
    const b = v * Math.PI * 2;
    const x = Math.cos(a) * scale;
    const y = Math.sin(a) * scale;
    const z = Math.cos(b) * scale;
    const w = Math.sin(b) * scale;
    // 4D-ish blend of two 3D lattices; cheap and seamless enough for grain.
    const n1 = fbm3(x + seed, y + z * 0.5, w + z * 0.5, octaves);
    const n2 = fbm3(x - seed * 0.7 + 3.1, y - w * 0.5, z + 7.3, octaves);
    return (n1 + n2) * 0.5;
  };

  const roughness = makeCanvasTexture(size, (u, v) => {
    const broad = periodic(u, v, 3.2, 4.7, 3);
    const medium = periodic(u, v, 9.0, 11.3, 2);
    const fine = valueNoise3(u * 150, v * 150, 3.7);
    // Green channel drives roughness for MeshStandard/Physical materials.
    const value = saturate(0.64 + (broad - 0.5) * 0.5 + (medium - 0.5) * 0.34 + (fine - 0.5) * 0.18);
    const g = Math.round(value * 255);
    return [g, g, g];
  }, aniso);

  return { roughness };
}

export function createMaterials(renderer) {
  const textures = createBronzeTextures(renderer);

  // MeshStandardMaterial keeps the physically based bronze response while
  // staying light enough for real-time orbit and turntable playback.
  const bronze = new THREE.MeshStandardMaterial({
    color: 0xffffff,
    vertexColors: true,
    metalness: 0.86,
    roughness: 0.5,
    roughnessMap: textures.roughness,
    envMapIntensity: 0.82,
  });

  // Dark, polished bronze used for the eyes so they read under the brow.
  const eye = new THREE.MeshStandardMaterial({
    color: 0x2a170d,
    metalness: 0.9,
    roughness: 0.2,
    envMapIntensity: 1.05,
  });

  return { bronze, eye, textures };
}
