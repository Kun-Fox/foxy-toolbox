'use strict'

const http = require('node:http')
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const { createHostContext } = require('./context')
const { createChatService } = require('./chat')

const PLUGIN_DIRS = ['dsh-foxy', 'dsh-foxy-memory', 'dsh-foxy-bili', 'dsh-foxy-weibo', 'dsh-foxy-game', 'dsh-foxy-oopz']

const CONTENT_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.txt': 'text/plain; charset=utf-8',
}

async function readBody(req) {
  const chunks = []
  let size = 0
  for await (const chunk of req) {
    size += chunk.length
    if (size > 8 * 1024 * 1024) throw new Error('请求体过大')
    chunks.push(chunk)
  }
  const text = Buffer.concat(chunks).toString('utf8')
  if (!text) return null
  try { return JSON.parse(text) } catch { return text }
}

function sendJson(res, status, payload) {
  const body = JSON.stringify(payload)
  res.writeHead(status, {
    'content-type': 'application/json; charset=utf-8',
    'cache-control': 'no-store',
  })
  res.end(body)
}

function createRequest(req, body, port) {
  const bodyText = body == null ? '' : (typeof body === 'string' ? body : JSON.stringify(body))
  return {
    method: req.method,
    url: 'http://127.0.0.1:' + port + req.url,
    headers: req.headers,
    async json() { return JSON.parse(bodyText || '{}') },
    async text() { return bodyText },
  }
}

async function startHost({ appDir, dataDir, log }) {
  process.env.DSH_HOME = dataDir
  process.env.FOXY_DESKTOP_APP_DIR = appDir

  const host = {
    version: '1.0.0',
    dataDir,
    appDir,
    name: 'foxy',
    async start() {},
    async stop() {},
    async loadPlugin(plugin, config) {
      const module = typeof plugin === 'string'
        ? await import(pathToFileURL(path.join(appDir, 'plugins', plugin, 'lib', 'index.js')).href)
        : plugin
      if (!module || typeof module.apply !== 'function') throw new Error('plugin has no apply: ' + String(plugin))
      return module.apply(ctx, config || {})
    },
  }

  const ctx = createHostContext(host, log)
  const routeTable = new Map()
  const connectionService = {
    fetch: {
      register(entry) {
        if (!entry || typeof entry.path !== 'string') return () => {}
        const methods = Array.isArray(entry.methods) ? entry.methods : entry.methods ? [entry.methods] : ['GET']
        for (const method of methods) {
          routeTable.set(String(method).toUpperCase() + ' ' + entry.path, entry)
        }
        log('[host] route registered: ' + methods.join(',') + ' ' + entry.path)
        return () => {
          for (const method of methods) {
            const key = String(method).toUpperCase() + ' ' + entry.path
            if (routeTable.get(key) === entry) routeTable.delete(key)
          }
        }
      },
    },
  }
  ctx.provide('connection', connectionService)
  ctx.connection = connectionService
  host.context = ctx
  ctx.provide('host', host)

  for (const id of PLUGIN_DIRS) {
    try {
      const module = await import(pathToFileURL(path.join(appDir, 'plugins', id, 'lib', 'index.js')).href)
      log('[host] loaded module ' + id + ' exports=' + Object.keys(module).join(','))
      if (typeof module.apply === 'function') {
        await module.apply(ctx, {})
        log('[host] applied ' + id)
      }
    } catch (error) {
      log('[host] plugin ' + id + ' failed: ' + (error && error.stack || error))
    }
  }

  const chat = createChatService({ ctx, dataDir, appDir, log })
  const webDir = path.join(appDir, 'web')
  const pluginsDir = path.join(appDir, 'plugins')

  const server = http.createServer(async (req, res) => {
    try {
      const url = new URL(req.url, 'http://127.0.0.1')
      const pathname = decodeURIComponent(url.pathname)
      const method = String(req.method || 'GET').toUpperCase()

      if (pathname.startsWith('/api/foxy-desktop/')) {
        const body = method === 'GET' || method === 'HEAD' ? null : await readBody(req)
        const result = await chat.handle(method, pathname, body)
        if (result) { sendJson(res, result.status, result.payload); return }
        sendJson(res, 404, { ok: false, error: '未知接口 ' + pathname })
        return
      }

      if (pathname.startsWith('/api/')) {
        const entry = routeTable.get(method + ' ' + pathname)
        if (!entry) { sendJson(res, 404, { ok: false, error: '未知接口 ' + pathname }); return }
        const body = method === 'GET' || method === 'HEAD' ? null : await readBody(req)
        const request = createRequest(req, body, server.address().port)
        const response = await entry.fetch(request)
        if (response && typeof response.arrayBuffer === 'function' && typeof response.status === 'number') {
          const headers = {}
          if (response.headers && typeof response.headers.forEach === 'function') {
            response.headers.forEach((value, key) => { headers[key] = value })
          }
          const buffer = Buffer.from(await response.arrayBuffer())
          res.writeHead(response.status, headers)
          res.end(buffer)
          return
        }
        if (response === undefined || response === null) { res.writeHead(204); res.end(); return }
        sendJson(res, 200, response)
        return
      }

      let targetRoot = webDir
      let relative = pathname === '/' ? '/index.html' : pathname
      if (relative.startsWith('/plugins/')) {
        targetRoot = pluginsDir
        relative = relative.slice('/plugins'.length)
      }
      const filePath = path.normalize(path.join(targetRoot, relative))
      if (!filePath.startsWith(path.normalize(targetRoot + path.sep)) && filePath !== path.normalize(targetRoot)) {
        res.writeHead(403); res.end('forbidden'); return
      }
      if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
        res.writeHead(404, { 'content-type': 'text/plain; charset=utf-8' })
        res.end('not found')
        return
      }
      const ext = path.extname(filePath).toLowerCase()
      res.writeHead(200, { 'content-type': CONTENT_TYPES[ext] || 'application/octet-stream', 'cache-control': 'no-store' })
      fs.createReadStream(filePath).pipe(res)
    } catch (error) {
      log('[host] request failed: ' + (error && error.stack || error))
      if (!res.headersSent) sendJson(res, 500, { ok: false, error: String(error && error.message || error) })
      else res.end()
    }
  })

  await new Promise((resolve, reject) => {
    server.once('error', reject)
    server.listen(0, '127.0.0.1', resolve)
  })
  const port = server.address().port
  const url = 'http://127.0.0.1:' + port + '/'
  log('[host] listening ' + url)

  return {
    url,
    port,
    async dispose() {
      await ctx.dispose()
      await new Promise((resolve) => server.close(() => resolve()))
    },
  }
}

module.exports = { startHost }
