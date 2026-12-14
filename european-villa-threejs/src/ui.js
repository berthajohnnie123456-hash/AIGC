import * as THREE from 'three';
import { STYLE_ITEMS } from './config.js';

/**
 * 界面层：样式解析面板、样式要素卡片、场景热点、视角/氛围按钮、参考图灯箱。
 * 所有可交互控件都带有清晰的状态（aria-pressed / aria-expanded / is-active）。
 */
export function createUI(opts) {
  const {
    onView,
    onMode,
    onWireframe,
    onAutoRotate,
    onPanelToggle,
    initialView = 'front',
    initialMode = 'dusk',
    initialPanelOpen = true,
    initialHotspots = true,
    initialWireframe = false,
    initialAutoRotate = false,
  } = opts;

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const panel = $('#style-panel');
  const hotspotsLayer = $('#hotspots');
  const styleList = $('#style-list');
  const btnPanel = $('#btn-panel');
  const btnPanelClose = $('#btn-panel-close');
  const btnHotspots = $('#btn-hotspots');
  const btnWire = $('#btn-wire');
  const btnAuto = $('#btn-auto');
  const btnReference = $('#btn-reference');
  const lightbox = $('#lightbox');
  const lightboxClose = $('#lightbox-close');
  const viewButtons = $$('#view-buttons [data-view]');
  const modeButtons = $$('#mode-buttons [data-mode]');

  let panelOpen = !!initialPanelOpen;
  let hotspotsVisible = !!initialHotspots;
  let activeStyleId = null;
  let wireOn = !!initialWireframe;
  let autoOn = !!initialAutoRotate;

  /* ------------------------------------------------------------------ */
  /* 样式卡片与热点                                                      */
  /* ------------------------------------------------------------------ */
  const cards = new Map();
  const hotspotEls = new Map();

  for (const item of STYLE_ITEMS) {
    // 卡片
    const li = document.createElement('li');
    li.className = 'style-item';
    const card = document.createElement('button');
    card.type = 'button';
    card.className = 'style-card';
    card.dataset.style = item.id;
    card.setAttribute('aria-expanded', 'false');
    card.innerHTML = `
      <span class="style-no" aria-hidden="true">${item.no}</span>
      <span class="style-main">
        <span class="style-title">${item.title}</span>
        <span class="style-cat">${item.category}</span>
        <span class="style-summary">${item.summary}</span>
        <span class="style-body">${item.body}</span>
        <span class="style-loc">场景位置 · ${item.location || ''}</span>
      </span>`;
    card.addEventListener('click', () => selectStyle(item.id, { scrollList: false, openPanel: false }));
    li.appendChild(card);
    styleList.appendChild(li);
    cards.set(item.id, card);

    // 场景热点
    const hot = document.createElement('button');
    hot.type = 'button';
    hot.className = 'hotspot is-hidden';
    hot.dataset.style = item.id;
    hot.setAttribute('aria-label', `样式要素 ${item.no}：${item.title}`);
    hot.title = `${item.no} ${item.title}`;
    hot.innerHTML = `<span class="hotspot-dot" aria-hidden="true">${item.no}</span><span class="hotspot-label">${item.title}</span>`;
    hot.addEventListener('click', (ev) => {
      ev.stopPropagation();
      selectStyle(item.id, { scrollList: true, openPanel: true });
    });
    hotspotsLayer.appendChild(hot);
    hotspotEls.set(item.id, hot);
  }

  function selectStyle(id, { scrollList = false, openPanel = false } = {}) {
    if (!cards.has(id)) return;
    activeStyleId = id;
    for (const [key, card] of cards) {
      const on = key === id;
      card.classList.toggle('is-active', on);
      card.setAttribute('aria-expanded', on ? 'true' : 'false');
      hotspotEls.get(key).classList.toggle('is-active', on);
    }
    if (openPanel && !panelOpen) setPanelOpen(true);
    if (scrollList) {
      const card = cards.get(id);
      // 只滚动列表容器，避免带动页面
      const top = card.offsetTop;
      const bottom = top + card.offsetHeight;
      if (top - 12 < styleList.scrollTop) {
        styleList.scrollTo({ top: Math.max(top - 12, 0), behavior: 'smooth' });
      } else if (bottom + 12 > styleList.scrollTop + styleList.clientHeight) {
        styleList.scrollTo({ top: bottom - styleList.clientHeight + 12, behavior: 'smooth' });
      }
    }
  }

  /* ------------------------------------------------------------------ */
  /* 面板 / 热点 / 工具状态                                              */
  /* ------------------------------------------------------------------ */
  function setPanelOpen(open, notify = true) {
    const before = panelOpen;
    panelOpen = !!open;
    panel.classList.toggle('is-closed', !panelOpen);
    panel.setAttribute('aria-hidden', panelOpen ? 'false' : 'true');
    btnPanel.setAttribute('aria-pressed', panelOpen ? 'true' : 'false');
    // 面板收起后，隐藏其中的可聚焦元素，避免键盘 Tab 进入不可见区域
    panel.inert = !panelOpen;
    if (notify && before !== panelOpen && typeof onPanelToggle === 'function') {
      onPanelToggle(panelOpen);
    }
  }

  function setHotspotsVisible(v) {
    hotspotsVisible = !!v;
    hotspotsLayer.style.display = hotspotsVisible ? '' : 'none';
    btnHotspots.setAttribute('aria-pressed', hotspotsVisible ? 'true' : 'false');
    if (!hotspotsVisible) {
      for (const el of hotspotEls.values()) el.classList.add('is-hidden');
    }
  }

  function setActiveView(view) {
    for (const b of viewButtons) {
      const on = b.dataset.view === view;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
  }

  function setActiveMode(mode) {
    for (const b of modeButtons) {
      const on = b.dataset.mode === mode;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
  }

  function setWireframe(on) {
    wireOn = !!on;
    btnWire.classList.toggle('is-active', wireOn);
    btnWire.setAttribute('aria-pressed', wireOn ? 'true' : 'false');
  }

  function setAutoRotate(on) {
    autoOn = !!on;
    btnAuto.classList.toggle('is-active', autoOn);
    btnAuto.setAttribute('aria-pressed', autoOn ? 'true' : 'false');
  }

  /* ------------------------------------------------------------------ */
  /* 事件绑定                                                            */
  /* ------------------------------------------------------------------ */
  for (const b of viewButtons) b.addEventListener('click', () => onView(b.dataset.view));
  for (const b of modeButtons) b.addEventListener('click', () => onMode(b.dataset.mode));
  btnWire.addEventListener('click', () => onWireframe(!wireOn));
  btnAuto.addEventListener('click', () => onAutoRotate(!autoOn));
  btnHotspots.addEventListener('click', () => setHotspotsVisible(!hotspotsVisible));
  btnPanel.addEventListener('click', () => setPanelOpen(!panelOpen));
  btnPanelClose.addEventListener('click', () => setPanelOpen(false));

  // 参考图灯箱
  let lastFocus = null;
  function openLightbox() {
    lastFocus = document.activeElement;
    lightbox.hidden = false;
    document.body.classList.add('lightbox-open');
    lightboxClose.focus();
  }
  function closeLightbox() {
    if (lightbox.hidden) return;
    lightbox.hidden = true;
    document.body.classList.remove('lightbox-open');
    if (lastFocus && typeof lastFocus.focus === 'function') lastFocus.focus();
  }
  btnReference.addEventListener('click', openLightbox);
  lightboxClose.addEventListener('click', closeLightbox);
  lightbox.addEventListener('click', (ev) => {
    if (ev.target === lightbox) closeLightbox();
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      if (!lightbox.hidden) closeLightbox();
    }
  });

  /* ------------------------------------------------------------------ */
  /* 热点投影（每帧调用）                                                 */
  /* ------------------------------------------------------------------ */
  const v = new THREE.Vector3();
  const toCam = new THREE.Vector3();
  const itemById = Object.fromEntries(STYLE_ITEMS.map((s) => [s.id, s]));
  const lastState = new Map();

  function updateHotspots(camera, width, height) {
    if (!hotspotsVisible) return;
    const cp = camera.position;
    for (const item of STYLE_ITEMS) {
      const el = hotspotEls.get(item.id);
      const a = item.anchor;
      toCam.set(cp.x - a.pos[0], cp.y - a.pos[1], cp.z - a.pos[2]).normalize();
      const facing = toCam.x * a.normal[0] + toCam.y * a.normal[1] + toCam.z * a.normal[2];
      v.set(a.pos[0], a.pos[1], a.pos[2]).project(camera);
      const x = (v.x * 0.5 + 0.5) * width;
      const y = (-v.y * 0.5 + 0.5) * height;
      const visible =
        facing > 0.03 &&
        v.z > -1 &&
        v.z < 1 &&
        x > 24 &&
        x < width - 24 &&
        y > 24 &&
        y < height - 24;
      const prev = lastState.get(item.id);
      if (prev !== visible) {
        el.classList.toggle('is-hidden', !visible);
        lastState.set(item.id, visible);
      }
      if (visible) {
        el.style.left = `${x.toFixed(1)}px`;
        el.style.top = `${y.toFixed(1)}px`;
      }
    }
  }

  /* ------------------------------------------------------------------ */
  /* 初始化                                                              */
  /* ------------------------------------------------------------------ */
  setPanelOpen(initialPanelOpen, false);
  setHotspotsVisible(initialHotspots);
  setActiveView(initialView);
  setActiveMode(initialMode);
  setWireframe(initialWireframe);
  setAutoRotate(initialAutoRotate);
  selectStyle('mansard', { scrollList: false, openPanel: false });

  return {
    selectStyle,
    setPanelOpen,
    setHotspotsVisible,
    setActiveView,
    setActiveMode,
    setWireframe,
    setAutoRotate,
    updateHotspots,
    get panelOpen() { return panelOpen; },
    get hotspotsVisible() { return hotspotsVisible; },
    get activeStyleId() { return activeStyleId; },
    get wireframe() { return wireOn; },
    get autoRotate() { return autoOn; },
  };
}
