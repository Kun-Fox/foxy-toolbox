'use strict'

const { app, BrowserWindow, Menu, dialog, shell } = require('electron')
const path = require('node:path')
const fs = require('node:fs')
const { importDshData } = require('./host/import')
const { startHost } = require('./host/server')

const appDir = __dirname
const exeDir = path.dirname(process.execPath)
const dataDir = process.env.FOXY_DATA_DIR || path.join(exeDir, 'data')
const homeDir = path.join(dataDir, 'home')
const electronDir = path.join(dataDir, 'electron')
const logsDir = path.join(dataDir, 'logs')

fs.mkdirSync(homeDir, { recursive: true })
fs.mkdirSync(electronDir, { recursive: true })
fs.mkdirSync(logsDir, { recursive: true })
app.setPath('userData', electronDir)
app.setPath('logs', logsDir)

const logFile = path.join(logsDir, 'main.log')
function log(line) {
  const text = `[${new Date().toISOString()}] ${line}`
  try { fs.appendFileSync(logFile, text + '\n') } catch {}
  try { console.log(text) } catch {}
}

process.on('uncaughtException', (error) => log('uncaughtException: ' + (error && error.stack || error)))
process.on('unhandledRejection', (error) => log('unhandledRejection: ' + (error && error.stack || error)))

let mainWindow = null
let host = null
let quitting = false

function createMenu() {
  const template = [
    {
      label: '文件',
      submenu: [
        { label: '打开数据目录', click: () => void shell.openPath(dataDir) },
        { label: '打开日志目录', click: () => void shell.openPath(logsDir) },
        { type: 'separator' },
        { label: '退出 Foxy', role: 'quit' },
      ],
    },
    {
      label: '编辑',
      submenu: [
        { label: '撤销', role: 'undo' },
        { label: '重做', role: 'redo' },
        { type: 'separator' },
        { label: '剪切', role: 'cut' },
        { label: '复制', role: 'copy' },
        { label: '粘贴', role: 'paste' },
        { label: '全选', role: 'selectAll' },
      ],
    },
    {
      label: '视图',
      submenu: [
        { label: '重新加载', role: 'reload' },
        { label: '切换开发者工具', role: 'toggleDevTools' },
        { type: 'separator' },
        { label: '实际大小', role: 'resetZoom' },
        { label: '放大', role: 'zoomIn' },
        { label: '缩小', role: 'zoomOut' },
        { type: 'separator' },
        { label: '全屏', role: 'togglefullscreen' },
      ],
    },
    {
      label: '帮助',
      submenu: [
        {
          label: '关于 Foxy',
          click: () => {
            dialog.showMessageBox({
              type: 'info',
              title: 'Foxy',
              message: 'Foxy 独立桌面版',
              detail: '版本 ' + app.getVersion() + '\n数据目录：' + dataDir,
            })
          },
        },
      ],
    },
  ]
  Menu.setApplicationMenu(Menu.buildFromTemplate(template))
}

async function runSmoke(win) {
  try {
    const tab = String(process.env.FOXY_SMOKE_TAB || '').replace(/[^a-zA-Z0-9_-]/g, '')
    if (tab) {
      await win.webContents.executeJavaScript(`(() => { const el = document.querySelector('[data-tab="${tab}"]'); if (el) el.click(); return Boolean(el); })()`)
      await new Promise((resolve) => setTimeout(resolve, 1400))
    }
    const deadline = Date.now() + 20000
    while (Date.now() < deadline && !(await win.webContents.executeJavaScript('Boolean(window.__FOXY_READY__)'))) {
      await new Promise((resolve) => setTimeout(resolve, 300))
    }
    const consoleTab = String(process.env.FOXY_SMOKE_CONSOLE_TAB || '')
    if (consoleTab) {
      await win.webContents.executeJavaScript(`(() => { const tabs = [...document.querySelectorAll('.foxy-console-tab')]; const target = tabs.find((node) => node.textContent.includes(${JSON.stringify(consoleTab)})); if (target) target.click(); return Boolean(target); })()`)
      await new Promise((resolve) => setTimeout(resolve, 1800))
    }
    const smokeSend = String(process.env.FOXY_SMOKE_SEND || '')
    if (smokeSend) {
      await win.webContents.executeJavaScript(`(() => { const input = document.querySelector('#chat-input'); const button = document.querySelector('#chat-send-btn'); if (!input || !button) return false; input.value = ${JSON.stringify(smokeSend)}; button.click(); return true; })()`)
      const sendDeadline = Date.now() + 150000
      while (Date.now() < sendDeadline) {
        await new Promise((resolve) => setTimeout(resolve, 500))
        const done = await win.webContents.executeJavaScript('(() => { const b = document.querySelector("#chat-send-btn"); return Boolean(b && !b.disabled && !document.querySelector("#chat-typing")); })()')
        if (done) break
      }
      await new Promise((resolve) => setTimeout(resolve, 600))
    }
    await new Promise((resolve) => setTimeout(resolve, 1200))
    const image = await win.webContents.capturePage()
    fs.writeFileSync(process.env.FOXY_SMOKE_SHOT, image.toPNG())
    log('smoke screenshot saved: ' + process.env.FOXY_SMOKE_SHOT)
  } catch (error) {
    log('smoke failed: ' + (error && error.stack || error))
  }
  app.quit()
}

async function start() {
  createMenu()
  await importDshData({ homeDir, log })
  host = await startHost({ appDir, dataDir: homeDir, log })
  log('host ready at ' + host.url)

  mainWindow = new BrowserWindow({
    width: 1440,
    height: 920,
    minWidth: 1000,
    minHeight: 640,
    title: 'Foxy',
    backgroundColor: '#121316',
    show: false,
    autoHideMenuBar: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  })
  mainWindow.once('ready-to-show', () => mainWindow.show())
  mainWindow.on('closed', () => { mainWindow = null })
  mainWindow.webContents.on('console-message', (...args) => {
    const details = args[1] && typeof args[1] === 'object' ? args[1] : { level: args[1], message: args[2] }
    const level = String(details.level ?? details.severity ?? '')
    if (level === '2' || level === '3' || level === 'error' || level === 'warning') {
      log('[renderer:' + level + '] ' + String(details.message || '').slice(0, 600))
    }
  })
  mainWindow.webContents.once('did-finish-load', () => {
    if (process.env.FOXY_SMOKE_SHOT) setTimeout(() => runSmoke(mainWindow), 800)
  })
  await mainWindow.loadURL(host.url)
}

const gotLock = app.requestSingleInstanceLock()
if (!gotLock) {
  app.quit()
} else {
  app.on('second-instance', () => {
    if (!mainWindow) return
    if (mainWindow.isMinimized()) mainWindow.restore()
    mainWindow.show()
    mainWindow.focus()
  })
  app.whenReady().then(() => {
    start().catch((error) => {
      log('startup failed: ' + (error && error.stack || error))
      dialog.showErrorBox('Foxy 启动失败', String(error && error.stack || error))
      app.exit(1)
    })
  })
  app.on('window-all-closed', () => { app.quit() })
  app.on('before-quit', (event) => {
    if (!host || quitting) return
    event.preventDefault()
    quitting = true
    Promise.resolve()
      .then(() => host.dispose())
      .catch((error) => log('host dispose failed: ' + (error && error.message || error)))
      .finally(() => { host = null; app.quit() })
  })
}
