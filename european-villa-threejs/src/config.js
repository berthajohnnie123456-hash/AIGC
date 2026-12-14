// 法式新古典宅邸 —— 尺寸、视角与样式解析数据
// 单位：米。建筑正面朝 +Z，地面为 Y = 0。

export const DIM = Object.freeze({
  W: 21.6,
  D: 12.8,
  halfW: 10.8,
  halfD: 6.4,

  baseY: 0.95,
  groundTop: 5.15,
  wallTop: 9.55,
  corniceTop: 10.45,
  roofMidY: 13.45,
  roofTopY: 14.2,

  roofEaveW: 22.8,
  roofEaveD: 14.0,
  roofMidW: 20.5,
  roofMidD: 11.7,
  roofTopW: 17.4,
  roofTopD: 8.6,

  pavHalfW: 3.9,
  pavDepth: 0.45,
  pavFront: 6.85,

  // 正立面两侧的弧形凸窗（圆柱面的一段）
  bowR: 4.6,
  bowA: 0.6,
  bowCx: 7.1,
  bowZc: 6.4 - 4.6 * Math.cos(0.6),

  // 右侧后段的半圆敞廊
  loggiaZ: -3.35,
  loggiaR: 3.8,
  loggiaA: 0.56,
  loggiaCx: 10.8 - 3.8 * Math.cos(0.56),

  fenceX: 13.85,
  fenceZ0: 10.3,
  fenceZ1: 28.4,
  gateZ: 15.8,
  fountainZ: 12.2,
  centerX: 0,
});

export const PALETTE = Object.freeze({
  ivory: '#E6DED0',
  slate: '#3D435E',
  iron: '#1E1F24',
  amber: '#F4B45F',
  boxwood: '#3E5738',
});

export const VIEWS = Object.freeze({
  front: {
    label: '正立面',
    pos: [0, 10.0, 34.2],
    target: [0, 6.45, 1.2],
    fov: 40,
  },
  threeQuarter: {
    label: '3/4 透视',
    pos: [22.0, 5.9, 26.4],
    target: [0.6, 7.3, 0.2],
    fov: 40,
  },
  rearSide: {
    label: '侧后视角',
    pos: [-23.8, 10.6, -26.3],
    target: [0.0, 6.9, -0.4],
    fov: 39,
  },
});

export const VIEW_ORDER = ['front', 'threeQuarter', 'rearSide'];

