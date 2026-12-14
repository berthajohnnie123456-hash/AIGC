import * as THREE from 'three';
import { canvasTexture, pixelNoise, seededRandom, clamp } from './utils.js';

/* 象牙白石灰岩砌块（同时用作凹凸贴图） */
function drawLimestone(ctx, w, h) {
  const rng = seededRandom(11);
  ctx.fillStyle = '#ddd5c6';
  ctx.fillRect(0, 0, w, h);

  // 大尺度色斑 / 水渍
  for (let i = 0; i < 36; i++) {
    const x = rng() * w;
    const y = rng() * h;
    const r = 40 + rng() * 110;
    const light = rng() > 0.48;
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, light ? 'rgba(255,250,238,0.16)' : 'rgba(120,105,82,0.10)');
    g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);
  }
  pixelNoise(ctx, w, h, 14, rng, true);

  // 横向砌缝 + 交错竖缝（8 皮，每皮 4 块）
  const course = h / 8;
  ctx.lineWidth = 2.2;
  for (let row = 0; row < 8; row++) {
    const y = row * course;
    ctx.strokeStyle = 'rgba(88,78,62,0.36)';
    ctx.beginPath();
    ctx.moveTo(0, y + 0.5);
    ctx.lineTo(w, y + 0.5);
    ctx.stroke();
    ctx.strokeStyle = 'rgba(255,250,240,0.30)';
    ctx.beginPath();
    ctx.moveTo(0, y + 2.6);
    ctx.lineTo(w, y + 2.6);
    ctx.stroke();

    const offset = row % 2 === 0 ? 0 : w / 8;
    for (let c = 0; c < 4; c++) {
      const x = ((c * w) / 4 + offset) % w;
      ctx.strokeStyle = 'rgba(88,78,62,0.28)';
      ctx.beginPath();
      ctx.moveTo(x + 0.5, y);
      ctx.lineTo(x + 0.5, y + course);
      ctx.stroke();
      ctx.strokeStyle = 'rgba(255,250,240,0.22)';
      ctx.beginPath();
      ctx.moveTo(x + 2.6, y);
      ctx.lineTo(x + 2.6, y + course);
      ctx.stroke();
    }
  }
}

/* 蓝灰色石板瓦屋面 */
function drawSlate(ctx, w, h) {
  const rng = seededRandom(23);
  ctx.fillStyle = '#3c415a';
  ctx.fillRect(0, 0, w, h);

  for (let i = 0; i < 46; i++) {
    const x = rng() * w;
    const y = rng() * h;
    const r = 26 + rng() * 90;
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, rng() > 0.5 ? 'rgba(126,135,178,0.23)' : 'rgba(15,17,30,0.25)');
    g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = g;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);
  }
  // 瓦片层叠的横向排缝
  const rows = 8;
  for (let r = 0; r < rows; r++) {
    const y = (r * h) / rows;
    ctx.fillStyle = 'rgba(12,14,24,0.42)';
    ctx.fillRect(0, y, w, 3);
    ctx.fillStyle = 'rgba(150,160,205,0.14)';
    ctx.fillRect(0, y + 3, w, 2);
    const off = (r % 2) * 32;
    for (let x = off; x < w; x += 64) {
      ctx.fillStyle = 'rgba(12,14,24,0.30)';
      ctx.fillRect(x, y, 2, h / rows);
    }
  }
  pixelNoise(ctx, w, h, 16, rng, false);
}

/* 前庭铺地：暖灰色石板 */
function drawPavers(ctx, w, h) {
  const rng = seededRandom(37);
  ctx.fillStyle = '#9a9286';
  ctx.fillRect(0, 0, w, h);

  const cols = 4;
  const rows = 8;
  const sw = w / cols;
  const sh = h / rows;
  for (let r = 0; r < rows; r++) {
    const offset = (r % 2) * sw * 0.5 + (rng() - 0.5) * 4;
    for (let c = -1; c < cols + 1; c++) {
      const x = c * sw + offset;
      const y = r * sh;
      const tone = 142 + Math.floor(rng() * 28);
      ctx.fillStyle = `rgb(${tone + 8},${tone + 2},${tone - 9})`;
      ctx.fillRect(x + 2, y + 2, sw - 4, sh - 4);
      // 石板内部轻微斑驳
      for (let k = 0; k < 3; k++) {
        const g = ctx.createRadialGradient(
          x + rng() * sw, y + rng() * sh, 2, x + rng() * sw, y + rng() * sh, sw * 0.5,
        );
        g.addColorStop(0, rng() > 0.5 ? 'rgba(255,246,228,0.12)' : 'rgba(60,52,42,0.10)');
        g.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = g;
        ctx.fillRect(x + 2, y + 2, sw - 4, sh - 4);
      }
    }
  }
  ctx.strokeStyle = 'rgba(55,47,38,0.55)';
  ctx.lineWidth = 3;
  for (let r = 0; r <= rows; r++) {
    ctx.beginPath();
    ctx.moveTo(0, r * sh);
    ctx.lineTo(w, r * sh);
    ctx.stroke();
  }
  for (let r = 0; r < rows; r++) {
    const offset = (r % 2) * sw * 0.5;
    for (let c = -1; c < cols + 1; c++) {
      const x = c * sw + offset;
      ctx.beginPath();
      ctx.moveTo(x, r * sh);
      ctx.lineTo(x, (r + 1) * sh);
      ctx.stroke();
    }
  }
  pixelNoise(ctx, w, h, 16, rng, true);
}

