(function () {
  'use strict'

  const $ = (selector) => document.querySelector(selector)
  const state = {
    messages: [],
    settings: null,
    busy: false,
    consoleMounted: false,
  }

  function el(tag, className, text) {
    const node = document.createElement(tag)
    if (className) node.className = className
    if (text != null) node.textContent = text
    return node
  }

  async function api(pathname, options) {
    const response = await fetch(pathname, Object.assign({ headers: { 'content-type': 'application/json' } }, options || {}))
    let data = null
    try { data = await response.json() } catch {}
    if (!response.ok || (data && data.ok === false)) {
      const error = new Error((data && data.error) || ('HTTP ' + response.status))
      error.status = response.status
      throw error
    }
    return data
  }

  function setStatus(text, isError) {
    const node = $('#chat-status')
    if (!node) return
    node.textContent = text || ''
    node.style.color = isError ? '#e08c86' : '#9aa0aa'
  }

  function updateBadge() {
    const badge = $('#model-badge')
    if (!badge) return
    const settings = state.settings
    if (!settings) { badge.textContent = ''; return }
    const keyLabel = settings.hasApiKey ? ('已配置 Key' + (settings.apiKeyFrom ? ' · ' + settings.apiKeyFrom : '')) : '未配置 Key'
    badge.textContent = settings.model + ' · ' + keyLabel
  }

  function renderMessages() {
    const box = $('#chat-messages')
    if (!box) return
    box.innerHTML = ''
    if (!state.messages.length) {
      const welcome = el('div', 'chat-welcome')
      welcome.appendChild(el('div', 'chat-welcome-title', '你好呀，我是 Foxy'))
      welcome.appendChild(el('div', 'chat-welcome-sub', '有什么想聊的，直接告诉我吧。'))
      box.appendChild(welcome)
      return
    }
    for (const message of state.messages) {
      const row = el('div', 'msg ' + (message.role === 'user' ? 'msg-user' : 'msg-assistant'))
      row.appendChild(el('div', 'msg-avatar', message.role === 'user' ? '你' : 'F'))
      row.appendChild(el('div', 'msg-bubble', message.content))
      box.appendChild(row)
    }
    box.scrollTop = box.scrollHeight
  }

  function showTyping() {
    const box = $('#chat-messages')
    if (!box || $('#chat-typing')) return
    const typing = el('div', 'typing')
    typing.id = 'chat-typing'
    typing.appendChild(el('span'))
    typing.appendChild(el('span'))
    typing.appendChild(el('span'))
    box.appendChild(typing)
    box.scrollTop = box.scrollHeight
  }

  function hideTyping() {
    const node = $('#chat-typing')
    if (node) node.remove()
  }

  function setBusy(busy) {
    state.busy = Boolean(busy)
    const button = $('#chat-send-btn')
    const input = $('#chat-input')
    if (button) {
      button.disabled = state.busy
      button.textContent = state.busy ? '…' : '发送'
    }
    if (input) input.disabled = state.busy
  }

  async function loadState() {
    const data = await api('/api/foxy-desktop/chat/state')
    state.messages = Array.isArray(data.messages) ? data.messages : []
    state.settings = data.settings || null
    state.busy = Boolean(data.busy)
    setBusy(state.busy)
    renderMessages()
    updateBadge()
  }

  function openSettings() {
    const panel = $('#settings-panel')
    if (!panel) return
    const settings = state.settings || {}
    $('#settings-base-url').value = settings.baseUrl || ''
    $('#settings-model').value = settings.model || ''
    $('#settings-api-key').value = ''
    $('#settings-api-key').placeholder = settings.hasApiKey ? '已配置（来源 ' + (settings.apiKeyFrom || '设置') + '）留空保持不变' : '请输入 API Key'
    $('#settings-hint').textContent = settings.hasApiKey
      ? '当前 Key 来源：' + (settings.apiKeyFrom === 'chat' ? '本页设置' : (settings.apiKeyFrom || '未知'))
      : '还没有可用的 API Key。'
    panel.hidden = false
  }

  function closeSettings() {
    const panel = $('#settings-panel')
    if (panel) panel.hidden = true
  }

  async function saveSettings() {
    const payload = {
      baseUrl: $('#settings-base-url').value.trim(),
      model: $('#settings-model').value.trim(),
      apiKey: $('#settings-api-key').value.trim(),
    }
    const data = await api('/api/foxy-desktop/chat/settings', { method: 'POST', body: JSON.stringify(payload) })
    state.settings = data.settings
    updateBadge()
    closeSettings()
    setStatus('模型设置已保存')
    setTimeout(() => setStatus(''), 2500)
  }

  async function sendMessage() {
    const input = $('#chat-input')
    if (!input || state.busy) return
    const text = input.value.trim()
    if (!text) return
    setStatus('')
    state.messages.push({ role: 'user', content: text, at: Date.now() })
    input.value = ''
    renderMessages()
    setBusy(true)
    showTyping()
    try {
      const data = await api('/api/foxy-desktop/chat/send', { method: 'POST', body: JSON.stringify({ text }) })
      if (Array.isArray(data.messages)) state.messages = data.messages
      if (data.settings) state.settings = data.settings
      renderMessages()
      updateBadge()
    } catch (error) {
      hideTyping()
      setStatus(error.message || String(error), true)
    } finally {
      hideTyping()
      setBusy(false)
      if (input) input.focus()
    }
  }

  async function clearChat() {
    if (state.busy) return
    try {
      await api('/api/foxy-desktop/chat/clear', { method: 'POST', body: '{}' })
      state.messages = []
      renderMessages()
      setStatus('对话已清空')
      setTimeout(() => setStatus(''), 2000)
    } catch (error) {
      setStatus(error.message || String(error), true)
    }
  }

  function switchTab(tab) {
    const target = tab === 'console' ? 'console' : 'chat'
    for (const button of document.querySelectorAll('.topnav-tab')) {
      button.classList.toggle('is-active', button.dataset.tab === target)
    }
    for (const view of document.querySelectorAll('.view')) {
      view.classList.toggle('is-active', view.id === 'view-' + target)
    }
    if (target === 'console') mountConsole()
  }

  function mountConsole() {
    if (state.consoleMounted) return
    state.consoleMounted = true
    const rootNode = $('#console-root')
    if (!rootNode) return
    const React = window.React
    const ReactDOM = window.ReactDOM
    if (!React || !ReactDOM) {
      rootNode.appendChild(el('div', 'console-error', 'React 没有加载成功，无法显示控制台。'))
      return
    }
    const loader = window.__ModuleLoader__
    const slots = {
      _items: new Map(),
      inject(name, callback) {
        try { callback() } catch (error) { console.error('[console] slot inject failed', name, error) }
      },
      register(options, Component) {
        const key = [options && options.name, (options && (options.id || options.key || options.order)) || ''].join(':')
        slots._items.set(key, { options: options || {}, Component })
        return () => slots._items.delete(key)
      },
    }
    const clientCtx = {
      slots,
      _disposers: [],
      effect(fn) {
        try {
          const disposer = fn()
          if (typeof disposer === 'function') clientCtx._disposers.push(disposer)
        } catch (error) {
          console.error('[console] effect failed', error)
        }
      },
      foxy: {},
      get(name) { return name === 'foxy' ? {} : undefined },
    }
    for (const id of ['dsh-foxy', 'dsh-foxy-memory', 'dsh-foxy-bili', 'dsh-foxy-weibo', 'dsh-foxy-game', 'dsh-foxy-oopz']) {
      const reg = loader && loader.regs ? loader.regs.get(id) : null
      if (!reg) { console.warn('[console] missing plugin client', id); continue }
      try {
        const mod = reg.factory((name) => {
          if (name === 'react') return window.React
          throw new Error('不支持的模块：' + name)
        })
        if (mod && typeof mod.apply === 'function') mod.apply(clientCtx)
      } catch (error) {
        console.error('[console] client apply failed', id, error)
      }
    }
    const entries = [...slots._items.values()]
    const mainEntry = entries.find((entry) => entry.options && entry.options.name === 'main' && entry.options.key === 'dsh-foxy')
      || entries.find((entry) => entry.options && entry.options.name === 'main')
    if (!mainEntry) {
      rootNode.appendChild(el('div', 'console-error', '没有找到主控制台组件（dsh-foxy 客户端未注册）。'))
      return
    }
    class ErrorBoundary extends React.Component {
      constructor(props) { super(props); this.state = { error: null } }
      static getDerivedStateFromError(error) { return { error } }
      componentDidCatch(error) { console.error('[console] render error', error) }
      render() {
        if (this.state.error) {
          return React.createElement('div', { className: 'console-error' }, '控制台渲染出错：' + String(this.state.error && this.state.error.message || this.state.error))
        }
        return this.props.children
      }
    }
    const root = ReactDOM.createRoot(rootNode)
    root.render(React.createElement(ErrorBoundary, null, React.createElement(mainEntry.Component)))
  }

  document.addEventListener('DOMContentLoaded', () => {
    for (const button of document.querySelectorAll('.topnav-tab')) {
      button.addEventListener('click', () => switchTab(button.dataset.tab))
    }
    $('#chat-settings-btn').addEventListener('click', openSettings)
    $('#settings-close-btn').addEventListener('click', closeSettings)
    $('#settings-save-btn').addEventListener('click', () => saveSettings().catch((error) => setStatus(error.message || String(error), true)))
    $('#chat-clear-btn').addEventListener('click', clearChat)
    $('#chat-send-btn').addEventListener('click', sendMessage)
    $('#chat-input').addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault()
        sendMessage()
      }
    })
    loadState()
      .catch((error) => setStatus('状态加载失败：' + (error.message || error), true))
      .finally(() => { window.__FOXY_READY__ = true })
  })
})()
