import * as THREE from 'three';
import { MOODS } from './config.js';
import { clamp } from './utils.js';

const COLOR_KEYS = [
  'skyTop', 'skyMid', 'skyHorizon', 'skyBottom', 'fog',
  'hemiSky', 'hemiGround', 'sunColor', 'fillColor',
  'windowColor', 'windowEmissiveColor', 'waterColor',
];
const NUM_KEYS = [
  'fogDensity', 'hemiIntensity', 'sunIntensity', 'fillIntensity',
  'envIntensity', 'exposure', 'windowEmissive', 'lampEmissive',
  'lampLight', 'sconceEmissive', 'bulbEmissive', 'bloomStrength',
  'bloomThreshold', 'windowLight',
];
const VEC_KEYS = ['sunPos', 'fillPos'];

const SKY_VERT = /* glsl */ `
  varying vec3 vDir;
  void main() {
    vDir = normalize(position);
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    gl_Position = projectionMatrix * mv;
    gl_Position.z = gl_Position.w; // 永远落在远平面，避免被裁剪
  }
`;

const SKY_FRAG = /* glsl */ `
  uniform vec3 uTop;
  uniform vec3 uMid;
  uniform vec3 uHorizon;
  uniform vec3 uBottom;
  uniform vec3 uGlow;
  uniform vec3 uGlowDir;
  varying vec3 vDir;
  void main() {
    vec3 d = normalize(vDir);
    float h = d.y;
    vec3 col = mix(uHorizon, uMid, smoothstep(0.0, 0.2, h));
    col = mix(col, uTop, smoothstep(0.12, 0.72, h));
    col = mix(uBottom, col, smoothstep(-0.14, 0.015, h));
    // 落日方向的暖色余晖
    float g = pow(max(dot(d, normalize(uGlowDir)), 0.0), 5.0);
    col += uGlow * g * 0.34;
    // 非常轻的抖动，避免渐变色带
    float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
    col += (n - 0.5) * 0.012;
    gl_FragColor = vec4(col, 1.0);
  }
`;

const ENV_FRAG = /* glsl */ `
  uniform vec3 uTop;
  uniform vec3 uHorizon;
  uniform vec3 uBottom;
  varying vec3 vDir;
  void main() {
    vec3 d = normalize(vDir);
    vec3 col = mix(uHorizon, uTop, smoothstep(0.0, 0.65, d.y));
    col = mix(uBottom, col, smoothstep(-0.22, 0.02, d.y));
    gl_FragColor = vec4(col, 1.0);
  }
`;