/* 草坪 */
function drawGrass(ctx, w, h) {
  const rng = seededRandom(53);
  ctx.fillStyle = '#32482c';
  ctx.fillRect(0, 0, w, h);
  for (let i = 0; i < 90; i++) {
    const x = rng() * w;
    const y = rng() * h;
    const r = 14 + rng() * 50;
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, rng() > 0.5 ? 'rgba(105,132,70,0.28)' : 'rgba(18,32,16,0.34)');
    g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = g;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);
  }
  for (let i = 0; i < 900; i++) {
    const x = rng() * w;
    const y = rng() * h;
    ctx.strokeStyle = rng() > 0.5 ? 'rgba(132,164,86,0.35)' : 'rgba(22,38,18,0.42)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + (rng() - 0.5) * 3, y - 2 - rng() * 4);
    ctx.stroke();
  }
  pixelNoise(ctx, w, h, 18, rng, false);
}

/* 花坛覆盖土 */
function drawMulch(ctx, w, h) {
  const rng = seededRandom(59);
  ctx.fillStyle = '#3a2f25';
  ctx.fillRect(0, 0, w, h);
  for (let i = 0; i < 400; i++) {
    ctx.fillStyle = rng() > 0.5 ? 'rgba(92,72,52,0.35)' : 'rgba(20,15,11,0.4)';
    ctx.fillRect(rng() * w, rng() * h, 2 + rng() * 5, 1 + rng() * 2);
  }
  pixelNoise(ctx, w, h, 16, rng, true);
}

