// 把两套 GLB 真正导入本机 Blender，保存为可打开的 .blend，再重新打开并用 EEVEE 渲染预览。
// 用法（在 european-villa-threejs/blender 或项目根目录均可）：
//   node blender/tools/build-blends.mjs
//   node blender/tools/build-blends.mjs --blender="F:\...\blender.exe" [--no-render]
// 可用环境变量 BLENDER_PATH 指定 Blender；默认会查找 F:\SteamLibrary\... 与常见安装路径。
// 依赖：本机已安装 Blender（开发时使用 5.3.0）、Node 22+。无需 npm 包。

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync, mkdtempSync, openSync, closeSync, readSync, statSync, unlinkSync } from 'node:fs';
import { rm } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BLENDER_DIR = path.resolve(__dirname, '..');
const NO_RENDER = process.argv.includes('--no-render');
const argVal = (name) => {
  const hit = process.argv.find((a) => a.startsWith(`--${name}=`));
  return hit ? hit.slice(name.length + 3) : '';
};

const BLENDER_CANDIDATES = [
  argVal('blender'),
  process.env.BLENDER_PATH,
  'F:\\SteamLibrary\\steamapps\\common\\Blender\\blender.exe',
  'C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe',
  'C:\\Program Files\\Blender Foundation\\Blender 4.5\\blender.exe',
  'C:\\Program Files\\Blender Foundation\\Blender 4.4\\blender.exe',
  'C:\\Program Files\\Blender Foundation\\Blender 4.3\\blender.exe',
  'C:\\Program Files\\Blender Foundation\\Blender 4.2\\blender.exe',
  'C:\\Program Files\\Blender Foundation\\Blender 4.1\\blender.exe',
  'C:\\Program Files\\Blender Foundation\\Blender 4.0\\blender.exe',
].filter(Boolean);

function findBlender() {
  const direct = BLENDER_CANDIDATES.find((p) => existsSync(p));
  if (direct) return direct;
  // 在常见根目录下按目录名查找 blender.exe
  const roots = ['F:\\SteamLibrary\\steamapps\\common\\Blender', 'C:\\Program Files\\Blender Foundation', 'D:\\Program Files\\Blender Foundation'];
  for (const root of roots) {
    if (!existsSync(root)) continue;
    for (let major = 5; major >= 3; major--) {
      for (const minor of [3, 2, 1, 0]) {
        const guess = path.join(root, `Blender ${major}.${minor}`, 'blender.exe');
        if (existsSync(guess)) return guess;
      }
    }
  }
  return null;
}

