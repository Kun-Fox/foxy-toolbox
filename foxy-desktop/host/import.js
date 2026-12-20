'use strict'

const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')

const IMPORT_DIRS = ['foxy', 'foxy-bili', 'foxy-weibo', 'foxy-game', 'foxy-oopz']

async function importDshData({ homeDir, log }) {
  const candidates = [process.env.FOXY_IMPORT_FROM, path.join(os.homedir(), '.dsh')].filter(Boolean)
  for (const source of candidates) {
    if (!source || !fs.existsSync(source)) continue
    let copied = 0
    for (const dir of IMPORT_DIRS) {
      const from = path.join(source, dir)
      const to = path.join(homeDir, dir)
      if (!fs.existsSync(from) || fs.existsSync(to)) continue
      try {
        fs.cpSync(from, to, { recursive: true })
        copied += 1
        log('[import] copied ' + dir + ' from ' + from)
      } catch (error) {
        log('[import] failed ' + dir + ': ' + (error && error.message || error))
      }
    }
    log('[import] source=' + source + ' copied=' + copied)
    break
  }
}

module.exports = { importDshData }