/* 暖色窗景（3 个变体：帘幕位置与亮度不同） */
function drawWindowScene(ctx, w, h, variant) {
  const rng = seededRandom(101 + variant * 17);

  const base = ctx.createLinearGradient(0, 0, 0, h);
  base.addColorStop(0, variant === 1 ? '#7a4e28' : '#4f3521');
  base.addColorStop(0.35, variant === 0 ? '#d69448' : '#c9843e');
  base.addColorStop(0.72, variant === 2 ? '#e3a44f' : '#b87835');
  base.addColorStop(1, variant === 1 ? '#6f4725' : '#57371f');
  ctx.fillStyle = base;
  ctx.fillRect(0, 0, w, h);

  // 室内顶灯 / 吊灯晕
  const cx = w * (0.5 + (variant - 1) * 0.08);
  const cy = h * 0.36;
  const glow = ctx.createRadialGradient(cx, cy, 4, cx, cy, w * 0.9);
  glow.addColorStop(0, variant === 2 ? 'rgba(255,240,190,0.96)' : 'rgba(255,231,168,0.86)');
  glow.addColorStop(0.35, 'rgba(255,200,115,0.46)');
  glow.addColorStop(1, 'rgba(255,170,80,0)');
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, w, h);

  // 室内深处的墙面与挂画剪影
  ctx.fillStyle = 'rgba(70,40,20,0.24)';
  ctx.fillRect(w * 0.12, h * 0.16, w * 0.76, h * 0.06);
  ctx.fillStyle = 'rgba(96,52,22,0.34)';
  if (variant !== 1) ctx.fillRect(w * 0.24, h * 0.22, w * 0.2, h * 0.26);
  if (variant === 2) ctx.fillRect(w * 0.58, h * 0.18, w * 0.16, h * 0.3);

  // 地面家具 / 花瓶剪影
  if (variant === 0) {
    ctx.fillStyle = 'rgba(56,32,16,0.46)';
    ctx.beginPath();
    ctx.ellipse(w * 0.66, h * 0.86, w * 0.12, h * 0.2, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillRect(w * 0.55, h * 0.86, w * 0.22, h * 0.14);
  } else if (variant === 2) {
    ctx.fillStyle = 'rgba(42,25,13,0.52)';
    ctx.fillRect(w * 0.08, h * 0.8, w * 0.3, h * 0.2);
    ctx.beginPath();
    ctx.arc(w * 0.74, h * 0.58, w * 0.07, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillRect(w * 0.725, h * 0.62, w * 0.03, h * 0.26);
  }

  // 帘幕：两侧垂落的布幔
  const curtainWidth = variant === 1 ? 0.24 : variant === 0 ? 0.19 : 0.15;
  for (const side of [-1, 1]) {
    const edge = side < 0 ? 0 : w;
    const cw = w * curtainWidth;
    const cg = ctx.createLinearGradient(edge, 0, edge - side * cw, 0);
    cg.addColorStop(0, 'rgba(250,226,181,0.74)');
    cg.addColorStop(0.55, 'rgba(232,194,137,0.48)');
    cg.addColorStop(1, 'rgba(160,108,58,0.05)');
    ctx.fillStyle = cg;
    ctx.beginPath();
    ctx.moveTo(edge, 0);
    ctx.lineTo(edge - side * cw, 0);
    for (let i = 0; i <= 12; i++) {
      const yy = (i / 12) * h;
      const sway = Math.sin(i * 0.9 + variant) * w * 0.028 + side * w * 0.008 * Math.sin(i * 1.7);
      ctx.lineTo(edge - side * (cw + sway), yy);
    }
    ctx.closePath();
    ctx.fill();

    // 布褶
    for (let k = 1; k <= 4; k++) {
      const x0 = edge - side * (cw * k) / 5;
      ctx.strokeStyle = 'rgba(255,242,214,0.16)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x0, 0);
      ctx.bezierCurveTo(x0 + side * 6, h * 0.35, x0 - side * 7, h * 0.7, x0 + side * 3, h);
      ctx.stroke();
    }
  }

  // 顶部帷幔
  const top = ctx.createLinearGradient(0, 0, 0, h * 0.16);
  top.addColorStop(0, 'rgba(56,32,14,0.66)');
  top.addColorStop(1, 'rgba(56,32,14,0)');
  ctx.fillStyle = top;
  ctx.fillRect(0, 0, w, h * 0.18);

  // 边缘略暗，让窗框压得住
  const vig = ctx.createRadialGradient(w / 2, h / 2, w * 0.15, w / 2, h / 2, h * 0.72);
  vig.addColorStop(0, 'rgba(0,0,0,0)');
  vig.addColorStop(1, 'rgba(30,14,4,0.4)');
  ctx.fillStyle = vig;
  ctx.fillRect(0, 0, w, h);

  pixelNoise(ctx, w, h, 7, rng, false);
}

/* 水波法线贴图（DataTexture，可平铺） */
function makeWaterNormal(size = 128) {
  const rng = seededRandom(71);
  const phases = [rng() * 6.28, rng() * 6.28, rng() * 6.28, rng() * 6.28];
  const height = (x, y) => {
    const u = (x / size) * Math.PI * 2;
    const v = (y / size) * Math.PI * 2;
    return (
      Math.sin(u * 3 + v * 1 + phases[0]) * 0.5 +
      Math.sin(v * 4 - u * 1 + phases[1]) * 0.38 +
      Math.sin((u + v) * 6 + phases[2]) * 0.2 +
      Math.cos(u * 2 - v * 5 + phases[3]) * 0.18
    );
  };
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const dx = height(x + 1, y) - height(x - 1, y);
      const dy = height(x, y + 1) - height(x, y - 1);
      const nx = -dx * 1.35;
      const ny = -dy * 1.35;
      const nz = 1;
      const l = Math.hypot(nx, ny, nz);
      const i = (y * size + x) * 4;
      data[i] = clamp(Math.round(((nx / l) * 0.5 + 0.5) * 255), 0, 255);
      data[i + 1] = clamp(Math.round(((ny / l) * 0.5 + 0.5) * 255), 0, 255);
      data[i + 2] = clamp(Math.round(((nz / l) * 0.5 + 0.5) * 255), 0, 255);
      data[i + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.colorSpace = THREE.NoColorSpace;
  tex.repeat.set(2.5, 2.5);
  tex.needsUpdate = true;
  return tex;
}

/* 软圆斑（喷泉水珠用） */
function makeDropletTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(32, 32, 1, 32, 32, 30);
  g.addColorStop(0, 'rgba(255,255,255,1)');
  g.addColorStop(0.35, 'rgba(220,242,255,0.82)');
  g.addColorStop(1, 'rgba(190,228,255,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 64);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

export function createTextures() {
  const limestone = canvasTexture(512, 512, drawLimestone, { repeat: [1, 1] });
  const slate = canvasTexture(512, 512, drawSlate, { anisotropy: 8 });
  const pavers = canvasTexture(512, 512, drawPavers, { anisotropy: 8 });
  const grass = canvasTexture(256, 256, drawGrass, { anisotropy: 4 });
  const mulch = canvasTexture(256, 256, drawMulch, { anisotropy: 4 });
  const windowScenes = [0, 1, 2].map((v) =>
    canvasTexture(256, 512, (ctx, w, h) => drawWindowScene(ctx, w, h, v), {
      wrap: false,
      anisotropy: 8,
    }),
  );
  const waterNormal = makeWaterNormal();
  const droplet = makeDropletTexture();

  return {
    limestone,
    slate,
    pavers,
    grass,
    mulch,
    windowScenes,
    waterNormal,
    droplet,
  };
}
