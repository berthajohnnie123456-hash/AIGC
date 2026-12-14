import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

import { VIEWS, VIEW_ORDER } from './config.js';
import { createTextures } from './textures.js';
import { createMaterials } from './materials.js';
import { createWindowFactory } from './windows.js';
import { buildVilla } from './architecture.js';
import { buildGarden } from './garden.js';
import { createAtmosphere } from './lighting.js';
import { mergeStaticByMaterial } from './optimize.js';
import { createUI } from './ui.js';
import { easeInOut } from './utils.js';

/* ------------------------------------------------------------------ */
/* 0. 启动前：URL 参数、错误收集与加载界面                               */
/* ------------------------------------------------------------------ */
const params = new URLSearchParams(window.location.search);
const initialUiVisible = params.get('ui') !== '0';
if (!initialUiVisible) document.body.classList.add('ui-hidden');

const initialView = VIEWS[params.get('view')] ? params.get('view') : 'front';
const initialMode = params.get('mode') === 'day' ? 'day' : 'dusk';
// 无界面截图模式（ui=0）下不启用面板占位取景，保证正立面严格居中
let initialPanelOpen = initialUiVisible
  ? params.has('panel')
    ? params.get('panel') !== '0'
    : window.innerWidth > 980
  : false;
const initialHotspots = initialUiVisible && params.get('hotspots') !== '0';
const initialWire = params.get('wire') === '1';
const initialAuto = params.get('auto') === '1';

const errorLog = [];
const loadingEl = document.getElementById('loading');
const loaderStatusEl = document.getElementById('loader-status');

const nativeConsoleError = console.error.bind(console);
console.error = (...args) => {
  errorLog.push(args.map((a) => (a && a.stack) || String(a)).join(' '));
  nativeConsoleError(...args);
};
window.addEventListener('error', (ev) => {
  errorLog.push(String(ev.message || ev.error || 'window error'));
});
window.addEventListener('unhandledrejection', (ev) => {
  errorLog.push(String(ev.reason || 'unhandled rejection'));
});

function showFatal(message) {
  if (window.__VILLA__) window.__VILLA__.fatal = message;
  if (!loadingEl) return;
  loadingEl.classList.remove('is-done');
  loadingEl.classList.add('is-error');
  loadingEl.style.opacity = '1';
  loadingEl.style.visibility = 'visible';
  if (loaderStatusEl) loaderStatusEl.textContent = message;
}

/* 调试与自动化验收接口（页面加载后可在控制台 / CDP 中读取） */
const debug = {
  ready: false,
  fatal: null,
  errors: errorLog,
  state: null,
  setView: null,
  setMode: null,
  setWireframe: null,
  setAutoRotate: null,
  selectStyle: null,
  setPanelOpen: null,
  setHotspotsVisible: null,
};
window.__VILLA__ = debug;

