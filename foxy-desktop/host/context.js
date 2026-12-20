'use strict'

function createHostContext(host, log) {
  const cleanups = []
  const disposers = []
  const services = new Map()
  const hooks = new Map()
  const levelNames = ['debug', 'info', 'warn', 'error', 'success']
  const logMethods = {}
  for (const level of levelNames) {
    logMethods[level] = (message) => {
      const text = message && message.stack ? message.stack : String(message)
      log('[' + level + '] ' + text)
    }
  }
  const methods = new Set(['debug', 'info', 'warn', 'error', 'success'])
  const logger = new Proxy(logMethods, {
    get(target, property) {
      if (typeof property === 'string' && methods.has(property)) return target[property]
      if (property === 'log') return logMethods.info
      if (typeof property === 'symbol') return undefined
      return () => {}
    },
  })

  const ctx = {
    logger,
    get(name) { return services.get(name) },
    set(name, value) { services.set(name, value) },
    provide(name, value) { services.set(name, value) },
    inject(deps, callback) {
      const list = Array.isArray(deps) ? deps : [deps]
      if (!list.every((dep) => services.has(dep))) return
      try {
        const disposer = callback(ctx)
        if (typeof disposer === 'function') disposers.push(disposer)
      } catch (error) {
        log('[host] inject callback failed: ' + (error && error.stack || error))
      }
    },
    plugin(plugin, config) { return host.loadPlugin(plugin, config) },
    effect(scope, label) {
      const run = typeof label === 'function' ? label : scope
      try {
        const disposer = run()
        if (typeof disposer === 'function') {
          cleanups.push(disposer)
          return disposer
        }
      } catch (error) {
        log('[host] effect failed: ' + (error && error.stack || error))
      }
      return () => {}
    },
    on(name, callback) {
      if (!hooks.has(name)) hooks.set(name, [])
      hooks.get(name).push(callback)
      return () => {
        const list = hooks.get(name)
        const index = list ? list.indexOf(callback) : -1
        if (index >= 0) list.splice(index, 1)
      }
    },
    emit(name, ...args) {
      for (const callback of [...(hooks.get(name) || [])]) {
        try { callback(...args) } catch (error) { log('[host] event ' + name + ' failed: ' + (error && error.stack || error)) }
      }
    },
    async dispose() {
      for (const callback of [...(hooks.get('dispose') || [])]) {
        try { await callback() } catch (error) { log('[host] dispose event failed: ' + (error && error.stack || error)) }
      }
      for (const fn of cleanups.splice(0).reverse()) {
        try { await fn() } catch (error) { log('[host] cleanup failed: ' + (error && error.stack || error)) }
      }
      for (const fn of disposers.splice(0).reverse()) {
        try { await fn() } catch (error) { log('[host] disposer failed: ' + (error && error.stack || error)) }
      }
      for (const value of services.values()) {
        if (value && typeof value.dispose === 'function' && typeof value.then !== 'function') {
          try { await value.dispose() } catch {}
        }
      }
    },
  }
  return ctx
}

module.exports = { createHostContext }