export const STYLE_ITEMS = [
  {
    id: 'mansard',
    no: '01',
    title: '孟莎屋顶与老虎窗',
    category: '屋顶 · 第五立面',
    summary: '陡坡石板 + 浅坡收顶，老虎窗穿出屋面。',
    body:
      '孟莎式折线屋顶是第二帝国时期巴黎宅邸的识别符号：下坡约 69° 争取阁楼空间，上坡约 26° 收束轮廓。两侧老虎窗以圆拱石套与弧形山花穿出深蓝灰石板屋面，竖向接缝肋条强化了屋面的挺拔感。',
    location: '屋顶两翼 · 正立面老虎窗与石板屋面',
    anchor: { pos: [-7.1, 12.3, 6.95], normal: [0, 0, 1] },
  },
  {
    id: 'fronton',
    no: '02',
    title: '卷涡山花与圆窗',
    category: '构图 · 中轴焦点',
    summary: '卷涡、半圆拱与圆窗叠成中央制高点。',
    body:
      '中央凸出体顶部以对称卷涡、半圆拱与圆形眼窗组成巴洛克式山花，高约 5 米，压在孟莎屋顶之前。它把正立面严格对称的横向展开，抬升为一个有明确中心的竖向焦点。',
    location: '正立面顶部中轴 · 圆窗与卷涡山花',
    anchor: { pos: [0, 14.64, 7.3], normal: [0, 0, 1] },
  },
  {
    id: 'portal',
    no: '03',
    title: '圆拱门廊与入口轴线',
    category: '门廊 · 仪式入口',
    summary: '石券、拱心石与退入式门扇围合暖光入口。',
    body:
      '中央圆拱门洞以多层石券、拱心石与巨柱式壁柱界定，门扇退入约 0.45 米，形成真实阴影。双扇玻璃门与上方扇形窗透出琥珀色室内光，把前庭中轴线的仪式感延续到门内。',
    location: '正立面底层中央 · 圆拱门廊与入口',
    anchor: { pos: [-1.86, 4.42, 7.08], normal: [0, 0, 1] },
  },
  {
    id: 'bow',
    no: '04',
    title: '弧形凸窗与铁艺阳台',
    category: '立面 · 光影体积',
    summary: '两层弧形凸窗，外挑铁艺阳台像黑色蕾丝。',
    body:
      '左右对称的两层弧形凸窗向外鼓出约 0.8 米，三扇圆拱窗沿弧面展开：中央宽、两侧窄。上层整圈铸铁栏杆以竖杆、矛尖与卷草环饰收边，下层设半高护窗栏，夜色中形成一圈精致的黑色蕾丝。',
    location: '正立面左右两翼 · 弧形凸窗与铁艺阳台',
    anchor: { pos: [-7.1, 7.55, 7.42], normal: [0, 0, 1] },
  },
  {
    id: 'order',
    no: '05',
    title: '巨柱式壁柱与叠层檐口',
    category: '柱式 · 石材线脚',
    summary: '贯通两层的壁柱与齿饰檐口建立秩序。',
    body:
      '贯通两层的方形壁柱以凹槽、柱础与卷涡柱头限定中央开间。主檐口叠涩挑出，檐下连续齿饰与腰线把长立面横向分层，配合象牙白石灰岩的细密砌缝，让体量显得庄重而不沉重。',
    location: '中央开间两侧 · 巨柱式壁柱与主檐口',
    anchor: { pos: [3.58, 9.82, 7.08], normal: [0, 0, 1] },
  },
  {
    id: 'loggia',
    no: '06',
    title: '转角圆廊与吊灯',
    category: '侧面 · 空间深度',
    summary: '半圆敞廊两层通高，环形吊灯点亮上层。',
    body:
      '右后侧以圆柱撑起两层半圆敞廊：下层通向门厅，上层是带铁艺栏板的观景阳台。一盏铁艺环形吊灯从顶板垂下，补全 3/4 视角里侧立面的进深与生活气息。',
    location: '建筑右侧后段 · 半圆敞廊与环形吊灯',
    anchor: { pos: [11.42, 8.2, -3.35], normal: [1, 0, 0] },
  },
  {
    id: 'garden',
    no: '07',
    title: '三段式前庭轴线',
    category: '景观 · 喷泉与灯',
    summary: '喷泉—台阶—门廊沿中轴依次展开。',
    body:
      '前庭以喷泉、台阶、门廊构成三段式中轴，两侧镜像布置修剪球形灌木、白花花坛、复古路灯与黑铁栏杆。暖色路灯与窗光把建筑的光晕延伸到地面，水面细波与喷泉水珠提供克制的动态。',
    location: '前庭中轴 · 喷泉、台阶与两侧花坛',
    anchor: { pos: [0, 3.05, 12.2], normal: [0, 0, 1] },
  },
];

export const STYLE_ITEM_BY_ID = Object.fromEntries(STYLE_ITEMS.map((s) => [s.id, s]));

// 黄昏 / 白天 两套氛围参数
export const MOODS = {
  dusk: {
    skyTop: '#0f1b32',
    skyMid: '#3f517a',
    skyHorizon: '#cf8e6b',
    skyBottom: '#2d2b34',
    fog: '#57546a',
    fogDensity: 0.006,
    hemiSky: '#7f95d2',
    hemiGround: '#3b302c',
    hemiIntensity: 0.52,
    sunColor: '#ffcaa0',
    sunIntensity: 1.88,
    sunPos: [-27, 17, 30],
    fillColor: '#6f88d9',
    fillIntensity: 0.3,
    fillPos: [24, 16, -22],
    envIntensity: 0.32,
    exposure: 0.96,
    windowEmissive: 1.22,
    windowColor: '#fff2df',
    windowEmissiveColor: '#ffd29a',
    lampEmissive: 2.9,
    lampLight: 15,
    sconceEmissive: 2.0,
    bulbEmissive: 2.9,
    bloomStrength: 0.24,
    bloomThreshold: 0.86,
    waterColor: '#1d4652',
    windowLight: 5.0,
  },
  day: {
    skyTop: '#3268ad',
    skyMid: '#7fb0e2',
    skyHorizon: '#e7d9c4',
    skyBottom: '#93a898',
    fog: '#bccbd8',
    fogDensity: 0.0035,
    hemiSky: '#c0d9ff',
    hemiGround: '#6e6355',
    hemiIntensity: 0.92,
    sunColor: '#fff1dc',
    sunIntensity: 2.35,
    sunPos: [-28, 36, 26],
    fillColor: '#c4dcff',
    fillIntensity: 0.52,
    fillPos: [26, 22, -20],
    envIntensity: 0.5,
    exposure: 0.9,
    windowEmissive: 0.08,
    windowColor: '#d9cdbd',
    windowEmissiveColor: '#d6c5ab',
    lampEmissive: 0.12,
    lampLight: 0,
    sconceEmissive: 0.12,
    bulbEmissive: 0.16,
    bloomStrength: 0.05,
    bloomThreshold: 0.94,
    waterColor: '#356f7b',
    windowLight: 0,
  },
};
