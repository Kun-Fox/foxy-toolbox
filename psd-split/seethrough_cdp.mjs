// 用无头 Edge 驱动 See-through 的 ModelScope 演示页：上传 → 跑 → 下载 PSD
// 之所以走浏览器：ModelScope 的 WAF(Aliyun acw_tc) 直接拦掉脚本 POST，只有真实浏览器能过。
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';

const PAGE = 'https://ljsabc-see-through.ms.show/';
const SRC = process.argv[2];
const OUTDIR = process.argv[3] || path.join(path.dirname(new URL(import.meta.url).pathname.slice(1)), 'out');
const GIVEN_PROFILE = process.argv[4] || '';
const PORT = 9333;
const EDGE = [
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
].find((p) => fs.existsSync(p));

const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  if (!EDGE) throw new Error('找不到 msedge.exe');
  if (!fs.existsSync(SRC)) throw new Error('输入图不存在: ' + SRC);
  const profile = GIVEN_PROFILE || fs.mkdtempSync(path.join(os.tmpdir(), 'edge-st-'));
  log('使用 profile =', profile);
  const dl = path.join(OUTDIR, 'download');
  fs.mkdirSync(dl, { recursive: true });

  log('启动 Edge，profile =', profile);
  const child = spawn(EDGE, [
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${profile}`,
    '--headless=new',
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-gpu',
    '--window-size=1400,1200',
    'about:blank',
  ], { stdio: 'ignore' });

  let ver = null;
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/version`);
      ver = await r.json();
      break;
    } catch { await sleep(500); }
  }
  if (!ver) throw new Error('Edge 调试端口没起来');
  log('浏览器:', ver['Browser']);

  const t = await (await fetch(`http://127.0.0.1:${PORT}/json/new?${encodeURIComponent(PAGE)}`, { method: 'PUT' })).json();
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });

  let id = 0;
  const pending = new Map();
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) {
      const { res, rej } = pending.get(m.id);
      pending.delete(m.id);
      m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
    }
  };
  const send = (method, params = {}) => new Promise((res, rej) => {
    const mid = ++id;
    pending.set(mid, { res, rej });
    ws.send(JSON.stringify({ id: mid, method, params }));
  });

  await send('Page.enable');
  await send('Runtime.enable');
  await send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: dl });

  const evalJs = async (expr, awaitPromise = false) => {
    const r = await send('Runtime.evaluate', { expression: expr, awaitPromise, returnByValue: true });
    if (r.exceptionDetails) throw new Error('页面脚本报错: ' + JSON.stringify(r.exceptionDetails).slice(0, 300));
    return r.result.value;
  };

  log('打开页面…');
  await send('Page.navigate', { url: PAGE });
  await sleep(6000);

  // 等 gradio-app 里的文件输入框出现（可能需要穿透 shadowRoot）
  const finder = `
    (() => {
      const roots = [document];
      const ga = document.querySelector('gradio-app');
      if (ga && ga.shadowRoot) roots.push(ga.shadowRoot);
      for (const r of roots) {
        const f = r.querySelector('input[type=file]');
        if (f) return 'found';
      }
      return 'wait';
    })()`;
  let ok = false;
  for (let i = 0; i < 60; i++) {
    try { if (await evalJs(finder) === 'found') { ok = true; break; } } catch {}
    await sleep(2000);
  }
  if (!ok) { log('没找到文件输入框，页面标题:', await evalJs('document.title')); throw new Error('not ready'); }
  log('页面就绪');

  // 取文件输入框的 backendNodeId，用 DOM.setFileInputFiles 注入
  const { root } = await send('DOM.getDocument', { depth: -1, pierce: true });
  async function findNodeId(nodeId) {
    const { nodeIds } = await send('DOM.querySelectorAll', { nodeId, selector: 'input[type=file]' });
    if (nodeIds && nodeIds.length) return nodeIds[0];
    const { nodeIds: kids } = await send('DOM.querySelectorAll', { nodeId, selector: '*' });
    return 0;
  }
  let inputNode = await findNodeId(root.nodeId);
  if (!inputNode) {
    // 穿透 shadow：直接对每个 shadow root 求
    const { nodeIds } = await send('DOM.querySelectorAll', { nodeId: root.nodeId, selector: 'gradio-app' });
    if (nodeIds.length) inputNode = await findNodeId(nodeIds[0]);
  }
  if (!inputNode) throw new Error('拿不到 input 节点');
  await send('DOM.setFileInputFiles', { nodeId: inputNode, files: [path.resolve(SRC)] });
  log('已注入文件:', path.basename(SRC));
  await sleep(3000);

  // 点运行按钮
  const clickRun = `
    (() => {
      const roots = [document];
      const ga = document.querySelector('gradio-app');
      if (ga && ga.shadowRoot) roots.push(ga.shadowRoot);
      const words = ['提交','运行','生成','Run','Submit','Start','开始'];
      for (const r of roots) {
        for (const b of r.querySelectorAll('button')) {
          const txt = (b.textContent || '').trim();
          if (words.some(w => txt.includes(w)) && !b.disabled) { b.click(); return 'clicked:' + txt; }
        }
      }
      const all = roots.flatMap(r => Array.from(r.querySelectorAll('button'))).map(b => (b.textContent||'').trim()).filter(Boolean);
      return 'none:' + JSON.stringify(all.slice(0, 12));
    })()`;
  log('点按钮:', await evalJs(clickRun));

  // 等下载目录里出现 psd
  log('等待推理与下载（最长 40 分钟）…');
  const deadline = Date.now() + 40 * 60 * 1000;
  let psd = null;
  while (Date.now() < deadline) {
    await sleep(10000);
    const files = fs.readdirSync(dl).filter((f) => f.toLowerCase().endsWith('.psd'));
    if (files.length) {
      const full = path.join(dl, files[0]);
      const sz = fs.statSync(full).size;
      if (sz > 100 * 1024) { psd = full; break; }
    }
    // 顺便报一下页面状态
    try {
      const s = await evalJs(`(() => { const e = document.querySelector('.progress-text, [class*=progress]'); return e ? e.textContent.trim().slice(0,80) : ''; })()`);
      if (s) log('进度:', s);
    } catch {}
  }

  if (!psd) {
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(OUTDIR, 'page-timeout.png'), Buffer.from(shot.data, 'base64'));
    log('超时，已截图');
  } else {
    const target = path.join(OUTDIR, 'seethrough.psd');
    fs.copyFileSync(psd, target);
    log('PSD 到手:', target, (fs.statSync(target).size / 1024 / 1024).toFixed(1), 'MB');
  }

  try { ws.close(); } catch {}
  try { child.kill(); } catch {}
  return psd ? 0 : 1;
}

main().then((c) => process.exit(c)).catch((e) => { console.error('失败:', e.message); process.exit(1); });
