import * as THREE from 'three';
import {
  archMetrics,
  archRingGeometry,
  windowGlassGeometry,
  trianglePedimentGeometry,
  boxGeometry,
  torusGeometry,
  meshFromGeometry,
  mergeAll,
  addBox,
  addSphere,
} from './utils.js';
import { straightRailingGeometry } from './iron.js';

/**
 * 窗与门工厂。
 * 约定：窗组原点位于窗洞底边中心，正面朝 +Z；返回的 Group 可直接摆放/旋转。
 */
export function createWindowFactory(ctx) {
  const { mats } = ctx;
  const ringCache = new Map();
  const glassCache = new Map();

  const keyOf = (...a) => a.map((v) => (typeof v === 'number' ? v.toFixed(3) : String(v))).join('|');

  function getRing(w, h, border, depth, type) {
    const k = keyOf(w, h, border, depth, type);
    if (!ringCache.has(k)) ringCache.set(k, archRingGeometry(w, h, border, depth, type));
    return ringCache.get(k);
  }

  function getGlass(w, h, type) {
    const k = keyOf(w, h, type);
    if (!glassCache.has(k)) glassCache.set(k, windowGlassGeometry(w, h, type));
    return glassCache.get(k);
  }

  function createWindow(opts = {}) {
    const {
      width,
      height,
      type = 'round',
      cols = null,
      rows = 2,
      variant = 0,
      border = 0.13,
      outerBorder = 0.09,
      hood = 'none',
      sill = true,
      keystone = true,
      imposts = true,
      guard = false,
      guardHeight = 0.72,
      guardRings = false,
      fan = true,
      name = '',
    } = opts;

    const g = new THREE.Group();
    if (name) g.name = name;
    const hw = width / 2;
    const m = archMetrics(width, height, type);
    const hasArch = type === 'round' || type === 'segmental';
    const rectH = hasArch ? m.spring : height;
    const colCount = cols ?? (width >= 2.4 ? 3 : width >= 1.12 ? 2 : 1);

    // 1) 暖光玻璃
    const glass = meshFromGeometry(g, getGlass(width, height, type), mats.windowMats[Math.abs(variant) % 3], {
      cast: false,
      receive: false,
      name: 'glass',
    });
    glass.position.z = 0.018;

    // 2) 石质窗套（内圈 + 外圈，形成两层线脚）
    const ringMat = mats.stoneTrim;
    const outerMat = mats.stoneLight;
    const inner = meshFromGeometry(g, getRing(width, height, border, 0.16, type), ringMat, { name: 'window-ring' });
    inner.position.z = 0.022;
    if (outerBorder > 0) {
      const outer = meshFromGeometry(
        g,
        getRing(width + border * 2, height + border, outerBorder, 0.11, type),
        outerMat,
        { name: 'window-ring-outer' },
      );
      outer.position.z = 0.006;
    }

    // 3) 深色窗棂
    const bars = [];
    const vT = Math.max(0.04, Math.min(0.06, width * 0.035));
    for (let i = 1; i < colCount; i++) {
      const x = -hw + (i * width) / colCount;
      bars.push(boxGeometry(vT, rectH, 0.07, x, rectH / 2, 0));
    }
    for (let i = 1; i < rows; i++) {
      const y = (rectH * i) / rows;
      bars.push(boxGeometry(width, vT * 0.78, 0.065, 0, y, 0));
    }
    // 底部横档
    bars.push(boxGeometry(width, vT * 0.85, 0.065, 0, 0.035, 0));

    if (hasArch) {
      // 拱脚横档 + 扇形窗棂
      bars.push(boxGeometry(width, vT * 0.9, 0.07, 0, m.spring, 0));
      const fanR = hw * 0.52;
      bars.push(torusGeometry(fanR, 0.034, 6, 26, Math.PI, 0, m.spring, 0));
      const spokeLen = hw - vT * 0.7;
      for (const deg of [32, 60, 90, 120, 148]) {
        const a = (deg * Math.PI) / 180;
        bars.push(
          boxGeometry(
            0.038,
            spokeLen,
            0.06,
            Math.cos(a) * spokeLen * 0.5,
            m.spring + Math.sin(a) * spokeLen * 0.5,
            0,
            0,
            0,
            a - Math.PI / 2,
          ),
        );
      }
      // 扇形顶部与石套之间的细边
      bars.push(torusGeometry(hw - 0.03, 0.032, 6, 30, Math.PI, 0, m.spring, 0));
      if (fan) {
        // 中央竖向窗棂一直伸到拱顶
        bars.push(boxGeometry(vT * 0.9, height - m.spring - 0.04, 0.065, 0, (height + m.spring) / 2 - 0.02, 0));
      }
    }

    const mullion = new THREE.Mesh(mergeAll(bars), mats.bronze);
    mullion.position.z = 0.085;
    mullion.castShadow = false;
    mullion.receiveShadow = false;
    mullion.name = 'mullions';
    g.add(mullion);

    // 4) 窗台
    const outerW = width + border * 2 + outerBorder * 2;
    if (sill) {
      addBox(g, mats.stoneLight, outerW + 0.28, 0.14, 0.36, 0, -0.075, 0.11);
      addBox(g, mats.stoneTrim, outerW + 0.1, 0.085, 0.28, 0, -0.175, 0.055);
      for (const s of [-1, 1]) {
        addBox(g, mats.stoneCarved, 0.16, 0.22, 0.22, s * hw * 0.64, -0.295, 0.03);
      }
    }

    // 5) 拱心石
    if (keystone) {
      const kh = type === 'round' ? 0.34 : 0.24;
      addBox(
        g,
        mats.stoneLight,
        type === 'round' ? 0.2 : 0.24,
        kh,
        type === 'round' ? 0.22 : 0.2,
        0,
        type === 'round' ? height - 0.015 : height + 0.075,
        type === 'round' ? 0.13 : 0.11,
      );
    }

    // 6) 拱脚石
    if (imposts && hasArch) {
      for (const s of [-1, 1]) {
        addBox(g, mats.stoneTrim, 0.25, 0.13, 0.26, s * (hw + border * 0.42), m.spring, 0.095);
        addBox(g, mats.stoneCarved, 0.19, 0.07, 0.3, s * (hw + border * 0.42), m.spring - 0.095, 0.07);
      }
    }

    // 7) 窗楣（小山花 / 平檐 / 弧形山花）
    const topBase = height + outerBorder;
    if (hood === 'flat') {
      addBox(g, mats.stoneLight, outerW + 0.52, 0.14, 0.4, 0, topBase + 0.085, 0.12);
      addBox(g, mats.stoneTrim, outerW + 0.26, 0.075, 0.3, 0, topBase + 0.005, 0.07);
      for (const s of [-1, 1]) {
        addBox(g, mats.stoneCarved, 0.13, 0.17, 0.22, s * (outerW / 2 + 0.13), topBase + 0.0, 0.05);
      }
    } else if (hood === 'segmental') {
      const R = hw + 0.25;
      const arc = 2.08;
      const cy = topBase + 0.03 - R * Math.cos(arc / 2);
      const torus = new THREE.Mesh(
        torusGeometry(R, 0.1, 8, 34, arc, 0, cy, 0, 0, 0, (Math.PI - arc) / 2),
        mats.stoneLight,
      );
      torus.position.z = 0.1;
      torus.castShadow = true;
      torus.receiveShadow = true;
      g.add(torus);
      const ex = R * Math.sin(arc / 2);
      const ey = cy + R * Math.cos(arc / 2);
      for (const s of [-1, 1]) {
        addBox(g, mats.stoneTrim, 0.2, 0.12, 0.3, s * ex, ey, 0.08);
      }
      // 弧形山花下的浅檐
      addBox(g, mats.stoneTrim, outerW + 0.22, 0.07, 0.26, 0, topBase - 0.01, 0.06);
    } else if (hood === 'triangle') {
      const baseW = outerW + 0.56;
      const pedH = baseW * 0.23;
      addBox(g, mats.stoneLight, baseW + 0.06, 0.12, 0.38, 0, topBase + 0.06, 0.11);
      const ped = meshFromGeometry(
        g,
        trianglePedimentGeometry(baseW, pedH, 0.22),
        mats.stoneTrim,
        { name: 'pediment' },
      );
      ped.position.set(0, topBase + 0.12, 0.02);
      // 山花内的圆形饰章
      const rosette = addSphere(g, mats.stoneLight, 0.1, 0, topBase + 0.12 + pedH * 0.36, 0.27);
      rosette.scale.set(1, 1, 0.3);
      // 两侧檐口端块
      for (const s of [-1, 1]) {
        addBox(g, mats.stoneCarved, 0.16, 0.08, 0.32, s * (baseW / 2 - 0.06), topBase + 0.02, 0.1);
      }
    }

    // 8) 半高护窗铁栏（用于底层落地窗）
    if (guard) {
      const geo = straightRailingGeometry(width + border * 1.3, guardHeight, {
        barSpacing: 0.15,
        finials: true,
        rings: guardRings,
        tube: 0.021,
      });
      const rail = new THREE.Mesh(geo, mats.iron);
      rail.position.set(0, 0.03, 0.25 + outerBorder);
      rail.castShadow = true;
      rail.name = 'window-guard';
      g.add(rail);
    }

    return g;
  }

  /**
   * 双扇玻璃木门（可为圆拱顶）。原点在门洞底边中心，正面朝 +Z。
   * 用作入口门扇、后花园门与敞廊门；直接贴在墙面或墙洞后方。
   */
  function createDoorPanel(opts = {}) {
    const {
      width = 2.9,
      height = 3.55,
      type = 'round',
      variant = 2,
      name = 'door-panel',
      handles = true,
    } = opts;
    const g = new THREE.Group();
    g.name = name;
    const hw = width / 2;
    const m = archMetrics(width, height, type);
    const rectH = type === 'round' || type === 'segmental' ? m.spring : height;

    // 背板（深色木），保证拱顶轮廓完整
    const backShape = new THREE.Shape();
    backShape.moveTo(-hw, 0);
    backShape.lineTo(hw, 0);
    if (type === 'round') {
      backShape.lineTo(hw, m.spring);
      backShape.absarc(0, m.spring, hw, 0, Math.PI, false);
      backShape.lineTo(-hw, 0);
    } else {
      backShape.lineTo(hw, height);
      backShape.lineTo(-hw, height);
      backShape.lineTo(-hw, 0);
    }
    backShape.closePath();
    const backGeo = new THREE.ShapeGeometry(backShape);
    const back = new THREE.Mesh(backGeo, mats.woodDark);
    back.position.z = 0.0;
    g.add(back);

    // 玻璃
    const glass = new THREE.Mesh(getGlass(width, height, type), mats.windowMats[Math.abs(variant) % 3]);
    glass.position.z = 0.015;
    g.add(glass);

    const zF = 0.075;
    const zR = 0.12;
    const stile = 0.13;
    const mid = 0.1;

    // 侧框与中缝
    for (const s of [-1, 1]) {
      addBox(g, mats.wood, stile, rectH, 0.09, s * (hw - stile / 2), rectH / 2, zF);
      addBox(g, mats.wood, 0.06, rectH, 0.05, s * (hw - stile - 0.03), rectH / 2, zF + 0.02, { cast: false });
    }
    addBox(g, mats.wood, mid, rectH, 0.09, 0, rectH / 2, zF);
    addBox(g, mats.bronze, 0.022, rectH, 0.03, 0, rectH / 2, zR + 0.02, { cast: false });

    // 下部实木裙板与横档
    const bottomH = 1.02;
    const railH = 0.12;
    const panelW = (width - stile * 2 - mid) / 2;
    for (const s of [-1, 1]) {
      const cx = s * (mid / 2 + panelW / 2);
      // 实木底板
      addBox(g, mats.wood, panelW, bottomH + 0.02, 0.075, cx, bottomH / 2 + 0.04, zF + 0.005);
      // 凸起门芯板
      addBox(g, mats.woodDark, panelW - 0.24, bottomH - 0.28, 0.035, cx, bottomH / 2 + 0.05, zR);
      addBox(g, mats.wood, panelW - 0.34, bottomH - 0.38, 0.02, cx, bottomH / 2 + 0.05, zR + 0.02, { cast: false });
      // 细铜条嵌线
      addBox(g, mats.brass, panelW - 0.26, 0.018, 0.02, cx, bottomH - 0.11, zR + 0.03, { cast: false });
    }
    addBox(g, mats.wood, width - stile * 1.6, railH, 0.1, 0, bottomH + 0.05, zF + 0.01);
    addBox(g, mats.wood, width - stile * 1.6, railH, 0.1, 0, rectH - railH / 2, zF + 0.01);
    // 中部横档（大致在 2/3 高度）
    addBox(g, mats.wood, width - stile * 1.6, railH * 0.85, 0.09, 0, bottomH + (rectH - bottomH - railH) / 2, zF + 0.01);

    // 门把手
    if (handles) {
      for (const s of [-1, 1]) {
        addBox(g, mats.brass, 0.035, 0.34, 0.04, s * 0.16, 1.42, zR + 0.04);
        addBox(g, mats.brass, 0.035, 0.2, 0.04, s * 0.16, 1.42, zR + 0.015, { cast: false });
        for (const dy of [-0.17, 0.17]) {
          const knob = addSphere(g, mats.brass, 0.046, s * 0.16, 1.42 + dy, zR + 0.07, { segments: 12, rings: 8 });
          knob.scale.z = 0.8;
        }
      }
    }

    return g;
  }

  return { createWindow, createDoorPanel };
}