/* ------------------------------------------------------------------ */
/* 1. 主流程                                                           */
/* ------------------------------------------------------------------ */
async function init() {
  const canvas = document.getElementById('scene');
  if (!canvas) throw new Error('找不到画布元素 #scene');

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: false,
      powerPreference: 'high-performance',
      stencil: false,
    });
  } catch (err) {
    throw new Error('WebGL 初始化失败：当前浏览器或显卡环境不支持 WebGL2。请尝试更新浏览器或开启硬件加速。');
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(window.innerWidth, window.innerHeight, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  // 手动重置统计，让 renderer.info 累计整帧（场景 + 后期处理）的绘制数据
  renderer.info.autoReset = false;

  canvas.addEventListener('webglcontextlost', (ev) => {
    ev.preventDefault();
    showFatal('WebGL 绘图上下文丢失，请刷新页面重试。');
  });

  const scene = new THREE.Scene();
  scene.name = 'maison-lumiere';

  const camera = new THREE.PerspectiveCamera(42, window.innerWidth / window.innerHeight, 0.1, 420);
  const initView = VIEWS[initialView];
  camera.position.set(...initView.pos);
  camera.fov = initView.fov;
  camera.updateProjectionMatrix();

  /* ---------- 后期处理：轻微的辉光 + 色调映射输出 ---------- */
  const composer = new EffectComposer(renderer);
  composer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  composer.setSize(window.innerWidth, window.innerHeight);
  composer.addPass(new RenderPass(scene, camera));
  const bloom = new UnrealBloomPass(new THREE.Vector2(window.innerWidth, window.innerHeight), 0.42, 0.55, 0.78);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());

  /* ---------- 材质、工厂与建筑 ---------- */
  if (loaderStatusEl) loaderStatusEl.textContent = '生成石材、石板与暖光窗景…';
  const textures = createTextures();
  const mats = createMaterials(textures);

  const ctx = {
    scene,
    camera,
    renderer,
    composer,
    bloom,
    mats,
    textures,
    windowFactory: null,
    lampLights: [],
    lampGlowAnchors: [],
    extraLights: [],
  };
  ctx.windowFactory = createWindowFactory(ctx);

  if (loaderStatusEl) loaderStatusEl.textContent = '搭建立面、孟莎屋顶与弧形凸窗…';
  buildVilla(scene, ctx);

  if (loaderStatusEl) loaderStatusEl.textContent = '布置喷泉、花坛、铁艺与复古路灯…';
  const garden = buildGarden(scene, ctx);

  // 局部暖光：门廊与圆廊吊灯
  const portalLight = new THREE.PointLight(0xffb570, 0, 9, 2);
  portalLight.position.set(0, 3.05, 7.85);
  scene.add(portalLight);
  ctx.extraLights.push({ light: portalLight, factor: 0.75 });
  const loggiaLight = new THREE.PointLight(0xffb766, 0, 10, 2);
  loggiaLight.position.set(10.45, 8.05, -3.35);
  scene.add(loggiaLight);
  ctx.extraLights.push({ light: loggiaLight, factor: 1.35 });

  // 静态合批：把上千个不透明静态网格按材质合并，降低 draw call（画面保持一致）
  const mergeStats = mergeStaticByMaterial(scene);
  ctx.mergeStats = mergeStats;

  if (loaderStatusEl) loaderStatusEl.textContent = '点亮黄昏灯光与天空…';
  const atmosphere = createAtmosphere(scene, renderer, ctx);
  atmosphere.setBloom(bloom);
  let activeMode = initialMode;
  atmosphere.setMode(activeMode, true);

  /* ---------- 相机控制 ---------- */
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(...initView.target);
  controls.enableDamping = true;
  controls.dampingFactor = 0.065;
  controls.rotateSpeed = 0.55;
  controls.zoomSpeed = 0.75;
  controls.panSpeed = 0.7;
  controls.minDistance = 6;
  controls.maxDistance = 140;
  controls.minPolarAngle = 0.12;
  // 允许 3/4 视角从略低于目标点的位置仰视建筑（参考图下半的heroic视角）；
  // 相机高度由 clampCameraAboveGround 兜底，不会掉到地面以下。
  controls.maxPolarAngle = Math.PI * 0.6;
  controls.autoRotateSpeed = 0.85;
  controls.update();

  function clampCameraAboveGround() {
    if (camera.position.y < 0.62) {
      camera.position.y = 0.62;
      camera.lookAt(controls.target);
      camera.updateMatrixWorld();
    }
  }

  /* ---------- 状态与操作 ---------- */
  let currentView = initialView;
  let viewTween = null;
  let autoOn = false;
  let wireOn = false;
  let ui = null;

  /**
   * 返回某个预设视角在当前界面状态下的实际相机位置。
   * 桌面端右侧展开样式面板时，把建筑整体向左平移半个面板宽度并稍微拉远，
   * 让构图落在剩余画布区域的视觉中心，避免面板遮住右翼；面板收起或被拖拽接管后
   * 仍按 VIEWS 的原始构图。
   */
  function getFramedView(name) {
    const base = VIEWS[name];
    let pos = new THREE.Vector3(...base.pos);
    const target = new THREE.Vector3(...base.target);
    const fov = base.fov;

    // 竖屏 / 窄画幅：水平视野变窄，按纵横比后退，保证 21.6 米宽的立面完整入画
    if (camera.aspect < 1.05) {
      const fit = Math.min(1.55 / Math.max(camera.aspect, 0.3), 2.45);
      pos = target.clone().add(pos.clone().sub(target).multiplyScalar(fit));
    }

    const panelBlocksCanvas = ui && ui.panelOpen && window.innerWidth > 980;
    if (!panelBlocksCanvas) return { pos, target, fov };

    // 1) 稍微后退，让建筑完整落在面板左侧（房子正立面离相机更近，需按透视放大留足余量）
    const dir = pos.clone().sub(target);
    const dist = dir.length();
    dir.normalize();
    pos.copy(target).addScaledVector(dir, dist * 1.15);

    // 2) 相机的屏幕右方向 / 上方向
    const forward = target.clone().sub(pos).normalize();
    const worldUp = new THREE.Vector3(0, 1, 0);
    const right = new THREE.Vector3().crossVectors(forward, worldUp).normalize();
    const up = new THREE.Vector3().crossVectors(right, forward).normalize();

    // 3) 目标平面处每像素对应的世界尺寸
    const dist2 = pos.distanceTo(target);
    const worldPerPx =
      (2 * dist2 * Math.tan(THREE.MathUtils.degToRad(fov / 2)) * camera.aspect) / window.innerWidth;

    // 4) 相机与目标一起向屏幕右方 + 上方平移：画面里建筑向左、向下让出面板与标题
    const panelPlusMargin = 348 + 24;
    const shiftPx = panelPlusMargin * 0.5;
    const liftPx = 14;
    pos.addScaledVector(right, shiftPx * worldPerPx).addScaledVector(up, liftPx * worldPerPx);
    target.addScaledVector(right, shiftPx * worldPerPx).addScaledVector(up, liftPx * worldPerPx);
    return { pos, target, fov };
  }

  function applyView(name, { instant = false } = {}) {
    if (!VIEWS[name]) return;
    if (autoOn) applyAutoRotate(false);
    currentView = name;
    if (ui) ui.setActiveView(name);
    const v = getFramedView(name);
    if (instant) {
      viewTween = null;
      camera.position.set(...v.pos);
      controls.target.set(...v.target);
      camera.fov = v.fov;
      camera.updateProjectionMatrix();
      controls.update();
      clampCameraAboveGround();
      return;
    }
    viewTween = {
      t: 0,
      duration: 1.25,
      fromPos: camera.position.clone(),
      fromTarget: controls.target.clone(),
      fromFov: camera.fov,
      toPos: new THREE.Vector3(...v.pos),
      toTarget: new THREE.Vector3(...v.target),
      toFov: v.fov,
    };
  }

  function stepViewTween(dt) {
    if (!viewTween) return false;
    const tw = viewTween;
    tw.t += dt / tw.duration;
    const e = easeInOut(Math.min(tw.t, 1));
    camera.position.lerpVectors(tw.fromPos, tw.toPos, e);
    controls.target.lerpVectors(tw.fromTarget, tw.toTarget, e);
    camera.fov = tw.fromFov + (tw.toFov - tw.fromFov) * e;
    camera.updateProjectionMatrix();
    if (tw.t >= 1) viewTween = null;
    controls.update();
    clampCameraAboveGround();
    return true;
  }

  function applyMode(mode, { instant = false } = {}) {
    activeMode = mode === 'day' ? 'day' : 'dusk';
    atmosphere.setMode(activeMode, instant);
    if (ui) ui.setActiveMode(activeMode);
  }

  function applyWireframe(on) {
    wireOn = !!on;
    for (const m of mats.all) {
      if (m.userData && m.userData.noWire) continue;
      m.wireframe = wireOn;
    }
    if (ui) ui.setWireframe(wireOn);
  }

  function applyAutoRotate(on) {
    autoOn = !!on;
    controls.autoRotate = autoOn;
    controls.autoRotateSpeed = 0.85;
    if (autoOn) {
      viewTween = null;
      currentView = null;
      if (ui) ui.setActiveView(null);
    }
    if (ui) ui.setAutoRotate(autoOn);
  }

  // 用户拖动 / 滚轮时立即让出控制权：停止镜头补间与自动环绕
  controls.addEventListener('start', () => {
    if (viewTween) viewTween = null;
    if (currentView !== null) {
      currentView = null;
      if (ui) ui.setActiveView(null);
    }
    if (autoOn) applyAutoRotate(false);
  });

  /* ---------- 界面 ---------- */
  ui = createUI({
    onView: (name) => applyView(name, { instant: false }),
    onMode: (mode) => applyMode(mode, { instant: false }),
    onWireframe: (on) => applyWireframe(on),
    onAutoRotate: (on) => applyAutoRotate(on),
    onPanelToggle: () => {
      // 面板开合会改变可用画布宽度：当前若停在某个预设视角，就平滑重新构图
      if (currentView) applyView(currentView, { instant: false });
    },
    initialView,
    initialMode,
    initialPanelOpen,
    initialHotspots,
    initialWireframe: initialWire,
    initialAutoRotate: false,
  });
  // 首次按界面状态取景（面板展开时自动左移 + 拉远）
  applyView(initialView, { instant: true });
  if (initialWire) applyWireframe(true);
  if (initialAuto) applyAutoRotate(true);

  /* ---------- 调试接口 ---------- */
  const listResources = () => {
    try {
      return performance.getEntriesByType('resource').map((e) => e.name);
    } catch (e) {
      return [];
    }
  };
  const getState = () => {
    const urls = listResources();
    const external = urls.filter((n) => /^https?:/i.test(n) || n.startsWith('//'));
    return {
      ready: debug.ready,
      fatal: debug.fatal,
      view: currentView,
      mode: activeMode,
      moodTransitioning: atmosphere.isTransitioning,
      tweening: !!viewTween,
      wireframe: wireOn,
      autoRotate: autoOn,
      panelOpen: ui ? ui.panelOpen : null,
      hotspotsVisible: ui ? ui.hotspotsVisible : null,
      activeStyleId: ui ? ui.activeStyleId : null,
      camera: {
        position: camera.position.toArray().map((n) => +n.toFixed(3)),
        target: controls.target.toArray().map((n) => +n.toFixed(3)),
        fov: +camera.fov.toFixed(2),
      },
      render: {
        calls: renderer.info.render.calls,
        triangles: renderer.info.render.triangles,
        geometries: renderer.info.memory.geometries,
        textures: renderer.info.memory.textures,
        frames,
      },
      resources: urls,
      externalResources: external,
      errors: errorLog.slice(),
      merge: mergeStats,
      dom: {
        styleCards: document.querySelectorAll('.style-card').length,
        hotspots: document.querySelectorAll('.hotspot').length,
        hotspotVisible: document.querySelectorAll('.hotspot:not(.is-hidden)').length,
      },
    };
  };
  debug.state = getState;
  debug.setView = (name, instant = true) => applyView(name, { instant: instant !== false });
  debug.setMode = (mode, instant = true) => applyMode(mode, { instant: instant !== false });
  debug.setWireframe = (on) => applyWireframe(on);
  debug.setAutoRotate = (on) => applyAutoRotate(on);
  debug.selectStyle = (id) => ui.selectStyle(id, { scrollList: true, openPanel: true });
  debug.setPanelOpen = (open) => ui.setPanelOpen(open);
  debug.setHotspotsVisible = (v) => ui.setHotspotsVisible(v);
  debug.framedView = (name) => {
    const t = getFramedView(name);
    return { pos: t.pos.toArray(), target: t.target.toArray(), fov: t.fov };
  };

  /* ---------- 尺寸变化 ---------- */
  function onResize() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    if (!w || !h) return;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
    composer.setSize(w, h);
    bloom.setSize(w, h);
    // 视口宽度变化会改变「面板占位」的平移量，预设视角需要即时重新取景
    if (currentView && !viewTween && !autoOn) applyView(currentView, { instant: true });
  }
  window.addEventListener('resize', onResize);

  /* ---------- 渲染循环 ---------- */
  const clock = new THREE.Clock();
  let elapsed = 0;
  let frames = 0;
  let finished = false;

  function finishLoading() {
    if (finished) return;
    finished = true;
    debug.ready = true;
    document.documentElement.dataset.ready = '1';
    if (loadingEl) {
      loadingEl.classList.add('is-done');
      window.setTimeout(() => {
        if (loadingEl && loadingEl.parentNode) loadingEl.parentNode.removeChild(loadingEl);
      }, 900);
    }
  }

  function frame() {
    window.requestAnimationFrame(frame);
    const dt = Math.min(clock.getDelta(), 0.05);
    elapsed += dt;

    if (viewTween) stepViewTween(dt);
    else {
      controls.update();
      clampCameraAboveGround();
    }

    atmosphere.update(dt);
    garden.fountain.update(dt, elapsed);

    camera.updateMatrixWorld();
    if (ui && ui.hotspotsVisible) ui.updateHotspots(camera, window.innerWidth, window.innerHeight);

    renderer.info.reset();
    composer.render();
    frames += 1;
    if (!finished && frames >= 3) finishLoading();
  }

  // 先渲染一帧再进入循环，避免第一帧闪烁
  renderer.info.reset();
  composer.render();
  frames = 1;
  window.requestAnimationFrame(frame);
}

init().catch((err) => {
  console.error(err);
  showFatal(err && err.message ? err.message : String(err));
});
