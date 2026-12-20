// 极简 MCP 客户端：PSD2Live 的 Streamable HTTP 端点
const ENDPOINT = 'http://127.0.0.1:23871/mcp';
const TOKEN = process.env.PSD2LIVE_TOKEN;

let sessionId = null;
let nextId = 1;

async function rpc(method, params, notification = false) {
  const body = { jsonrpc: '2.0', method, params };
  if (!notification) body.id = nextId++;
  const headers = {
    'Content-Type': 'application/json',
    Accept: 'application/json, text/event-stream',
    Authorization: `Bearer ${TOKEN}`,
  };
  if (sessionId) headers['Mcp-Session-Id'] = sessionId;
  const res = await fetch(ENDPOINT, { method: 'POST', headers, body: JSON.stringify(body) });
  const sid = res.headers.get('mcp-session-id');
  if (sid) sessionId = sid;
  const text = await res.text();
  if (notification) return null;
  // 可能是 SSE 或纯 JSON
  if (text.startsWith('event:') || text.startsWith('data:')) {
    const lines = text.split('\n').filter(l => l.startsWith('data:'));
    for (const l of lines) {
      try {
        const j = JSON.parse(l.slice(5).trim());
        if (j.id === body.id) return j;
      } catch { }
    }
    return { raw: text.slice(0, 500) };
  }
  try { return JSON.parse(text); } catch { return { raw: text.slice(0, 500) }; }
}

async function init() {
  const r = await rpc('initialize', {
    protocolVersion: '2025-06-18',
    capabilities: {},
    clientInfo: { name: 'dsh', version: '1' },
  });
  await rpc('notifications/initialized', {}, true);
  return r;
}

const mode = process.argv[2] || 'tools';
await init();

if (mode === 'tools') {
  const r = await rpc('tools/list', {});
  const tools = r.result?.tools || [];
  console.log('工具数:', tools.length);
  for (const t of tools) console.log(' -', t.name, '|', (t.description || '').slice(0, 70));
} else if (mode === 'schema') {
  const r = await rpc('tools/list', {});
  const tools = r.result?.tools || [];
  const t = tools.find(x => x.name === process.argv[3]);
  console.log(JSON.stringify(t?.inputSchema || null, null, 1).slice(0, 4000));
} else if (mode === 'call') {
  const name = process.argv[3];
  const args = process.argv[4] ? JSON.parse(process.argv[4]) : {};
  const outImg = process.argv[5] || null;
  const r = await rpc('tools/call', { name, arguments: args });
  const items = r.result?.content || [];
  for (const c of items) {
    if (c.type === 'image' && c.data && outImg) {
      const fs = await import('node:fs');
      fs.writeFileSync(outImg, Buffer.from(c.data, 'base64'));
      console.log('[image saved]', outImg, c.mimeType || '');
    }
  }
  const txt = items.filter(c => c.type === 'text').map(c => c.text).join('\n');
  const LIMIT = Number(process.env.MCP_MAX || 20000);
  console.log(txt ? txt.slice(0, LIMIT) : JSON.stringify(r).slice(0, LIMIT));
}
