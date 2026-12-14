import * as THREE from 'three';

/**
 * 全部 PBR 材质集中创建，便于日夜切换时统一调整发光强度与线框状态。
 * 所有贴图都是本地画布程序化生成，不请求任何外部资源。
 */
export function createMaterials(textures) {
  const all = [];
  const register = (mat, extra = {}) => {
    Object.assign(mat.userData, extra);
    mat.userData.baseWireframe = false;
    all.push(mat);
    return mat;
  };

  const std = (params, extra) => register(new THREE.MeshStandardMaterial(params), extra);

  /* ---------- 石材 ---------- */
  const wall = std(
    {
      map: textures.limestone,
      bumpMap: textures.limestone,
      bumpScale: 0.028,
      color: 0xf2ece1,
      roughness: 0.9,
      metalness: 0.0,
    },
    { label: 'limestone-wall' },
  );
  const wallSmooth = std(
    { color: 0xe9e1d3, roughness: 0.86, metalness: 0.0 },
    { label: 'limestone-smooth' },
  );
  const stoneTrim = std(
    { color: 0xf0e9dc, roughness: 0.8, metalness: 0.0 },
    { label: 'stone-trim' },
  );
  const stoneLight = std(
    { color: 0xf6f1e7, roughness: 0.76, metalness: 0.0 },
    { label: 'stone-light' },
  );
  const stoneCarved = std(
    { color: 0xe2d9c8, roughness: 0.84, metalness: 0.0 },
    { label: 'stone-carved' },
  );
  const stoneShade = std(
    { color: 0xb8ae9c, roughness: 0.9, metalness: 0.0 },
    { label: 'stone-shade' },
  );
  const plinthMat = std(
    { color: 0x9d978b, roughness: 0.93, metalness: 0.0 },
    { label: 'plinth' },
  );
  const plinthDark = std(
    { color: 0x77726a, roughness: 0.95, metalness: 0.0 },
    { label: 'plinth-dark' },
  );
  const terracotta = std(
    { color: 0x9c5c3d, roughness: 0.88, metalness: 0.0 },
    { label: 'terracotta' },
  );

  /* ---------- 屋面 ---------- */
  const roof = std(
    {
      map: textures.slate,
      bumpMap: textures.slate,
      bumpScale: 0.045,
      color: 0xf0f1ff,
      roughness: 0.58,
      metalness: 0.18,
    },
    { label: 'slate-roof' },
  );
  const roofDark = std(
    { color: 0x252a3d, roughness: 0.62, metalness: 0.22 },
    { label: 'slate-dark' },
  );
  const roofRib = std(
    { color: 0x2a2f46, roughness: 0.46, metalness: 0.32 },
    { label: 'slate-rib' },
  );
  const roofEdge = std(
    { color: 0x1c2031, roughness: 0.5, metalness: 0.3 },
    { label: 'roof-edge' },
  );

  /* ---------- 金属与木作 ---------- */
  const iron = std(
    { color: 0x1b1c20, roughness: 0.44, metalness: 0.72 },
    { label: 'wrought-iron' },
  );
  const bronze = std(
    { color: 0x2a221c, roughness: 0.38, metalness: 0.68 },
    { label: 'dark-bronze' },
  );
  const brass = std(
    { color: 0xc7a05f, roughness: 0.28, metalness: 0.9 },
    { label: 'aged-brass' },
  );
  const wood = std(
    { color: 0x4c2e18, roughness: 0.56, metalness: 0.05 },
    { label: 'walnut' },
  );
  const woodDark = std(
    { color: 0x2c1a0e, roughness: 0.6, metalness: 0.05 },
    { label: 'walnut-dark' },
  );

  /* ---------- 窗玻璃（3 个暖光变体） ---------- */
  const windowMats = textures.windowScenes.map((tex, i) =>
    register(
      new THREE.MeshStandardMaterial({
        map: tex,
        emissiveMap: tex,
        emissive: new THREE.Color('#ffcf8c'),
        emissiveIntensity: 2.0,
        color: new THREE.Color('#fff2df'),
        roughness: 0.28,
        metalness: 0.06,
        envMapIntensity: 0.55,
      }),
      { label: `window-glow-${i}`, noWire: true },
    ),
  );

  /* ---------- 灯具发光材质 ---------- */
  const lampGlass = std(
    {
      color: 0xfff1d6,
      emissive: 0xffb766,
      emissiveIntensity: 3.8,
      roughness: 0.24,
      metalness: 0.0,
      transparent: true,
      opacity: 0.94,
    },
    { label: 'lamp-glass', noWire: true },
  );
  const sconceGlow = std(
    {
      color: 0xfff1d6,
      emissive: 0xffb561,
      emissiveIntensity: 3.2,
      roughness: 0.3,
      metalness: 0.0,
    },
    { label: 'sconce-glow', noWire: true },
  );
  const bulb = std(
    {
      color: 0xfff5df,
      emissive: 0xffc271,
      emissiveIntensity: 4.2,
      roughness: 0.3,
      metalness: 0.0,
    },
    { label: 'chandelier-bulb', noWire: true },
  );
  const ember = std(
    {
      color: 0xffd9a4,
      emissive: 0xff9e44,
      emissiveIntensity: 2.8,
      roughness: 0.4,
      metalness: 0.0,
    },
    { label: 'entry-glow', noWire: true },
  );

  /* ---------- 庭院与植物 ---------- */
  const pavers = std(
    {
      map: textures.pavers,
      bumpMap: textures.pavers,
      bumpScale: 0.035,
      color: 0xf4eee5,
      roughness: 0.86,
      metalness: 0.0,
    },
    { label: 'pavers' },
  );
  const paversDark = std(
    {
      map: textures.pavers,
      bumpMap: textures.pavers,
      bumpScale: 0.035,
      color: 0xa9a39b,
      roughness: 0.88,
      metalness: 0.0,
    },
    { label: 'pavers-border' },
  );
  const lawn = std(
    { map: textures.grass, color: 0xe7f0db, roughness: 1.0, metalness: 0.0 },
    { label: 'lawn' },
  );
  const groundMulch = std(
    { map: textures.mulch, color: 0xd8cbbd, roughness: 1.0, metalness: 0.0 },
    { label: 'mulch' },
  );
  const soil = std({ color: 0x2e251d, roughness: 1.0 }, { label: 'soil' });
  const leafDark = std({ color: 0x263c25, roughness: 0.95 }, { label: 'leaf-dark' });
  const leafMid = std({ color: 0x36522f, roughness: 0.93 }, { label: 'leaf-mid' });
  const leafLight = std({ color: 0x48683b, roughness: 0.92 }, { label: 'leaf-light' });
  const leafBackdrop = std({ color: 0x2c4937, roughness: 1.0 }, { label: 'backdrop-tree' });
  const leafBackdropLight = std({ color: 0x385843, roughness: 0.98 }, { label: 'backdrop-tree-light' });
  const hedge = std({ color: 0x2f482c, roughness: 0.96 }, { label: 'boxwood' });
  const trunk = std({ color: 0x4a392b, roughness: 0.96 }, { label: 'bark' });
  const flowerWhite = std(
    { color: 0xf6f2e7, roughness: 0.82, emissive: 0xfff0d0, emissiveIntensity: 0.06 },
    { label: 'flowers-white' },
  );
  const flowerBlush = std(
    { color: 0xecd3c8, roughness: 0.84, emissive: 0xffd9cc, emissiveIntensity: 0.04 },
    { label: 'flowers-blush' },
  );
  const flowerCore = std({ color: 0xd8b25e, roughness: 0.8 }, { label: 'flower-core' });

  /* ---------- 水景 ---------- */
  const water = register(
    new THREE.MeshPhysicalMaterial({
      color: new THREE.Color('#27525e'),
      roughness: 0.08,
      metalness: 0.0,
      transparent: true,
      opacity: 0.9,
      clearcoat: 1.0,
      clearcoatRoughness: 0.08,
      normalMap: textures.waterNormal,
      normalScale: new THREE.Vector2(0.42, 0.42),
      envMapIntensity: 1.25,
      side: THREE.DoubleSide,
    }),
    { label: 'fountain-water', noWire: true },
  );
  const waterJet = register(
    new THREE.MeshBasicMaterial({
      color: 0xd7ecff,
      transparent: true,
      opacity: 0.42,
      depthWrite: false,
      side: THREE.DoubleSide,
    }),
    { label: 'water-jet', noWire: true },
  );
  const droplet = register(
    new THREE.PointsMaterial({
      color: 0xe8f6ff,
      size: 0.075,
      map: textures.droplet,
      transparent: true,
      opacity: 0.86,
      depthWrite: false,
      sizeAttenuation: true,
      blending: THREE.AdditiveBlending,
    }),
    { label: 'water-droplets', noWire: true },
  );

  return {
    all,
    wall,
    wallSmooth,
    stoneTrim,
    stoneLight,
    stoneCarved,
    stoneShade,
    plinth: plinthMat,
    plinthDark,
    terracotta,
    roof,
    roofDark,
    roofRib,
    roofEdge,
    iron,
    bronze,
    brass,
    wood,
    woodDark,
    windowMats,
    lampGlass,
    sconceGlow,
    bulb,
    ember,
    pavers,
    paversDark,
    lawn,
    groundMulch,
    soil,
    leafDark,
    leafMid,
    leafLight,
    leafBackdrop,
    leafBackdropLight,
    hedge,
    trunk,
    flowerWhite,
    flowerBlush,
    flowerCore,
    water,
    waterJet,
    droplet,
    paverUV: 2.6,
    lawnUV: 8.0,
    slateUV: 1.9,
  };
}
