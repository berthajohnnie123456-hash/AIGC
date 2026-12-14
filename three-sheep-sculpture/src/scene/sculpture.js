import * as THREE from 'three';
import { createBigRam, createLyingEwe, createSmallLamb } from './sheep.js';
import { createBase } from './clouds.js';

function yieldToBrowser() {
  return new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve, 0)));
}

/**
 * Assemble the complete turntable group.
 * Every part is generated procedurally at runtime from signed distance fields
 * and parametric tube sweeps — there are no external models or textures.
 */
export async function buildSculpture(materials, { onProgress } = {}) {
  const turntable = new THREE.Group();
  turntable.name = 'sanyang-sculpture';
  const report = (label, detail) => {
    if (onProgress) onProgress(label, detail);
  };
  const pause = async (label) => {
    await yieldToBrowser();
    report(label);
    await yieldToBrowser();
  };

  report('正在铸造公羊…');
  await yieldToBrowser();
  const big = createBigRam(materials);
  turntable.add(big.group);
  await pause('正在铺展祥云…');

  const base = createBase(materials);
  turntable.add(base.group);
  await pause('正在唤醒卧羊…');

  const ewe = createLyingEwe(materials);
  turntable.add(ewe.group);
  await pause('正在点亮小羊…');

  const lamb = createSmallLamb(materials);
  turntable.add(lamb.group);

  const stats = {
    bigRam: Math.round(big.triangles),
    lyingEwe: Math.round(ewe.triangles),
    smallLamb: Math.round(lamb.triangles),
    cloudBase: Math.round(base.triangles),
    total: Math.round(big.triangles + ewe.triangles + lamb.triangles + base.triangles),
  };

  turntable.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(turntable);

  return { turntable, stats, bounds };
}
