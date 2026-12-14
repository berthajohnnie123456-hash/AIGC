// 驱动本机 Edge 无头模式运行 exporter.html，把 Three.js 场景导出为两套 GLB，
// 写回 blender/ 目录并用 validate-glb.mjs 做结构校验。
//
// 用法（在项目根目录或 blender 目录均可）：
//   node blender/tools/export-gltf.mjs
// 前置：已运行 blender/tools/build-exporter.cmd（或已存在 tools/exporter.bundle.js）。
// 依赖：Windows + Microsoft Edge / Chrome + Node 22+。不安装任何 npm 包。

import { spawn, spawnSync } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync, mkdirSync, statSync } from 'node:fs';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { validateGlbBuffer } from './validate-glb.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BLENDER_DIR = path.resolve(__dirname, '..');
const PACKAGE_JSON = path.join(BLENDER_DIR, '..', 'web', 'node_modules', 'three', 'package.json');

const EDGE_CANDIDATES = [
  process.env.EDGE_PATH,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
].filter(Boolean);
const edgePath = EDGE_CANDIDATES.find((p) => existsSync(p));
if (!edgePath) {
  console.error('找不到 Edge / Chrome。可用 EDGE_PATH 环境变量指定。');
  process.exit(2);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

class CDP {
  constructor(url) {
    this.url = url;
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();
    this.ws = null;
  }
  async open() {
    await new Promise((resolve, reject) => {
      const ws = new WebSocket(this.url);
      this.ws = ws;
      const timer = setTimeout(() => reject(new Error('CDP WebSocket 连接超时')), 10000);
      ws.addEventListener('open', () => {
        clearTimeout(timer);
        resolve();
      });
      ws.addEventListener('error', (ev) => {
        clearTimeout(timer);
        reject(new Error(`CDP WebSocket 连接失败: ${ev.message || 'error'}`));
      });
      ws.addEventListener('message', (ev) => {
        let msg;
        try {
          msg = JSON.parse(ev.data);
        } catch {
          return;
        }
        if (msg.id) {
          const p = this.pending.get(msg.id);
          if (!p) return;
          this.pending.delete(msg.id);
          if (msg.error) p.reject(new Error(`${msg.error.message} (${JSON.stringify(msg.error.data || '')})`));
          else p.resolve(msg.result);
        } else if (msg.method) {
          const arr = this.listeners.get(msg.method);
          if (arr) for (const fn of arr) fn(msg.params);
        }
      });
    });
  }
  on(method, fn) {
    if (!this.listeners.has(method)) this.listeners.set(method, []);
    this.listeners.get(method).push(fn);
  }
  send(method, params = {}) {
    return new Promise((resolve, reject) => {
      const id = this.nextId++;
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    try {
      this.ws?.close();
    } catch {}
  }
}

async function waitForDevtools(port, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      if (res.ok) {
        const list = await res.json();
        const page = list.find((t) => t.type === 'page');
        if (page?.webSocketDebuggerUrl) return page.webSocketDebuggerUrl;
      }
    } catch {}
    await sleep(150);
  }
  throw new Error('等待 Edge DevTools 端口超时');
}

function sha256(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

function shortHash(buf) {
  return sha256(buf).slice(0, 16).toUpperCase();
}

async function main() {
  const bundlePath = path.join(__dirname, 'exporter.bundle.js');
  if (!existsSync(bundlePath)) {
    throw new Error('缺少 tools/exporter.bundle.js，请先运行 blender/tools/build-exporter.cmd');
  }
  const pageUrl = pathToFileURL(path.join(__dirname, 'exporter.html')).href;
  const port = 9700 + Math.floor(Math.random() * 200);
  const profileDir = await mkdtemp(path.join(tmpdir(), 'villa-gltf-edge-'));
  const args = [
    '--headless=new',
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${profileDir}`,
    '--window-size=1600,1000',
    '--force-device-scale-factor=1',
    '--hide-scrollbars',
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-extensions',
    '--disable-background-networking',
    '--disable-component-update',
    '--disable-sync',
    '--mute-audio',
    '--ignore-gpu-blocklist',
    '--enable-gpu',
    'about:blank',
  ];
  const child = spawn(edgePath, args, { stdio: 'ignore' });

  let cdp;
  let exitCode = 0;
  try {
    const wsUrl = await waitForDevtools(port);
    cdp = new CDP(wsUrl);
    await cdp.open();

    const consoleErrors = [];
    const consoleWarns = [];
    const exceptions = [];
    cdp.on('Runtime.consoleAPICalled', (p) => {
      const text = p.args.map((a) => a.value ?? a.description ?? '').join(' ');
      if (p.type === 'error') consoleErrors.push(text);
      else if (p.type === 'warning') consoleWarns.push(text);
    });
    cdp.on('Runtime.exceptionThrown', (p) => {
      exceptions.push(p.exceptionDetails?.exception?.description || p.exceptionDetails?.text || 'unknown exception');
    });

    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');

    const evalJS = async (expression, awaitPromise = false) => {
      const res = await cdp.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise });
      if (res.exceptionDetails) {
        throw new Error(`页面脚本异常: ${res.exceptionDetails.exception?.description || res.exceptionDetails.text}`);
      }
      return res.result?.value;
    };

    await cdp.send('Page.navigate', { url: pageUrl });
    const readyDeadline = Date.now() + 30000;
    let ready = false;
    while (Date.now() < readyDeadline) {
      ready = await evalJS('!!(window.__EXPORT__ && window.__EXPORT__.ready)');
      if (ready) break;
      await sleep(150);
    }
    if (!ready) throw new Error('导出器页面未就绪（exporter.bundle.js 可能加载失败）');
    console.log('导出器已加载，开始在无头浏览器中重建场景并导出两套 GLB…');
    await evalJS('window.__EXPORT__.buildAll().catch(() => {})');

    const start = Date.now();
    let seenLogs = 0;
    let statusObj = null;
    while (Date.now() - start < 360000) {
      statusObj = await evalJS('window.__EXPORT__.getStatus()');
      if (statusObj && Array.isArray(statusObj.logs)) {
        for (; seenLogs < statusObj.logs.length; seenLogs++) console.log('  ' + statusObj.logs[seenLogs]);
      }
      if (statusObj && statusObj.status === 'done') break;
      if (statusObj && statusObj.status === 'error') throw new Error(`导出失败：${statusObj.error}`);
      await sleep(500);
    }
    if (!statusObj || statusObj.status !== 'done') throw new Error('导出超时（6 分钟）');

    const summary = await evalJS('window.__EXPORT__.summary()');
    if (!summary.results.full || !summary.results.compact) throw new Error('导出结果不完整');

    const fetchField = async (key, field, totalLen) => {
      const CHUNK = 2000000;
      let out = '';
      for (let pos = 0; pos < totalLen; pos += CHUNK) {
        const part = await evalJS(`window.__EXPORT__.getChunk(${JSON.stringify(key)}, ${JSON.stringify(field)}, ${pos}, ${CHUNK})`);
        if (typeof part !== 'string' || part.length === 0) throw new Error(`读取 ${key}.${field} 分块失败（pos=${pos}）`);
        out += part;
      }
      return out;
    };

    console.log('正在取回导出结果并写盘…');
    const fullB64 = await fetchField('full', 'glb', summary.results.full.b64Length);
    const compactB64 = await fetchField('compact', 'glb', summary.results.compact.b64Length);
    const fullPng = await fetchField('full', 'png', summary.results.full.pngB64Length);
    const compactPng = await fetchField('compact', 'png', summary.results.compact.pngB64Length);

    const outputs = [
      { key: 'full', file: 'villa-full-editable.glb', preview: 'previews/full-editable.png', b64: fullB64, png: fullPng, meta: summary.results.full.meta },
      { key: 'compact', file: 'villa-lightweight-merged.glb', preview: 'previews/lightweight-merged.png', b64: compactB64, png: compactPng, meta: summary.results.compact.meta },
    ];
    mkdirSync(path.join(BLENDER_DIR, 'previews'), { recursive: true });

    const manifest = {
      generatedAt: new Date().toISOString(),
      sourceProject: 'european-villa-threejs',
      generator: 'Three.js GLTFExporter (browser, binary GLB, trs=true, embedImages=true)',
      threeVersion: existsSync(PACKAGE_JSON) ? JSON.parse(readFileSync(PACKAGE_JSON, 'utf8')).version : '0.180.0',
      toolVersions: { node: process.version, edge: edgePath },
      scope: {
        format: 'glTF 2.0 Binary (.glb)',
        waterFeatures: 'excluded (fountain basins retained; water surfaces, jets, streams, droplets removed)',
        cameraAndLights: 'excluded (geometry + materials only)',
        animations: 'none (static scene)',
        instancedMeshes: 'baked to plain meshes; flower clusters simplified to low-poly octahedra',
        materials: 'PBR metallic-roughness with embedded PNG textures; bump maps are not part of glTF and are omitted',
      },
      variants: [],
      browser: {
        consoleErrors,
        consoleWarnings: consoleWarns,
        exceptions,
      },
    };

    let allOk = true;
    for (const o of outputs) {
      const glb = Buffer.from(o.b64, 'base64');
      const abs = path.join(BLENDER_DIR, o.file);
      await writeFile(abs, glb);
      const png = Buffer.from(o.png, 'base64');
      await writeFile(path.join(BLENDER_DIR, o.preview), png);

      const validation = validateGlbBuffer(glb, o.file);
      if (!validation.ok) allOk = false;
      const meta = o.meta;
      const roundTrip = meta.stats;

      // 额外的语义断言
      const semanticErrors = [];
      if (validation.ok) {
        if (validation.stats.cameras !== 0) semanticErrors.push('包含相机');
        if (validation.stats.animations !== 0) semanticErrors.push('包含动画');
        if (validation.stats.externalUris !== 0) semanticErrors.push('包含外部 URI');
        if (validation.stats.images === 0) semanticErrors.push('没有内嵌贴图');
        if (validation.stats.triangles === 0) semanticErrors.push('没有三角形');
        if (validation.stats.extensionsUsed.includes('KHR_lights_punctual')) semanticErrors.push('包含灯光扩展');
        if (validation.stats.extensionsUsed.includes('EXT_mesh_gpu_instancing')) semanticErrors.push('仍使用实例化扩展');
        if (roundTrip.emptyMeshes !== 0) semanticErrors.push(`回读出现空网格 ${roundTrip.emptyMeshes} 个`);
        if (roundTrip.meshes !== validation.stats.meshNodes) semanticErrors.push(`回读网格数 ${roundTrip.meshes} 与 glTF mesh 节点数 ${validation.stats.meshNodes} 不一致`);
        if (roundTrip.triangles !== validation.stats.triangles) semanticErrors.push(`回读三角形数 ${roundTrip.triangles} 与统计 ${validation.stats.triangles} 不一致`);
      }
      if (semanticErrors.length) allOk = false;

      manifest.variants.push({
        key: o.key,
        file: o.file,
        preview: o.preview,
        bytes: glb.length,
        mb: +(glb.length / 1024 / 1024).toFixed(2),
        sha256: sha256(glb),
        sha256Short: shortHash(glb),
        previewBytes: png.length,
        previewSha256Short: shortHash(png),
        browserStats: roundTrip,
        instancedBaked: meta.instancedBaked,
        merge: meta.merge,
        structuralValidation: { ok: validation.ok, errors: validation.errors, warnings: validation.warnings, stats: validation.stats },
        semanticErrors,
      });

      console.log('');
      console.log(`=== ${o.file} ===`);
      console.log(`  大小: ${(glb.length / 1024 / 1024).toFixed(2)} MB   sha256:${shortHash(glb)}`);
      console.log(`  节点 ${validation.stats.nodes}（网格节点 ${validation.stats.meshNodes}） · 三角形 ${validation.stats.triangles.toLocaleString()} · 材质 ${validation.stats.materials} · 贴图 ${validation.stats.textures}（图片 ${validation.stats.images}）`);
      console.log(`  扩展: ${validation.stats.extensionsUsed.length ? validation.stats.extensionsUsed.join(', ') : '（无）'}`);
      console.log(`  结构校验: ${validation.ok ? 'PASS' : 'FAIL'}${validation.errors.length ? ' — ' + validation.errors.join(' | ') : ''}`);
      if (validation.warnings.length) console.log(`  结构提示: ${validation.warnings.join(' | ')}`);
      console.log(`  回读校验: ${roundTrip.meshes} 个网格、${roundTrip.triangles.toLocaleString()} 三角形、${roundTrip.images} 张内嵌贴图、空网格 ${roundTrip.emptyMeshes}`);
      console.log(`  语义断言: ${semanticErrors.length ? 'FAIL — ' + semanticErrors.join(' | ') : 'PASS'}`);
    }

    if (consoleErrors.length || exceptions.length) {
      allOk = false;
      console.error('\n页面错误：', [...consoleErrors, ...exceptions].join(' | '));
    }
    if (consoleWarns.length) console.log(`\n导出器控制台提示（${consoleWarns.length} 条）：${consoleWarns.slice(0, 6).join(' | ')}`);

    // 全场景对比断言
    const [vf, vc] = manifest.variants;
    if (vf.structuralValidation.ok && vc.structuralValidation.ok) {
      if (!(vc.browserStats.meshes < vf.browserStats.meshes)) {
        allOk = false;
        console.error('轻量版网格数没有少于完整版，请检查合批');
      }
      if (!(vc.bytes < vf.bytes)) console.log('提示：轻量版体积未明显小于完整版（材质贴图占主导）');
    }
    manifest.result = allOk ? 'PASS' : 'FAIL';
    await writeFile(path.join(BLENDER_DIR, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
    console.log(`\n结果: ${manifest.result}；清单已写入 blender/manifest.json`);
    if (!allOk) exitCode = 1;
  } catch (err) {
    console.error('导出脚本异常：', err && err.stack ? err.stack : err);
    exitCode = 1;
  } finally {
    if (cdp) cdp.close();
    if (child.pid) {
      if (process.platform === 'win32') spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' });
      else child.kill('SIGKILL');
    }
    await sleep(400);
    for (let i = 0; i < 3; i++) {
      try {
        await rm(profileDir, { recursive: true, force: true });
        break;
      } catch {
        await sleep(400);
      }
    }
  }
  process.exit(exitCode);
}

main();