function sha256(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

function runBlender(blender, args, label, logPath) {
  const fd = openSync(logPath, 'w');
  let res;
  try {
    res = spawnSync(blender, args, { stdio: ['ignore', fd, fd], timeout: 30 * 60 * 1000 });
  } finally {
    closeSync(fd);
  }
  const log = () => {
    try {
      return readFileSync(logPath, 'utf8');
    } catch {
      return '';
    }
  };
  if (res.error) throw new Error(`${label} 启动失败：${res.error.message}`);
  if (res.status !== 0) {
    const text = log();
    const tail = text.split(/\r?\n/).filter(Boolean).slice(-35).join('\n');
    throw new Error(`${label} 失败（退出码 ${res.status}）。日志末尾：\n${tail}`);
  }
  return log();
}

async function main() {
  const manifestPath = path.join(BLENDER_DIR, 'manifest.json');
  if (!existsSync(manifestPath)) throw new Error('缺少 blender/manifest.json，请先运行 node tools/export-gltf.mjs');
  const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'));
  if (manifest.result !== 'PASS') throw new Error('manifest.json 当前不是 PASS，请先修复 GLB 导出');
  const variants = manifest.variants || [];
  const full = variants.find((v) => v.key === 'full');
  const compact = variants.find((v) => v.key === 'compact');
  if (!full || !compact) throw new Error('manifest.json 缺少 full / compact 变体');

  const blender = findBlender();
  if (!blender) {
    throw new Error('未找到 Blender。请用 --blender="路径\\blender.exe" 或 BLENDER_PATH 环境变量指定。');
  }
  console.log(`使用 Blender: ${blender}`);

  const tmp = mkdtempSync(path.join(tmpdir(), 'villa-blend-'));
  const plans = [
    {
      v: full,
      key: 'full',
      expectMeshes: full.browserStats.meshes,
      importReport: path.join(tmp, 'import-full.json'),
      verifyReport: path.join(tmp, 'verify-full.json'),
      importLog: path.join(tmp, 'import-full.log'),
      verifyLog: path.join(tmp, 'verify-full.log'),
      blendFile: 'villa-full-editable.blend',
      preview: path.join('previews', 'blender-full-editable.png'),
    },
    {
      v: compact,
      key: 'compact',
      expectMeshes: compact.browserStats.meshes,
      importReport: path.join(tmp, 'import-compact.json'),
      verifyReport: path.join(tmp, 'verify-compact.json'),
      importLog: path.join(tmp, 'import-compact.log'),
      verifyLog: path.join(tmp, 'verify-compact.log'),
      blendFile: 'villa-lightweight-merged.blend',
      preview: path.join('previews', 'blender-lightweight-merged.png'),
    },
  ];

  const importScript = path.join(__dirname, 'import_glb_to_blend.py');
  const verifyScript = path.join(__dirname, 'verify_blend.py');
  const importReports = {};
  const verifyReports = {};
  let blenderVersion = '';
  let allOk = true;

  for (const plan of plans) {
    const glbAbs = path.join(BLENDER_DIR, plan.v.file);
    const blendAbs = path.join(BLENDER_DIR, plan.blendFile);
    const previewAbs = path.join(BLENDER_DIR, plan.preview);
    console.log(`\n=== ${plan.blendFile} ===`);

    // 1) 导入 GLB → 保存 .blend
    runBlender(
      blender,
      ['--background', '--factory-startup', '--python', importScript, '--', '--glb', glbAbs, '--blend', blendAbs, '--variant', plan.key, '--report', plan.importReport],
      `导入 ${plan.v.file}`,
      plan.importLog,
    );
    const imp = JSON.parse(readFileSync(plan.importReport, 'utf8'));
    importReports[plan.key] = imp;
    blenderVersion = imp.blenderVersion || blenderVersion;
    if (!imp.ok) throw new Error(`导入报告 ${plan.key} 不是 ok：${imp.error || ''}`);
    console.log(`  导入并保存成功: ${imp.counts.objects} 对象（${imp.counts.meshes} 网格 / ${imp.counts.empties} 空物体），${imp.counts.triangles.toLocaleString()} 三角形，${imp.counts.materials} 材质，${imp.counts.images} 贴图，${(imp.blendBytes / 1024 / 1024).toFixed(2)} MB`);

    // 2) 重新打开 .blend → 检查 + EEVEE 预览
    const verifyArgs = [
      '--background', blendAbs, '--python', verifyScript, '--',
      '--report', plan.verifyReport,
      '--expect-meshes', String(plan.expectMeshes),
      '--expect-materials', String(plan.v.structuralValidation.stats.materials),
      '--expect-images', String(plan.v.structuralValidation.stats.images),
      '--expect-lights', '0', '--expect-cameras', '0',
    ];
    if (NO_RENDER) verifyArgs.push('--no-render');
    else verifyArgs.push('--render', previewAbs);
    runBlender(blender, verifyArgs, `验证 ${plan.blendFile}`, plan.verifyLog);
    const ver = JSON.parse(readFileSync(plan.verifyReport, 'utf8'));
    verifyReports[plan.key] = ver;
    if (!ver.ok) throw new Error(`验证报告 ${plan.key} 不是 ok：${(ver.errors || []).join(' | ')}`);
    console.log(`  重新打开并校验通过: 对象 ${ver.objects}（网格 ${ver.meshes}），三角形 ${ver.triangles.toLocaleString()}，材质 ${ver.materialsUsed}，贴图 ${ver.images}（全部打包）`);
    console.log(`  视口: ${JSON.stringify(ver.viewport)}`);
    if (ver.render) console.log(`  EEVEE 预览: ${(ver.render.bytes / 1024).toFixed(0)} KB，${ver.render.seconds} 秒 → ${plan.preview}`);
  }

  // 3) 更新 manifest.json
  for (const plan of plans) {
    const imp = importReports[plan.key];
    const ver = verifyReports[plan.key];
    const blendAbs = path.join(BLENDER_DIR, plan.blendFile);
    const previewAbs = path.join(BLENDER_DIR, plan.preview);
    const blendBuf = readFileSync(blendAbs);
    const previewBuf = readFileSync(previewAbs);
    plan.v.blend = {
      file: plan.blendFile,
      bytes: blendBuf.length,
      mb: +(blendBuf.length / 1024 / 1024).toFixed(2),
      sha256: sha256(blendBuf),
      sha256Short: sha256(blendBuf).slice(0, 16).toUpperCase(),
      preview: plan.preview.replace(/\\/g, '/'),
      previewBytes: previewBuf.length,
      previewSha256Short: sha256(previewBuf).slice(0, 16).toUpperCase(),
      importReport: imp,
      verifyReport: ver,
    };
  }
  manifest.blendConversion = {
    generatedAt: new Date().toISOString(),
    blenderVersion,
    blenderExecutable: blender,
    script: 'blender/tools/import_glb_to_blend.py',
    verifier: 'blender/tools/verify_blend.py',
    driver: 'blender/tools/build-blends.mjs',
    note: 'Two GLBs imported with Blender built-in glTF 2.0 importer into clean scenes, saved as compressed .blend, then reopened in a fresh Blender process for inspection and EEVEE preview rendering. Preview camera/lights were temporary in-memory objects and are not saved in the .blend files.',
    result: allOk ? 'PASS' : 'FAIL',
  };
  manifest.result = allOk ? 'PASS' : 'FAIL';
  writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + '\n', 'utf8');

  // 清理可能出现的 .blend1 备份与临时目录
  for (const plan of plans) {
    const bak = path.join(BLENDER_DIR, plan.blendFile + '1');
    if (existsSync(bak)) {
      try {
        unlinkSync(bak);
      } catch {}
    }
  }
  try {
    await rm(tmp, { recursive: true, force: true });
  } catch {}

  console.log('\n=== .blend 转换汇总 ===');
  for (const plan of plans) {
    const b = plan.v.blend;
    console.log(`  ${b.file}  ${b.mb} MB  sha256:${b.sha256Short}  校验:${b.verifyReport.ok ? 'PASS' : 'FAIL'}  预览:${b.preview}`);
  }
  console.log(`结果: ${manifest.result}；manifest.json 已更新`);
  if (!allOk) process.exit(1);
}

main().catch((err) => {
  console.error('build-blends 失败：', err && err.message ? err.message : err);
  process.exit(1);
});
