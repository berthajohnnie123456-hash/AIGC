// 无头 Edge 验收脚本：用 file:// 直接打开页面，检查离线加载、截图与交互。
// 用法：node tools/verify.mjs            （生成 screenshots/ 下的验收图与摘要）
//       node tools/verify.mjs --no-shots （只跑交互与资源检查）
// 依赖：Windows + Microsoft Edge + Node 22+（内置 WebSocket / fetch）。
// 不会安装任何依赖，也不会修改项目源码。

import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdtemp, writeFile, rm, mkdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const SHOTS = path.join(ROOT, 'screenshots');
const NO_SHOTS = process.argv.includes('--no-shots');
const SNAP_ONLY = process.argv.includes('--snap');
const argValue = (name, fallback = '') => {
  const prefix = `--${name}=`;
  const hit = process.argv.find((a) => a.startsWith(prefix));
  return hit ? hit.slice(prefix.length) : fallback;
};

const EDGE_CANDIDATES = [
  process.env.EDGE_PATH,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
].filter(Boolean);

const edgePath = EDGE_CANDIDATES.find((p) => existsSync(p));
if (!edgePath) {
  console.error('找不到 Edge / Chrome 可执行文件。可用 EDGE_PATH 环境变量指定。');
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

async function main() {
  if (!existsSync(path.join(ROOT, 'app.js'))) {
    throw new Error('缺少 app.js，请先运行 tools/build.ps1');
  }
  if (!NO_SHOTS) await mkdir(SHOTS, { recursive: true });

  const port = 9500 + Math.floor(Math.random() * 400);
  const profileDir = await mkdtemp(path.join(tmpdir(), 'villa-edge-'));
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
    '--disable-features=msEdgeSidebarV2,msEdgeShoppingNudge,msEdgeIdentityFeature',
    '--mute-audio',
    '--ignore-gpu-blocklist',
    ...(process.env.VILLA_SWIFTSHADER === '1'
      ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']
      : ['--enable-gpu']),
    'about:blank',
  ];
  // 注意：在受限沙箱中管道 stdio 会触发 EPERM；这里全部忽略流，只通过 CDP 通信。
  const child = spawn(edgePath, args, { stdio: 'ignore' });
  const edgeStderr = '';

  let cdp;
  let exitCode = 0;
  try {
    const wsUrl = await waitForDevtools(port);
    cdp = new CDP(wsUrl);
    await cdp.open();

    // 收集页面级错误
    const consoleErrors = [];
    const exceptions = [];
    const failedRequests = [];
    const networkRequests = [];
    cdp.on('Runtime.consoleAPICalled', (p) => {
      if (p.type === 'error') consoleErrors.push(p.args.map((a) => a.value ?? a.description ?? '').join(' '));
    });
    cdp.on('Runtime.exceptionThrown', (p) => {
      exceptions.push(p.exceptionDetails?.exception?.description || p.exceptionDetails?.text || 'unknown exception');
    });
    cdp.on('Network.requestWillBeSent', (p) => networkRequests.push(p.request.url));
    cdp.on('Network.loadingFailed', (p) => {
      if (p.canceled) return;
      failedRequests.push(`${p.errorText} ${p.blockedReason || ''}`.trim());
    });

    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Network.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false,
    });

    const evalJS = async (expression, awaitPromise = false) => {
      const res = await cdp.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise });
      if (res.exceptionDetails) {
        throw new Error(`页面脚本异常: ${res.exceptionDetails.exception?.description || res.exceptionDetails.text}`);
      }
      return res.result?.value;
    };
    const waitFrames = () => evalJS('new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))', true);
    const waitReady = async () => {
      const deadline = Date.now() + 45000;
      while (Date.now() < deadline) {
        const s = await evalJS('window.__VILLA__ ? { ready: window.__VILLA__.ready, fatal: window.__VILLA__.fatal } : null');
        if (s && s.fatal) throw new Error(`场景初始化失败：${s.fatal}`);
        if (s && s.ready) return;
        await sleep(200);
      }
      throw new Error('等待场景 ready 超时');
    };
    const pageUrl = (query) => pathToFileURL(path.join(ROOT, 'index.html')).href + query;
    let currentUrl = '';
    const openPage = async (query) => {
      const url = pageUrl(query);
      if (currentUrl === url) {
        await cdp.send('Page.reload', { ignoreCache: true });
      } else {
        await cdp.send('Page.navigate', { url });
        currentUrl = url;
      }
      await waitReady();
      await waitFrames();
      // 等加载遮罩淡出（0.75s），避免界面截图里出现半透明残影
      await sleep(950);
      await waitFrames();
    };
    const state = () => evalJS('window.__VILLA__.state()');
    const waitUntil = async (expression, timeoutMs = 7000, interval = 120) => {
      const deadline = Date.now() + timeoutMs;
      let last = null;
      while (Date.now() < deadline) {
        last = await evalJS(expression);
        if (last) return last;
        await sleep(interval);
      }
      return last;
    };
    const shot = async (name) => {
      if (NO_SHOTS) return;
      await waitFrames();
      const res = await cdp.send('Page.captureScreenshot', { format: 'png', fromSurface: true, captureBeyondViewport: false });
      const dest = path.isAbsolute(name) ? name : path.join(SHOTS, name);
      await mkdir(path.dirname(dest), { recursive: true });
      await writeFile(dest, Buffer.from(res.data, 'base64'));
    };

    // 快速单张截图：node tools/verify.mjs --snap --query="?ui=0&view=front" --out=path.png [--eval="..."] [--w=1600 --h=1000]
    if (SNAP_ONLY) {
      const w = parseInt(argValue('w', '1600'), 10);
      const h = parseInt(argValue('h', '1000'), 10);
      await cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
      await openPage(argValue('query', '?ui=0&view=front&mode=dusk'));
      const preEval = argValue('eval', '');
      if (preEval) {
        await evalJS(preEval);
        await sleep(250);
      }
      const outPath = argValue('out', path.join(tmpdir(), 'villa-snap.png'));
      await shot(outPath);
      const s = await state();
      console.log(JSON.stringify({ out: outPath, ready: s.ready, view: s.view, mode: s.mode, camera: s.camera, render: s.render, merge: s.merge, errors: s.errors, consoleErrors, exceptions, external: s.externalResources }, null, 2));
      if (s.errors.length || consoleErrors.length || exceptions.length) exitCode = 1;
      return;
    }

    const report = { steps: [], screenshots: [], checks: [] };
    const check = (name, ok, detail = '') => {
      report.checks.push({ name, ok: !!ok, detail });
      console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}`);
      if (!ok) exitCode = 1;
    };

    /* ============================================================ */
    /* A. 离线页面（ui=0）：四张场景验收截图                          */
    /* ============================================================ */
    await openPage('?ui=0&view=front&mode=dusk');
    let s = await state();
    check('离线 file:// 打开并完成首次渲染', s.ready === true, `frames=${s.render.frames}, calls=${s.render.calls}, tris=${s.render.triangles}`);
    check('静态合批生效（draw call 压到 200 以内，且无失败桶）', s.merge && s.merge.failedBuckets === 0 && s.merge.after < 200 && s.render.calls < 250, JSON.stringify(s.merge));
    check('无运行时错误', s.errors.length === 0 && consoleErrors.length === 0 && exceptions.length === 0, [...s.errors, ...consoleErrors, ...exceptions].join(' | '));
    check('无外部网络资源', s.externalResources.length === 0, s.externalResources.join(', '));
    report.steps.push({ phase: 'offline-front', state: s });
    await shot('front-dusk.png');
    if (!NO_SHOTS) report.screenshots.push('front-dusk.png');

    await evalJS("window.__VILLA__.setView('threeQuarter', true)");
    await waitFrames();
    await sleep(150);
    await shot('three-quarter-dusk.png');
    if (!NO_SHOTS) report.screenshots.push('three-quarter-dusk.png');

    await evalJS("window.__VILLA__.setView('rearSide', true)");
    await waitFrames();
    await sleep(150);
    await shot('rear-side-dusk.png');
    if (!NO_SHOTS) report.screenshots.push('rear-side-dusk.png');

    await evalJS("window.__VILLA__.setMode('day', true); window.__VILLA__.setView('front', true)");
    await waitFrames();
    await sleep(150);
    await shot('front-day.png');
    if (!NO_SHOTS) report.screenshots.push('front-day.png');

    // 线框检查（截到系统临时目录，不进交付文件夹）
    await evalJS("window.__VILLA__.setMode('dusk', true); window.__VILLA__.setView('threeQuarter', true); window.__VILLA__.setWireframe(true)");
    await waitFrames();
    s = await state();
    check('线框模式可切换', s.wireframe === true);
    if (!NO_SHOTS) {
      const res = await cdp.send('Page.captureScreenshot', { format: 'png', fromSurface: true });
      const tmpShot = path.join(tmpdir(), 'villa-wireframe-qa.png');
      await writeFile(tmpShot, Buffer.from(res.data, 'base64'));
      console.log(`      线框 QA 截图（临时）: ${tmpShot}`);
    }
    await evalJS('window.__VILLA__.setWireframe(false); window.__VILLA__.setView(\'front\', true)');

    /* ============================================================ */
    /* B. 带界面页面（ui=1）：布局、面板、热点与交互                   */
    /* ============================================================ */
    await evalJS('window.__VILLA__.setMode(\'dusk\', true)');
    await openPage('?ui=1&view=front&mode=dusk&hotspots=1&panel=1');
    await waitFrames();
    s = await state();
    check('界面模式加载正常', s.panelOpen === true && s.hotspotsVisible === true, `cards=${s.dom.styleCards}, hotspots=${s.dom.hotspots}, visible=${s.dom.hotspotVisible}`);
    check('七个样式要素与热点均已生成', s.dom.styleCards === 7 && s.dom.hotspots === 7);
    await shot('ui-overview.png');
    if (!NO_SHOTS) report.screenshots.push('ui-overview.png');

    // 面板展开时，预设视角应自动向左让位（相机按 framedView 偏移）
    const framedFront = await evalJS("window.__VILLA__.framedView('front')");
    const initialFramed =
      Math.abs(s.camera.position[0] - framedFront.pos[0]) < 0.05 &&
      Math.abs(s.camera.position[2] - framedFront.pos[2]) < 0.05 &&
      framedFront.pos[0] > 1.5;
    check('展开面板时正立面自动左移让位并拉远', initialFramed, `camera=${JSON.stringify(s.camera.position)}, framed=${JSON.stringify(framedFront.pos.map((n) => +n.toFixed(2)))}`);

    // 视角按钮（含镜头补间）
    const expectedTq = await evalJS("window.__VILLA__.framedView('threeQuarter')");
    await evalJS("document.querySelector('#view-buttons [data-view=\"threeQuarter\"]').click()");
    const tweenDone = await waitUntil("(() => { const x = window.__VILLA__.state(); return x.view === 'threeQuarter' && !x.tweening ? x : null; })()", 8000);
    s = tweenDone || (await state());
    const tq = { pos: s.camera.position, target: s.camera.target };
    const tqOk =
      !!tweenDone &&
      Math.abs(tq.pos[0] - expectedTq.pos[0]) < 0.05 &&
      Math.abs(tq.pos[1] - expectedTq.pos[1]) < 0.05 &&
      Math.abs(tq.pos[2] - expectedTq.pos[2]) < 0.05;
    check('点击「3/4 透视」完成镜头补间', tqOk, JSON.stringify(tq));

    // 昼夜切换
    await evalJS("document.querySelector('#mode-buttons [data-mode=\"day\"]').click()");
    const dayDone = await waitUntil("(() => { const x = window.__VILLA__.state(); return x.mode === 'day' && !x.moodTransitioning ? x : null; })()", 8000);
    check('点击「白天」完成日夜过渡', !!dayDone && dayDone.mode === 'day', `mode=${dayDone ? dayDone.mode : 'timeout'}`);
    await evalJS("document.querySelector('#mode-buttons [data-mode=\"dusk\"]').click()");
    await waitUntil("(() => { const x = window.__VILLA__.state(); return x.mode === 'dusk' && !x.moodTransitioning ? x : null; })()", 8000);

    // 点击热点：选中廊厅、展开并滚动卡片
    await evalJS("document.querySelector('.hotspot[data-style=\"loggia\"]').click()");
    const loggia = await waitUntil("(() => { const c = document.querySelector('.style-card[data-style=\"loggia\"]'); const r = c.getBoundingClientRect(); const l = document.querySelector('#style-list').getBoundingClientRect(); const ok = c.classList.contains('is-active') && r.top >= l.top - 2 && r.bottom <= l.bottom + 2; return ok ? { active: c.classList.contains('is-active'), expanded: c.getAttribute('aria-expanded'), inView: true } : null; })()", 4000);
    s = await state();
    check('点击热点选中「转角圆廊」并展开卡片', s.activeStyleId === 'loggia' && !!loggia, JSON.stringify(loggia));

    // 样式卡片点击
    await evalJS("document.querySelector('.style-card[data-style=\"garden\"]').click()");
    await sleep(200);
    s = await state();
    check('点击样式卡片切换解析内容', s.activeStyleId === 'garden');

    // 面板收起 / 展开（伴随构图重新居中 / 左移让位）
    await evalJS("document.querySelector('#btn-panel-close').click()");
    const closedState = await waitUntil("(() => { const x = window.__VILLA__.state(); return x.panelOpen === false && !x.tweening ? x : null; })()", 6000);
    const closedExpected = await evalJS("window.__VILLA__.framedView('threeQuarter')");
    s = closedState || (await state());
    const reframedClosed =
      !!closedState &&
      Math.abs(s.camera.position[0] - closedExpected.pos[0]) < 0.05 &&
      Math.abs(closedExpected.pos[0] - 22.0) < 0.2; // 回到 VIEWS.threeQuarter 的原始 x=22.0
    check('样式面板可收起，构图回到居中', reframedClosed, `camera=${JSON.stringify(s.camera.position)}, expected=${JSON.stringify(closedExpected.pos.map((n) => +n.toFixed(2)))}`);

    await evalJS("document.querySelector('#btn-panel').click()");
    const openedState = await waitUntil("(() => { const x = window.__VILLA__.state(); return x.panelOpen === true && !x.tweening ? x : null; })()", 6000);
    const openedExpected = await evalJS("window.__VILLA__.framedView('threeQuarter')");
    s = openedState || (await state());
    const reframedOpen =
      !!openedState &&
      Math.abs(s.camera.position[0] - openedExpected.pos[0]) < 0.05 &&
      openedExpected.pos[0] > closedExpected.pos[0] + 1.5;
    check('样式面板可重新展开，构图再次左移让位', reframedOpen, `camera=${JSON.stringify(s.camera.position)}, expected=${JSON.stringify(openedExpected.pos.map((n) => +n.toFixed(2)))}`);

    // 热点开关
    await evalJS("document.querySelector('#btn-hotspots').click()");
    await sleep(150);
    const hotHidden = await evalJS("getComputedStyle(document.querySelector('#hotspots')).display === 'none'");
    check('热点标注可隐藏', hotHidden === true);
    await evalJS("document.querySelector('#btn-hotspots').click()");
    await sleep(150);

    // 线框开关
    await evalJS("document.querySelector('#btn-wire').click()");
    await sleep(150);
    s = await state();
    check('界面线框按钮生效', s.wireframe === true);
    await evalJS("document.querySelector('#btn-wire').click()");
    await sleep(150);

    // 自动环绕：开启后相机应运动，点击视角按钮后停止
    await evalJS("document.querySelector('#btn-auto').click()");
    await waitFrames();
    const sAuto1 = await state();
    const autoMoved = await waitUntil("(() => { const x = window.__VILLA__.state(); const p = x.camera.position; const d = Math.hypot(p[0] - " + sAuto1.camera.position[0] + ", p[2] - " + sAuto1.camera.position[2] + "); return d > 0.2 ? { moved: d, autoRotate: x.autoRotate, frames: x.render.frames } : null; })()", 8000);
    check('自动环绕开启后相机持续运动', sAuto1.autoRotate === true && !!autoMoved, autoMoved ? `moved=${autoMoved.moved.toFixed(2)}m` : 'timeout');
    const expectedFront = await evalJS("window.__VILLA__.framedView('front')");
    await evalJS("document.querySelector('#view-buttons [data-view=\"front\"]').click()");
    const frontDone = await waitUntil("(() => { const x = window.__VILLA__.state(); return !x.autoRotate && x.view === 'front' && !x.tweening ? x : null; })()", 8000);
    s = frontDone || (await state());
    const frontOk =
      !!frontDone &&
      s.autoRotate === false &&
      s.view === 'front' &&
      Math.abs(s.camera.position[0] - expectedFront.pos[0]) < 0.05 &&
      Math.abs(s.camera.position[2] - expectedFront.pos[2]) < 0.05;
    check('选择预设视角会停止自动环绕并回到正立面', frontOk, JSON.stringify(s.camera));

    // 鼠标拖动：轨道旋转应接管控制并清除预设视角高亮
    const beforeDrag = (await state()).camera.position;
    await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: 430, y: 560, button: 'left', buttons: 1, clickCount: 1 });
    for (let i = 1; i <= 6; i++) {
      await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 430 + i * 18, y: 560 + i * 5, button: 'left', buttons: 1 });
      await sleep(30);
    }
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: 538, y: 590, button: 'left', buttons: 0, clickCount: 1 });
    await sleep(500);
    const afterDrag = await state();
    const dragMoved = Math.hypot(
      afterDrag.camera.position[0] - beforeDrag[0],
      afterDrag.camera.position[1] - beforeDrag[1],
      afterDrag.camera.position[2] - beforeDrag[2],
    );
    check('鼠标拖动可旋转轨道视角并清除预设高亮', dragMoved > 0.4 && afterDrag.view === null, `moved=${dragMoved.toFixed(2)}m, view=${afterDrag.view}`);
    await evalJS("document.querySelector('#view-buttons [data-view=\"front\"]').click()");
    await waitUntil("(() => { const x = window.__VILLA__.state(); return x.view === 'front' && !x.tweening ? x : null; })()", 6000);

    // 参考图灯箱
    await evalJS("document.querySelector('#btn-reference').click()");
    await sleep(250);
    const lbOpen = await evalJS("!document.querySelector('#lightbox').hidden");
    await evalJS("document.querySelector('#lightbox-close').click()");
    await sleep(200);
    const lbClosed = await evalJS("document.querySelector('#lightbox').hidden === true");
    check('参考图灯箱可打开并关闭', lbOpen && lbClosed);

    /* ============================================================ */
    /* C. 资源与错误汇总                                              */
    /* ============================================================ */
    const ext = networkRequests.filter((u) => /^https?:/i.test(u) && !u.startsWith('http://127.0.0.1') && !u.includes('127.0.0.1'));
    check('整个流程无外部 HTTP(S) 请求', ext.length === 0, ext.join(', '));
    check('整个流程无失败请求', failedRequests.length === 0, failedRequests.join(', '));
    check('整个流程无控制台错误 / 异常', consoleErrors.length === 0 && exceptions.length === 0, [...consoleErrors, ...exceptions].join(' | '));

    const finalState = await state();
    report.finalState = finalState;
    report.consoleErrors = consoleErrors;
    report.exceptions = exceptions;
    report.failedRequests = failedRequests;
    report.externalRequests = ext;
    report.allRequests = networkRequests;

    console.log('\n—— 验收摘要 ——');
    console.log(JSON.stringify({ checks: report.checks.length, failed: report.checks.filter((c) => !c.ok).length, screenshots: report.screenshots, final: { calls: finalState.render.calls, triangles: finalState.render.triangles, geometries: finalState.render.geometries, textures: finalState.render.textures } }, null, 2));
    if (process.argv.includes('--report')) {
      await writeFile(path.join(ROOT, 'tools', 'verify-report.json'), JSON.stringify(report, null, 2));
    }
  } catch (err) {
    console.error('验收脚本异常：', err && err.stack ? err.stack : err);
    if (edgeStderr) console.error(edgeStderr.split('\n').slice(-12).join('\n'));
    exitCode = 1;
  } finally {
    if (cdp) cdp.close();
    if (child.pid) {
      if (process.platform === 'win32') {
        spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' });
      } else {
        child.kill('SIGKILL');
      }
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