const ENV_VERT = /* glsl */ `
  varying vec3 vDir;
  void main() {
    vDir = normalize(position);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

/** 为 PBR 反射生成一张小的 PMREM 环境贴图（由渐变天空 + 柔光板组成） */
function makeEnvironmentTexture(renderer, mood, isDusk) {
  const envScene = new THREE.Scene();
  const skyMat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    uniforms: {
      uTop: { value: new THREE.Color(mood.skyTop) },
      uHorizon: { value: new THREE.Color(mood.skyHorizon) },
      uBottom: { value: new THREE.Color(mood.skyBottom) },
    },
    vertexShader: ENV_VERT,
    fragmentShader: ENV_FRAG,
  });
  const dom = new THREE.Mesh(new THREE.SphereGeometry(20, 32, 16), skyMat);
  envScene.add(dom);

  // 暖色 / 冷色柔光板，给玻璃、水面和金属一点可读的高光
  const addPanel = (color, w, h, pos, rotY = 0, rotX = 0) => {
    const mat = new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide });
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
    m.position.set(...pos);
    m.rotation.set(rotX, rotY, 0);
    envScene.add(m);
  };
  if (isDusk) {
    addPanel(new THREE.Color('#ffb06a').multiplyScalar(2.2), 10, 5, [-10, 5, 10], -0.7, 0.25);
    addPanel(new THREE.Color('#7f9cff').multiplyScalar(1.1), 10, 6, [11, 8, -8], 0.8, -0.2);
    addPanel(new THREE.Color('#ffd29a').multiplyScalar(1.3), 6, 3, [0, -2, 12], 0, 0.4);
  } else {
    addPanel(new THREE.Color('#fff2d8').multiplyScalar(1.6), 9, 6, [-10, 10, 9], -0.7, 0.3);
    addPanel(new THREE.Color('#cfe4ff').multiplyScalar(1.3), 12, 8, [10, 8, -6], 0.8, -0.25);
    addPanel(new THREE.Color('#d9c8a8').multiplyScalar(0.7), 14, 5, [0, -3, 10], 0, 0.5);
  }

  const pmrem = new THREE.PMREMGenerator(renderer);
  const rt = pmrem.fromScene(envScene, 0.035, 0.1, 60);
  pmrem.dispose();
  envScene.traverse((o) => {
    if (o.isMesh) {
      o.geometry.dispose();
      o.material.dispose();
    }
  });
  return rt.texture;
}

export function createAtmosphere(scene, renderer, ctx) {
  const { mats } = ctx;

  /* ---------- 天空穹顶 ---------- */
  const skyUniforms = {
    uTop: { value: new THREE.Color(MOODS.dusk.skyTop) },
    uMid: { value: new THREE.Color(MOODS.dusk.skyMid) },
    uHorizon: { value: new THREE.Color(MOODS.dusk.skyHorizon) },
    uBottom: { value: new THREE.Color(MOODS.dusk.skyBottom) },
    uGlow: { value: new THREE.Color('#ffb37a') },
    uGlowDir: { value: new THREE.Vector3(-0.55, 0.16, 0.82).normalize() },
  };
  const skyMat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
    uniforms: skyUniforms,
    vertexShader: SKY_VERT,
    fragmentShader: SKY_FRAG,
  });
  const sky = new THREE.Mesh(new THREE.SphereGeometry(260, 40, 24), skyMat);
  sky.name = 'sky-dome';
  sky.renderOrder = -20;
  sky.frustumCulled = false;
  scene.add(sky);

  scene.fog = new THREE.FogExp2(0x8b7a7e, 0.0032);

  /* ---------- 灯光 ---------- */
  const hemi = new THREE.HemisphereLight(0x8da0da, 0x4a3b34, 0.95);
  scene.add(hemi);

  const sun = new THREE.DirectionalLight(0xffb27a, 2.55);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.left = -27;
  sun.shadow.camera.right = 27;
  sun.shadow.camera.top = 24;
  sun.shadow.camera.bottom = -20;
  sun.shadow.camera.near = 1;
  sun.shadow.camera.far = 110;
  sun.shadow.bias = -0.00035;
  sun.shadow.normalBias = 0.04;
  sun.target.position.set(0, 5.2, 0);
  scene.add(sun);
  scene.add(sun.target);

  const fill = new THREE.DirectionalLight(0x7692e0, 0.55);
  fill.position.set(24, 16, -22);
  fill.target.position.set(0, 5, 0);
  scene.add(fill);
  scene.add(fill.target);

  /* ---------- 环境反射贴图 ---------- */
  const envDusk = makeEnvironmentTexture(renderer, MOODS.dusk, true);
  const envDay = makeEnvironmentTexture(renderer, MOODS.day, false);
  scene.environment = envDusk;

  /* ---------- 状态插值 ---------- */
  const cur = {
    colors: {},
    nums: {},
    sunPos: new THREE.Vector3(),
    fillPos: new THREE.Vector3(),
  };
  const target = { colors: {}, nums: {}, sunPos: new THREE.Vector3(), fillPos: new THREE.Vector3() };
  const tgtColors = {};
  const curColors = {};
  for (const k of COLOR_KEYS) {
    curColors[k] = new THREE.Color();
    tgtColors[k] = new THREE.Color();
  }

  let bloom = null;
  let moodName = 'dusk';
  let transitioning = false;
  const tmpVec = new THREE.Vector3();

  function readMood(m) {
    for (const k of COLOR_KEYS) tgtColors[k].set(m[k]);
    for (const k of NUM_KEYS) target.nums[k] = m[k];
    target.sunPos.set(...m.sunPos);
    target.fillPos.set(...m.fillPos);
  }

  function copyTargetToCurrent() {
    for (const k of COLOR_KEYS) curColors[k].copy(tgtColors[k]);
    for (const k of NUM_KEYS) cur.nums[k] = target.nums[k];
    cur.sunPos.copy(target.sunPos);
    cur.fillPos.copy(target.fillPos);
  }

  function applyState() {
    const c = curColors;
    skyUniforms.uTop.value.copy(c.skyTop);
    skyUniforms.uMid.value.copy(c.skyMid);
    skyUniforms.uHorizon.value.copy(c.skyHorizon);
    skyUniforms.uBottom.value.copy(c.skyBottom);
    // 落日余晖方向与太阳方向一致（取水平投影）
    tmpVec.copy(cur.sunPos);
    tmpVec.y = Math.max(tmpVec.y * 0.4, 3.5);
    skyUniforms.uGlowDir.value.copy(tmpVec).normalize();
    const night = clamp((cur.nums.windowEmissive - 0.08) / (1.32 - 0.08), 0, 1);
    skyUniforms.uGlow.value.setRGB(1.0, 0.66, 0.42).multiplyScalar(0.35 + night * 0.65);

    scene.fog.color.copy(c.fog);
    scene.fog.density = cur.nums.fogDensity;

    hemi.color.copy(c.hemiSky);
    hemi.groundColor.copy(c.hemiGround);
    hemi.intensity = cur.nums.hemiIntensity;

    sun.color.copy(c.sunColor);
    sun.intensity = cur.nums.sunIntensity;
    sun.position.copy(cur.sunPos);
    fill.color.copy(c.fillColor);
    fill.intensity = cur.nums.fillIntensity;
    fill.position.copy(cur.fillPos);

    scene.environment = night > 0.5 ? envDusk : envDay;
    scene.environmentIntensity = cur.nums.envIntensity;
    renderer.toneMappingExposure = cur.nums.exposure;

    // 窗玻璃 / 灯具 / 水面材质
    for (const m of mats.windowMats) {
      m.emissiveIntensity = cur.nums.windowEmissive;
      m.emissive.copy(c.windowEmissiveColor);
      m.color.copy(c.windowColor);
    }
    mats.lampGlass.emissiveIntensity = cur.nums.lampEmissive;
    mats.sconceGlow.emissiveIntensity = cur.nums.sconceEmissive;
    mats.bulb.emissiveIntensity = cur.nums.bulbEmissive;
    mats.ember.emissiveIntensity = cur.nums.lampEmissive * 0.72;
    mats.water.color.copy(c.waterColor);
    mats.water.opacity = 0.9 - (1 - night) * 0.06;
    mats.waterJet.opacity = 0.34 + night * 0.12;

    // 点光源
    for (const l of ctx.lampLights) l.intensity = cur.nums.lampLight;
    for (const item of ctx.extraLights) item.light.intensity = cur.nums.windowLight * item.factor;

    if (bloom) {
      bloom.strength = cur.nums.bloomStrength;
      bloom.threshold = cur.nums.bloomThreshold;
    }
  }

  function setMode(name, instant = false) {
    const m = MOODS[name] || MOODS.dusk;
    moodName = name === 'day' ? 'day' : 'dusk';
    readMood(m);
    if (instant) {
      copyTargetToCurrent();
      transitioning = false;
      applyState();
    } else {
      transitioning = true;
    }
  }

  function update(dt) {
    if (transitioning) {
      const k = 1 - Math.exp(-Math.min(dt, 0.05) * 4.2);
      for (const key of COLOR_KEYS) curColors[key].lerp(tgtColors[key], k);
      for (const key of NUM_KEYS) cur.nums[key] += (target.nums[key] - cur.nums[key]) * k;
      cur.sunPos.lerp(target.sunPos, k);
      cur.fillPos.lerp(target.fillPos, k);
      applyState();
      // 判断是否基本到位
      let moving = false;
      for (const key of NUM_KEYS) if (Math.abs(target.nums[key] - cur.nums[key]) > 0.002 * (1 + Math.abs(target.nums[key]))) moving = true;
      if (Math.abs(cur.nums.windowEmissive - target.nums.windowEmissive) > 0.01) moving = true;
      if (!moving) {
        copyTargetToCurrent();
        transitioning = false;
        applyState();
      }
    }
  }

  function setBloom(pass) {
    bloom = pass;
    applyState();
  }

  setMode('dusk', true);

  return {
    setMode,
    update,
    setBloom,
    sky,
    sun,
    hemi,
    fill,
    getMode: () => moodName,
    getNightFactor: () => clamp((cur.nums.windowEmissive - 0.08) / (1.32 - 0.08), 0, 1),
    get isTransitioning() { return transitioning; },
  };
}
