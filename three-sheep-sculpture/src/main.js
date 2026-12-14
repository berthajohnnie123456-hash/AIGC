import './style.css';
import * as THREE from 'three';
import { createStudio } from './scene/studio.js';
import { createMaterials } from './scene/materials.js';
import { buildSculpture } from './scene/sculpture.js';

const app = document.querySelector('#app');
const canvas = document.querySelector('#stage');
const loader = document.querySelector('#loader');
const loaderStep = document.querySelector('#loader-step');
const fallback = document.querySelector('#fallback');
const fallbackText = document.querySelector('#fallback-text');
const hint = document.querySelector('#hint');
const toast = document.querySelector('#toast');
const btnRotate = document.querySelector('#btn-rotate');
const btnReset = document.querySelector('#btn-reset');
const btnShot = document.querySelector('#btn-shot');

const ROTATE_SPEED = 0.155; // rad / s
const reducedMotionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');

function showFallback(message) {
  app.dataset.state = 'error';
  loader.classList.add('is-done');
  if (message) fallbackText.textContent = message;
  fallback.hidden = false;
}

function nextFrame() {
  return new Promise((resolve) => requestAnimationFrame(resolve));
}

function easeInOutCubic(t) {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

function timestamp(date = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}-${pad(date.getHours())}${pad(date.getMinutes())}${pad(date.getSeconds())}`;
}

async function init() {
  let studio;
  try {
    studio = createStudio(canvas);
  } catch (error) {
    console.error('[三羊开泰] WebGL 初始化失败', error);
    showFallback();
    return;
  }

  const materials = createMaterials(studio.renderer);

  // Let the loading screen paint once before the heavy geometry work starts.
  await nextFrame();

  let sculpture;
  try {
    sculpture = await buildSculpture(materials, {
      onProgress: (label) => {
        loaderStep.textContent = label;
      },
    });
  } catch (error) {
    console.error('[三羊开泰] 程序化雕塑生成失败', error);
    showFallback('雕塑生成过程中出现错误。请刷新页面重试；若仍失败，请更换较新的 Chrome 或 Edge 浏览器。');
    return;
  }

  const { turntable, stats, bounds } = sculpture;
  turntable.position.y = 0.02; // rest on top of the low plinth
  studio.scene.add(turntable);
  studio.setSculptureBounds(bounds.clone().translate(new THREE.Vector3(0, 0.02, 0)));

  const { camera, controls, renderer } = studio;
  let autoRotate = !reducedMotionQuery.matches;
  let interacting = false;
  let resetAnimation = null;
  let toastTimer = 0;
  let hintTimer = 0;

  // Adaptive internal resolution: starts at 1x, backs off when the GPU cannot
  // hold ~50 fps, and climbs towards 1.5x once there is sustained headroom.
  let adaptiveEnabled = true;
  const quality = {
    windowStart: 0,
    frames: 0,
    fps: 60,
    stable: 0,
    lastDrop: 0,
    warmupUntil: performance.now() + 1500,
  };

  btnRotate.setAttribute('aria-pressed', String(autoRotate));
  btnRotate.title = autoRotate ? '暂停自动旋转' : '开启自动旋转';

  function hideHint() {
    hint.classList.add('is-hidden');
    window.clearTimeout(hintTimer);
  }

  function showToast(message, duration = 2200) {
    toast.textContent = message;
    toast.classList.add('is-visible');
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toast.classList.remove('is-visible'), duration);
  }

  function setAutoRotate(value, announce = false) {
    autoRotate = Boolean(value);
    btnRotate.setAttribute('aria-pressed', String(autoRotate));
    btnRotate.title = autoRotate ? '暂停自动旋转' : '开启自动旋转';
    if (announce) showToast(autoRotate ? '自动旋转已开启' : '自动旋转已暂停', 1400);
  }

  function beginReset() {
    hideHint();
    const toPosition = studio.initialCameraPosition();
    const toTarget = studio.target.clone();
    const fromYaw = turntable.rotation.y;
    // Shortest arc back to the reference orientation.
    const wrapped = Math.atan2(Math.sin(fromYaw), Math.cos(fromYaw));
    resetAnimation = {
      elapsed: 0,
      duration: reducedMotionQuery.matches ? 0.02 : 0.95,
      fromPosition: camera.position.clone(),
      toPosition,
      fromTarget: controls.target.clone(),
      toTarget,
      fromYaw,
      deltaYaw: -wrapped,
    };
    controls.enabled = false;
    interacting = false;
    app.classList.remove('is-dragging');
  }

  function updateReset(dt) {
    const anim = resetAnimation;
    anim.elapsed += dt;
    const k = Math.min(1, anim.elapsed / anim.duration);
    const e = easeInOutCubic(k);
    camera.position.lerpVectors(anim.fromPosition, anim.toPosition, e);
    controls.target.lerpVectors(anim.fromTarget, anim.toTarget, e);
    camera.lookAt(controls.target);
    turntable.rotation.y = anim.fromYaw + anim.deltaYaw * e;
    if (k >= 1) {
      camera.position.copy(anim.toPosition);
      controls.target.copy(anim.toTarget);
      turntable.rotation.y = 0;
      resetAnimation = null;
      controls.enabled = true;
      controls.update();
    }
  }

  function capture() {
    const previousRatio = studio.getPixelRatio();
    const exportRatio = studio.maxPixelRatio();
    try {
      // Export at the highest supported resolution even when the live viewport
      // has temporarily lowered its internal resolution to hold 60 fps.
      studio.setPixelRatio(exportRatio);
      studio.render();
      const dataUrl = canvas.toDataURL('image/png');
      studio.setPixelRatio(previousRatio);
      studio.render();
      // The one-off high-resolution export frame is a deliberate hitch; do not
      // let it count against the live frame-rate window.
      quality.windowStart = 0;
      quality.frames = 0;
      quality.warmupUntil = performance.now() + 700;
      const link = document.createElement('a');
      link.href = dataUrl;
      link.download = `sanyang-kaitai-${timestamp()}.png`;
      link.rel = 'noopener';
      document.body.appendChild(link);
      link.click();
      link.remove();
      showToast('已保存当前画面');
    } catch (error) {
      if (studio.getPixelRatio() !== previousRatio) studio.setPixelRatio(previousRatio);
      console.error('[三羊开泰] 画面保存失败', error);
      showToast('保存失败，请重试', 2600);
    }
  }

  btnRotate.addEventListener('click', () => {
    hideHint();
    setAutoRotate(!autoRotate, true);
  });

  btnReset.addEventListener('click', () => {
    beginReset();
    showToast('已回到初始视角', 1500);
  });

  btnShot.addEventListener('click', () => {
    hideHint();
    capture();
  });

  // Pause the turntable while the visitor is orbiting, and hide the hint.
  controls.addEventListener('start', () => {
    if (resetAnimation) return;
    interacting = true;
    hideHint();
  });
  controls.addEventListener('end', () => {
    interacting = false;
  });

  canvas.addEventListener('pointerdown', () => {
    hideHint();
    if (!resetAnimation) app.classList.add('is-dragging');
  });
  const releaseDrag = () => app.classList.remove('is-dragging');
  window.addEventListener('pointerup', releaseDrag, { passive: true });
  window.addEventListener('pointercancel', releaseDrag, { passive: true });
  window.addEventListener('blur', releaseDrag);

  hintTimer = window.setTimeout(hideHint, 9000);

  reducedMotionQuery.addEventListener?.('change', (event) => {
    if (event.matches) setAutoRotate(false);
  });

  // Keep the drawing buffer in sync with responsive layout changes.
  let resizeFrame = 0;
  const scheduleResize = () => {
    cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(() => {
      const rect = app.getBoundingClientRect();
      if (rect.width < 1 || rect.height < 1) return;
      studio.resize(rect.width, rect.height);
    });
  };
  if ('ResizeObserver' in window) {
    new ResizeObserver(scheduleResize).observe(app);
  } else {
    window.addEventListener('resize', scheduleResize);
  }

  // Render once behind the loader to compile shaders, then reveal the stage.
  studio.render();
  await nextFrame();
  app.dataset.state = 'ready';
  loader.classList.add('is-done');
  loader.setAttribute('aria-hidden', 'true');

  function adaptQuality(now) {
    if (!adaptiveEnabled) {
      quality.fps = 60;
      return;
    }
    if (now < quality.warmupUntil) {
      quality.windowStart = now;
      quality.frames = 0;
      return;
    }
    if (!quality.windowStart) quality.windowStart = now;
    quality.frames++;
    const elapsed = now - quality.windowStart;
    if (elapsed < 1500) return;
    const fps = (quality.frames * 1000) / elapsed;
    quality.fps = fps;
    quality.frames = 0;
    quality.windowStart = now;

    const ratio = studio.getPixelRatio();
    const maxRatio = studio.maxPixelRatio();
    if (fps < 48 && ratio > 0.805) {
      const factor = Math.max(0.82, Math.min(0.94, Math.sqrt(fps / 56)));
      studio.setPixelRatio(ratio * factor);
      quality.stable = 0;
      quality.lastDrop = now;
    } else if (fps > 56.5 && ratio < maxRatio - 0.01 && now - quality.lastDrop > 6000) {
      quality.stable++;
      if (quality.stable >= 2) {
        studio.setPixelRatio(Math.min(maxRatio, ratio * 1.08));
        quality.stable = 0;
      }
    } else {
      quality.stable = 0;
    }
  }

  let lastTime = performance.now();
  let shadowFrame = 0;
  function frame(now) {
    requestAnimationFrame(frame);
    const rawDt = Math.max(0, (now - lastTime) / 1000);
    const dt = Math.min(0.05, rawDt);
    lastTime = now;
    if (rawDt > 0.14) {
      // A tab switch, resize or export stall is not a steady-state frame;
      // restart the quality window instead of punishing the resolution for it.
      quality.windowStart = 0;
      quality.frames = 0;
    }
    if (resetAnimation) {
      updateReset(dt);
      // Exact shadows while the camera and turntable settle.
      renderer.shadowMap.needsUpdate = true;
    } else {
      if (autoRotate && !interacting) {
        turntable.rotation.y += ROTATE_SPEED * dt;
        // A 0.15 rad/s turntable changes so little per frame that refreshing
        // the shadow map every other frame is visually indistinguishable.
        shadowFrame++;
        if ((shadowFrame & 1) === 0) renderer.shadowMap.needsUpdate = true;
      }
      controls.update();
    }
    renderer.render(studio.scene, camera);
    adaptQuality(now);
  }
  requestAnimationFrame(frame);

  // Small debug / verification surface (used by automated browser checks).
  window.__SANYANG__ = {
    ready: true,
    stats,
    debug: { studio, turntable, materials },
    actions: {
      setAutoRotate: (value) => setAutoRotate(value),
      setAdaptiveQuality: (value) => {
        adaptiveEnabled = Boolean(value);
      },
      reset: () => beginReset(),
      capture,
      getState: () => ({
        autoRotate,
        interacting,
        resetting: Boolean(resetAnimation),
        yaw: turntable.rotation.y,
        camera: camera.position.toArray(),
        target: controls.target.toArray(),
        cameraDistance: camera.position.distanceTo(controls.target),
        pixelRatio: studio.getPixelRatio(),
        fps: Number(quality.fps.toFixed(1)),
        drawingBuffer: [renderer.domElement.width, renderer.domElement.height],
        render: {
          triangles: renderer.info.render.triangles,
          calls: renderer.info.render.calls,
        },
      }),
    },
  };
}

init().catch((error) => {
  console.error('[三羊开泰] 启动失败', error);
  showFallback('展台启动时出现意外错误。请刷新页面重试。');
});
