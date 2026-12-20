#!/usr/bin/env node
/**
 * Foxy 图像编辑台 —— 本地 Web 服务
 *
 * 只做三件事：
 *   1. 提供 public/ 下的静态页面
 *   2. 代理 POST /api/edit 到 OpenAI /v1/images/edits（浏览器不方便直接跨域上传）
 *   3. 把生成结果落盘到 out/，并记录历史
 *
 * 零依赖：只用 Node 内置模块 + 全局 fetch（Node 18+）。
 * 监听 127.0.0.1，不对局域网开放。
 */

import http from 'node:http';
import { readFile, writeFile, mkdir, appendFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const PUBLIC_DIR = path.join(ROOT, 'public');
const OUT_DIR = path.join(ROOT, 'out');
const HISTORY_FILE = path.join(OUT_DIR, 'history.jsonl');
const CONFIG_FILE = path.join(ROOT, 'config.json');

const PORT = Number(process.env.PORT || 7788);
const HOST = '127.0.0.1';
const DEFAULT_BASE = (process.env.OPENAI_BASE_URL || 'https://api.openai.com/v1').replace(/\/+$/, '');
const MAX_BODY = 80 * 1024 * 1024; // 80MB，够放几张 1024x1536 的 PNG
const PROXY = process.env.HTTPS_PROXY || process.env.HTTP_PROXY || '';

/** 请求体里的 baseUrl 覆盖环境变量，方便临时切中转地址 */
function baseOf(payload) {
  const raw = (payload && payload.baseUrl) || DEFAULT_BASE;
  return String(raw).trim().replace(/\/+$/, '');
}

/** 把 fetch 的底层错误翻译成人话，带上代理相关的排查方向 */
function netError(e) {
  const msg = String((e && e.message) || e);
  if (!/fetch failed|timeout|ENOTFOUND|ECONNREFUSED|ECONNRESET/i.test(msg)) {
    return '请求失败：' + msg;
  }
  const cause = e && e.cause && e.cause.message ? `（${e.cause.message}）` : '';
  return [
    '连不上接口地址' + cause + '。',
    PROXY
      ? `当前走的代理是 ${PROXY}，检查代理是否在运行、端口对不对。`
      : '当前没有配代理。Node 不会自动用 Windows 系统代理，用 start.cmd 启动会自动读系统代理。',
    '如果在国内直连 api.openai.com，要么挂代理，要么把 Base URL 换成可用的中转地址。',
  ].join(' ');
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.json': 'application/json; charset=utf-8',
};

// ---------- 小工具 ----------

function json(res, code, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(code, {
    'content-type': 'application/json; charset=utf-8',
    'cache-control': 'no-store',
  });
  res.end(body);
}

function readBody(req, limit = MAX_BODY) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', (c) => {
      size += c.length;
      if (size > limit) {
        reject(new Error(`请求体超过 ${Math.round(limit / 1024 / 1024)}MB 上限`));
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

/** data:image/png;base64,xxxx -> { blob, ext } */
function dataUrlToBlob(dataUrl) {
  const m = /^data:([^;,]+);base64,(.*)$/s.exec(dataUrl || '');
  if (!m) throw new Error('图片数据格式不对，需要 data:image/...;base64, 形式');
  const mime = m[1];
  const buf = Buffer.from(m[2], 'base64');
  const ext = mime.includes('jpeg') ? 'jpg' : mime.includes('webp') ? 'webp' : 'png';
  return { blob: new Blob([buf], { type: mime }), ext, bytes: buf.length };
}

function stamp() {
  const d = new Date();
  const p = (n, w = 2) => String(n).padStart(w, '0');
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}${p(d.getMilliseconds(), 3)}`;
}

function safeName(s) {
  return String(s || '').replace(/[^\w.-]+/g, '_').slice(0, 40);
}

// ---------- 配置：输出目录 ----------

async function loadConfig() {
  try {
    return JSON.parse(await readFile(CONFIG_FILE, 'utf8'));
  } catch {
    return {};
  }
}

async function saveConfig(cfg) {
  await writeFile(CONFIG_FILE, JSON.stringify(cfg, null, 2), 'utf8');
}

/** 当前落盘目录：配置里指定的优先，否则用 out/ */
async function getSaveDir() {
  const cfg = await loadConfig();
  const raw = cfg.saveDir && String(cfg.saveDir).trim();
  const dir = raw ? path.resolve(raw) : OUT_DIR;
  try {
    await mkdir(dir, { recursive: true });
    return dir;
  } catch (e) {
    console.warn(`[warn] 输出目录不可用（${dir}）：${e.message}，回退到 out/`);
    await mkdir(OUT_DIR, { recursive: true });
    return OUT_DIR;
  }
}

// ---------- 静态文件 ----------

async function serveStatic(req, res, urlPath) {
  const rel = urlPath === '/' ? 'index.html' : decodeURIComponent(urlPath.replace(/^\/+/, ''));
  const file = path.join(PUBLIC_DIR, rel);
  if (!file.startsWith(PUBLIC_DIR + path.sep) && file !== path.join(PUBLIC_DIR, 'index.html')) {
    json(res, 403, { error: '路径越界' });
    return;
  }
  try {
    const data = await readFile(file);
    res.writeHead(200, {
      'content-type': MIME[path.extname(file).toLowerCase()] || 'application/octet-stream',
      'cache-control': 'no-store',
    });
    res.end(data);
  } catch {
    json(res, 404, { error: '找不到文件：' + rel });
  }
}

// ---------- API ----------

async function handleEdit(req, res) {
  let payload;
  try {
    payload = JSON.parse((await readBody(req)).toString('utf8'));
  } catch (e) {
    json(res, 400, { error: '请求解析失败：' + e.message });
    return;
  }

  const key = String(payload.key || process.env.OPENAI_API_KEY || '').trim();
  if (!key) {
    json(res, 400, { error: '没有 API Key。请在页面右上角填入，或设置环境变量 OPENAI_API_KEY。' });
    return;
  }
  if (!payload.prompt || !String(payload.prompt).trim()) {
    json(res, 400, { error: '提示词不能为空。' });
    return;
  }
  const images = Array.isArray(payload.images) ? payload.images : [];
  if (images.length === 0) {
    json(res, 400, { error: '至少需要一张参考图。' });
    return;
  }
  if (images.length > 16) {
    json(res, 400, { error: '参考图最多 16 张。' });
    return;
  }

  const fd = new FormData();
  try {
    for (const img of images) {
      const { blob, ext } = dataUrlToBlob(img.dataUrl);
      fd.append('image', blob, safeName(img.name || 'ref') + '.' + ext);
    }
    if (payload.mask && payload.mask.dataUrl) {
      const { blob, bytes } = dataUrlToBlob(payload.mask.dataUrl);
      if (bytes > 4 * 1024 * 1024) {
        json(res, 400, { error: `蒙版 ${(bytes / 1024 / 1024).toFixed(1)}MB，超过接口 4MB 上限，请减少涂抹面积或换更小的底图。` });
        return;
      }
      fd.append('mask', blob, 'mask.png');
    }
  } catch (e) {
    json(res, 400, { error: e.message });
    return;
  }

  fd.append('model', payload.model || 'gpt-image-2.6-sunburst');
  fd.append('prompt', String(payload.prompt));
  if (payload.compat) {
    // 兼容模式：只发最基础的字段，避免第三方中转不认新参数
    if (!payload.mode25 && payload.size && payload.size !== 'auto') fd.append('size', payload.size);
  } else {
    if (payload.n) fd.append('n', String(payload.n));
    if (payload.quality) fd.append('quality', payload.quality);
    if (payload.background) fd.append('background', payload.background);
    if (payload.output_format) fd.append('output_format', payload.output_format);
    if (payload.input_fidelity) fd.append('input_fidelity', payload.input_fidelity);
    if (payload.mode25) {
      if (payload.aspect_ratio) fd.append('aspect_ratio', payload.aspect_ratio);
      if (payload.resolution) fd.append('resolution', payload.resolution);
    } else if (payload.size) {
      fd.append('size', payload.size);
    }
  }

  const started = Date.now();
  const base = baseOf(payload);
  let upstream;
  try {
    upstream = await fetch(`${base}/images/edits`, {
      method: 'POST',
      headers: { authorization: `Bearer ${key}` },
      body: fd,
    });
  } catch (e) {
    json(res, 502, { error: netError(e), base_url: base });
    return;
  }

  const text = await upstream.text();
  let data = null;
  try {
    data = JSON.parse(text);
  } catch {
    /* 非 JSON 响应，下面统一处理 */
  }

  if (!upstream.ok) {
    const msg =
      (data && data.error && (data.error.message || data.error.type)) ||
      text.slice(0, 800) ||
      `HTTP ${upstream.status}`;
    json(res, upstream.status, {
      error: msg,
      status: upstream.status,
      model: payload.model,
      elapsed_ms: Date.now() - started,
    });
    return;
  }

  const items = Array.isArray(data && data.data) ? data.data : [];
  if (items.length === 0) {
    json(res, 502, { error: '接口返回了空结果：' + text.slice(0, 400) });
    return;
  }

  await mkdir(OUT_DIR, { recursive: true });
  const SAVE_DIR = await getSaveDir();
  const ext = payload.output_format === 'jpeg' ? 'jpg' : payload.output_format === 'webp' ? 'webp' : 'png';
  const ts = stamp();
  const modelTag = safeName(String(payload.model).replace(/^gpt-image-/, ''));
  const saved = [];

  for (let i = 0; i < items.length; i++) {
    let b64 = items[i].b64_json || items[i].b64 || null;
    // 有些中转只回 url，不回 b64；服务端补下载一次，前端就不用区分两种格式
    if (!b64 && items[i].url) {
      try {
        const r = await fetch(items[i].url);
        if (r.ok) b64 = Buffer.from(await r.arrayBuffer()).toString('base64');
      } catch (e) {
        console.warn('[warn] 结果 URL 下载失败：' + e.message);
      }
    }
    if (!b64) continue;
    const name = `${ts}_${modelTag}${items.length > 1 ? '_' + (i + 1) : ''}.${ext}`;
    const file = path.join(SAVE_DIR, name);
    await writeFile(file, Buffer.from(b64, 'base64'));
    saved.push({ name, path: file, dataUrl: `data:image/${ext === 'jpg' ? 'jpeg' : ext};base64,${b64}` });
  }

  const record = {
    time: new Date().toISOString(),
    model: payload.model,
    prompt: String(payload.prompt).slice(0, 2000),
    size: payload.mode25 ? `${payload.aspect_ratio || 'auto'} @ ${payload.resolution || 'auto'}` : payload.size || 'auto',
    quality: payload.quality || 'auto',
    input_fidelity: payload.input_fidelity || 'default',
    background: payload.background || 'auto',
    had_mask: Boolean(payload.mask && payload.mask.dataUrl),
    dir: SAVE_DIR,
    files: saved.map((s) => s.name),
    usage: data.usage || null,
    elapsed_ms: Date.now() - started,
  };
  await appendFile(HISTORY_FILE, JSON.stringify(record) + '\n', 'utf8');

  json(res, 200, {
    ok: true,
    files: saved.map((s) => ({ name: s.name, path: s.path })),
    images: saved.map((s) => s.dataUrl),
    dir: SAVE_DIR,
    usage: data.usage || null,
    elapsed_ms: record.elapsed_ms,
    revised_prompt: items[0] && items[0].revised_prompt ? items[0].revised_prompt : null,
  });
}

async function handleHistory(req, res) {
  let raw = '';
  try {
    raw = (await readFile(HISTORY_FILE, 'utf8')).trim();
  } catch {
    json(res, 200, { items: [] });
    return;
  }
  const items = raw
    .split(/\r?\n/)
    .filter((line) => line.trim())
    .map((line) => {
      try {
        return JSON.parse(line);
      } catch {
        return null;
      }
    })
    .filter(Boolean)
    .reverse()
    .slice(0, 60);
  json(res, 200, { items, dir: await getSaveDir(), outDir: OUT_DIR });
}

async function handleFile(req, res, urlPath) {
  const name = path.basename(decodeURIComponent(urlPath.split('/').pop() || ''));
  // 文件可能在 out/，也可能在用户自定义的输出目录里
  const candidates = [path.join(OUT_DIR, name), path.join(await getSaveDir(), name)];
  for (const file of candidates) {
    if (!existsSync(file)) continue;
    try {
      const data = await readFile(file);
      res.writeHead(200, {
        'content-type': MIME[path.extname(file).toLowerCase()] || 'application/octet-stream',
        'cache-control': 'no-store',
      });
      res.end(data);
      return;
    } catch {
      /* 换下一个候选 */
    }
  }
  json(res, 404, { error: '文件不存在：' + name });
}

/** 前端放大/另存后的图，回传落盘（避免用户再手点下载） */
async function handleSave(req, res) {
  let payload;
  try {
    payload = JSON.parse((await readBody(req)).toString('utf8'));
  } catch (e) {
    json(res, 400, { error: '请求解析失败：' + e.message });
    return;
  }
  if (!payload.dataUrl) {
    json(res, 400, { error: '缺少图片数据' });
    return;
  }
  let decoded;
  try {
    decoded = dataUrlToBlob(payload.dataUrl);
  } catch (e) {
    json(res, 400, { error: e.message });
    return;
  }
  const SAVE_DIR = await getSaveDir();
  const base = safeName(payload.name || 'image').replace(/\.(png|jpe?g|webp)$/i, '') || 'image';
  const ext = safeName(payload.ext || decoded.ext) || 'png';
  const name = `${stamp()}_${base}.${ext}`;
  const file = path.join(SAVE_DIR, name);
  await writeFile(file, Buffer.from(await decoded.blob.arrayBuffer()));
  await appendFile(
    HISTORY_FILE,
    JSON.stringify({
      time: new Date().toISOString(),
      model: payload.model || 'upscale',
      prompt: payload.note || '放大 / 另存',
      size: payload.size || '',
      kind: payload.kind || 'save',
      dir: SAVE_DIR,
      files: [name],
      usage: null,
      elapsed_ms: 0,
    }) + '\n',
    'utf8'
  );
  json(res, 200, { ok: true, name, path: file, dir: SAVE_DIR });
}

async function handleConfig(req, res, method) {
  if (method === 'GET') {
    json(res, 200, {
      ok: true,
      saveDir: (await loadConfig()).saveDir || '',
      outDir: OUT_DIR,
      effectiveDir: await getSaveDir(),
    });
    return;
  }
  let payload;
  try {
    payload = JSON.parse((await readBody(req, 1 << 20)).toString('utf8'));
  } catch {
    json(res, 400, { error: '请求解析失败' });
    return;
  }
  const cfg = await loadConfig();
  const raw = String(payload.saveDir || '').trim();
  // 目录必须能建出来，否则不保存（免得之后每次生成都回退）
  try {
    const dir = raw ? path.resolve(raw) : OUT_DIR;
    await mkdir(dir, { recursive: true });
    if (raw) cfg.saveDir = dir;
    else delete cfg.saveDir;
    await saveConfig(cfg);
    json(res, 200, { ok: true, saveDir: raw ? dir : '', effectiveDir: dir });
  } catch (e) {
    json(res, 400, { error: '这个目录不可用：' + e.message });
  }
}

async function handleOpenFolder(req, res) {
  let payload = {};
  try {
    payload = JSON.parse((await readBody(req, 1 << 20)).toString('utf8'));
  } catch {
    /* 允许空 body */
  }
  const dir = payload.dir ? path.resolve(String(payload.dir)) : await getSaveDir();
  try {
    await mkdir(dir, { recursive: true });
    if (process.platform === 'win32') {
      execFile('explorer.exe', [dir], () => {});
    } else if (process.platform === 'darwin') {
      execFile('open', [dir], () => {});
    } else {
      execFile('xdg-open', [dir], () => {});
    }
    json(res, 200, { ok: true, dir });
  } catch (e) {
    json(res, 500, { error: '打不开文件夹：' + e.message });
  }
}

async function handlePing(req, res) {
  let payload;
  try {
    payload = JSON.parse((await readBody(req, 1024 * 1024)).toString('utf8'));
  } catch {
    json(res, 400, { error: '请求解析失败' });
    return;
  }
  const key = String(payload.key || process.env.OPENAI_API_KEY || '').trim();
  if (!key) {
    json(res, 400, { error: '没有 Key' });
    return;
  }
  try {
    const base = baseOf(payload);
    const r = await fetch(`${base}/models?limit=200`, {
      headers: { authorization: `Bearer ${key}` },
    });
    const text = await r.text();
    let data = null;
    try {
      data = JSON.parse(text);
    } catch {
      /* ignore */
    }
    if (!r.ok) {
      json(res, r.status, { error: (data && data.error && data.error.message) || text.slice(0, 400) });
      return;
    }
    const allIds = (data && Array.isArray(data.data) ? data.data : [])
      .map((m) => (typeof m === 'string' ? m : m && m.id))
      .filter((id) => typeof id === 'string' && id);
    const IMAGE_RE = /image|dall|flux|sdxl|stable-?diffusion|imagen|midjourney|seedream|seededit|seedance|qwen-?image|kolors|grok.*image|wanx|jimeng|doubao|playground-v|ideogram|recraft/i;
    const uniq = (arr) => [...new Set(arr)];
    const imageIds = uniq(allIds.filter((id) => IMAGE_RE.test(id))).sort();
    json(res, 200, {
      ok: true,
      base_url: base,
      image_models: imageIds,
      all_models: uniq(allIds).slice(0, 800),
      total: allIds.length,
    });
  } catch (e) {
    json(res, 502, { error: netError(e) });
  }
}

// ---------- 启动 ----------

const server = http.createServer(async (req, res) => {
  const urlPath = (req.url || '/').split('?')[0];
  try {
    if (req.method === 'POST' && urlPath === '/api/edit') return await handleEdit(req, res);
    if (req.method === 'POST' && urlPath === '/api/ping') return await handlePing(req, res);
    if (req.method === 'POST' && urlPath === '/api/save') return await handleSave(req, res);
    if (req.method === 'POST' && urlPath === '/api/open-folder') return await handleOpenFolder(req, res);
    if (urlPath === '/api/config' && (req.method === 'GET' || req.method === 'POST'))
      return await handleConfig(req, res, req.method);
    if (req.method === 'GET' && urlPath === '/api/history') return await handleHistory(req, res);
    if (req.method === 'GET' && urlPath.startsWith('/api/file/')) return await handleFile(req, res, urlPath);
    if (req.method === 'GET') return await serveStatic(req, res, urlPath);
    json(res, 405, { error: '不支持的请求方法' });
  } catch (e) {
    json(res, 500, { error: e && e.message ? e.message : String(e) });
  }
});

await mkdir(OUT_DIR, { recursive: true });

server.on('error', (e) => {
  if (e.code === 'EADDRINUSE') {
    console.error(`\n  端口 ${PORT} 被占用了。可能已经开着一个，或者在 start.cmd 里换端口：set PORT=7799\n`);
    process.exit(1);
  }
  console.error(e);
  process.exit(1);
});

server.listen(PORT, HOST, async () => {
  console.log('');
  console.log('  Foxy 图像编辑台已启动');
  console.log(`  打开：http://${HOST}:${PORT}`);
  console.log(`  输出目录：${OUT_DIR}`);
  console.log(`  接口地址：${DEFAULT_BASE}`);
  if (PROXY) {
    console.log(`  代理：${PROXY}${process.env.NODE_USE_ENV_PROXY ? '' : '（注意：环境变量 NODE_USE_ENV_PROXY 未设置，Node 可能不会走代理）'}`);
  } else {
    console.log('  代理：未设置（Node 不自动使用 Windows 系统代理）');
  }

  // 起服务后顺手探一下能不能连上，省得用户第一次点生成才知道
  try {
    const ac = new AbortController();
    const timer = setTimeout(() => ac.abort(), 6000);
    const r = await fetch(`${DEFAULT_BASE}/models`, { signal: ac.signal }).catch((e) => ({ status: 0, err: e }));
    clearTimeout(timer);
    if (r && r.status) {
      console.log(`  连通性：可访问（${DEFAULT_BASE} 返回 ${r.status}）`);
    } else {
      console.log(`  连通性：默认地址连不上（${DEFAULT_BASE}）`);
      console.log('  如果你用的是第三方中转，直接在页面里填「接口地址 Base URL」即可，不影响使用。');
    }
  } catch (e) {
    console.log(`  连通性：检测失败 ${e.message}`);
  }

  console.log('');
  console.log('  按 Ctrl+C 停止');
  console.log('');
});

process.on('SIGINT', () => {
  console.log('\n  已停止');
  server.close(() => process.exit(0));
});
