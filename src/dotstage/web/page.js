// Shared by the web pages of mods that stream a picture to the matrix (live, retro, doom), served as
// /ext/page.js: language (same choice as the Dotstage UI), the stream (dotstage/browser_screen.py),
// touch pad, gamepads and controller mode. Exposed as window.Page.
;(() => {
  'use strict'
  for (const k of Object.keys(localStorage)) if (k.startsWith('pyxel.')) { const n = 'dotstage' + k.slice(5); if (localStorage.getItem(n) === null) localStorage.setItem(n, localStorage.getItem(k)); localStorage.removeItem(k) } // keys from before the rename
  const IN_FLIGHT = 2 // frames sent but not yet confirmed by Dotstage: a busy Pi never gets a backlog

  // --- language ----------------------------------------------------------------------------------
  const DE = {
    connecting: 'verbinde …', live: 'Matrix verbunden', offline: 'Matrix getrennt, neuer Versuch …',
    login: 'Bitte in Dotstage anmelden', 'On the matrix': 'Auf der Matrix', Pause: 'Pause', Resume: 'Weiter',
    'Controller mode': 'Controller-Modus', 'Pause / resume': 'Pause / weiter', 'Leave controller mode': 'Controller-Modus verlassen',
  }
  const lang = localStorage.getItem('dotstage.lang') || ((navigator.languages || [navigator.language]).some((l) => l?.startsWith('de')) ? 'de' : 'en')
  const t = (s, params) => Object.entries(params || {}).reduce((out, [k, v]) => out.replaceAll(`{${k}}`, v), (lang === 'de' && DE[s]) || s)

  // translate(de): adds the page's German strings, then fills [data-t] texts and [data-title] tooltips
  function translate(de = {}) {
    Object.assign(DE, de)
    document.documentElement.lang = lang
    for (const el of document.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t)
    for (const el of document.querySelectorAll('[data-title]')) el.title = el.ariaLabel = t(el.dataset.title)
  }
  const clock = () => new Date().toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' })

  // --- stream to the matrix ----------------------------------------------------------------------
  // connect({ onSize, stopWhenHidden }) -> { size, send(rgba), stop() }
  //   size: { width, height } of the matrix; onSize(width, height) runs when Dotstage tells it.
  //   send(rgba): RGBA pixels at that size (ImageData.data). Returns false if the frame was dropped
  //     (offline, or Dotstage still busy with two frames): just send a newer one next time.
  //   stop(): back to the playlist right away (the next send shows the picture again).
  //   stopWhenHidden: stop() when the tab is hidden. Fills the #status chip.
  function connect({ onSize = () => {}, stopWhenHidden = false } = {}) {
    const status = document.getElementById('status')
    const setStatus = (key, cls = '', html = '') => {
      status.className = `chip ${cls}`
      status.innerHTML = html || t(key)
    }
    const mod = location.pathname.split('/')[2] // /ext/<mod>/…
    let ws = null, inFlight = 0
    const stream = {
      size: { width: 64, height: 64 },
      send(rgba) {
        const { width, height } = stream.size
        if (ws?.readyState !== WebSocket.OPEN || inFlight >= IN_FLIGHT || rgba.length !== width * height * 4) return false
        inFlight++
        const rgb = new Uint8Array(width * height * 3)
        for (let i = 0, j = 0; i < rgba.length; i += 4, j += 3) {
          rgb[j] = rgba[i]
          rgb[j + 1] = rgba[i + 1]
          rgb[j + 2] = rgba[i + 2]
        }
        ws.send(rgb)
        return true
      },
      stop() {
        if (ws?.readyState === WebSocket.OPEN) ws.send('stop')
      },
    }
    function open() {
      setStatus('connecting')
      inFlight = 0
      ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ext/${mod}/stream`)
      ws.onmessage = (e) => {
        if (e.data === 'ok') return void (inFlight = Math.max(0, inFlight - 1))
        stream.size = JSON.parse(e.data)
        setStatus('live', 'ok')
        onSize(stream.size.width, stream.size.height)
      }
      ws.onclose = (e) => {
        ws = null
        if (e.code === 4401 || e.code === 403 || e.code === 1008) return setStatus('login', 'err', `<a href="/">${t('login')}</a>`)
        setStatus('offline', 'err')
        setTimeout(open, 2000)
      }
    }
    open()
    if (stopWhenHidden) document.addEventListener('visibilitychange', () => document.hidden && stream.stop())
    return stream
  }

  // sizeCanvas(canvas, w, h): matrix-sized canvas; the CSS shows it bigger, --ar is its shape
  function sizeCanvas(canvas, w, h) {
    canvas.width = w
    canvas.height = h
    canvas.style.setProperty('--ar', `${w} / ${h}`)
  }

  // --- touch pad (#pad) --------------------------------------------------------------------------
  const buzz = () => navigator.vibrate?.(8) // a short tick where the phone supports it (Android)

  // buttons(selector, press): press(button, on), exactly once each way
  function buttons(selector, press) {
    for (const btn of document.querySelectorAll(selector)) {
      let on = false
      const set = (next) => (e) => {
        e.preventDefault()
        if (next === on) return // pointerleave after pointerup: release only once
        on = next
        if (on) buzz()
        btn.classList.toggle('on', on)
        press(btn, on)
      }
      btn.addEventListener('pointerdown', set(true))
      for (const ev of ['pointerup', 'pointercancel', 'pointerleave']) btn.addEventListener(ev, set(false))
    }
  }

  // dpad(press, names): press(name, on). The cross (.dpad, arms with data-b) reads where the thumb is,
  // so it can slide between directions and press diagonals.
  function dpad(press, [up, down, left, right] = ['UP', 'DOWN', 'LEFT', 'RIGHT']) {
    const pad = document.querySelector('.dpad')
    const dirs = { [up]: false, [down]: false, [left]: false, [right]: false }
    function set(next) {
      for (const k of Object.keys(dirs)) {
        const on = !!next[k]
        if (on === dirs[k]) continue
        dirs[k] = on
        if (on) buzz()
        pad.querySelector(`[data-b="${k}"]`).classList.toggle('on', on)
        press(k, on)
      }
    }
    function thumb(e) {
      const r = pad.getBoundingClientRect()
      const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5
      // middle: nothing; only 35-55° off an axis (the empty corners) is a diagonal, so a thumb low on ▶
      // stays ▶ and does not also press ▼ (ducking in many games)
      const ax = Math.abs(x), ay = Math.abs(y), dead = 0.1
      return { [left]: x < -dead && ax > ay * 0.7, [right]: x > dead && ax > ay * 0.7,
               [up]: y < -dead && ay > ax * 0.7, [down]: y > dead && ay > ax * 0.7 }
    }
    pad.addEventListener('pointerdown', (e) => { e.preventDefault(); pad.setPointerCapture(e.pointerId); set(thumb(e)) })
    pad.addEventListener('pointermove', (e) => { if (pad.hasPointerCapture(e.pointerId)) set(thumb(e)) })
    for (const ev of ['pointerup', 'pointercancel']) pad.addEventListener(ev, () => set({}))
    document.getElementById('pad').addEventListener('contextmenu', (e) => e.preventDefault()) // long press: no menu
  }

  // gamepads(press) -> poll(), to call once per frame; press(player, name, on). Standard layout (Xbox,
  // PlayStation, Switch Pro …): right/top face button = A, bottom/left = B, LB/RB = L/R; the second pad is player 2.
  const PAD = { 0: 'B', 2: 'B', 1: 'A', 3: 'A', 4: 'L', 5: 'R', 8: 'SELECT', 9: 'START', 12: 'UP', 13: 'DOWN', 14: 'LEFT', 15: 'RIGHT' }
  function gamepads(press) {
    const held = new Map()
    return () => {
      for (const gp of navigator.getGamepads?.() ?? []) {
        if (!gp || gp.mapping !== 'standard' || gp.index > 1) continue
        const player = gp.index + 1
        const [x = 0, y = 0] = gp.axes
        const on = { UP: y < -0.5, DOWN: y > 0.5, LEFT: x < -0.5, RIGHT: x > 0.5 }
        for (const [i, name] of Object.entries(PAD)) on[name] = on[name] || !!gp.buttons[i]?.pressed
        for (const [name, pressed] of Object.entries(on)) {
          const key = `${player}:${name}`
          if (pressed === !!held.get(key)) continue
          held.set(key, pressed)
          press(player, name, pressed)
        }
      }
    }
  }

  // controllerMode(): fullscreen, landscape, big buttons (body.controller); the matrix is the screen.
  // #ctrlmode turns it on, [data-do="exit"] off; another [data-do] clicks the button with that id.
  function controllerMode() {
    async function set(on) {
      document.body.classList.toggle('controller', on)
      if (on) {
        try {
          await document.documentElement.requestFullscreen?.({ navigationUI: 'hide' })
          await window.screen.orientation?.lock?.('landscape') // Android; iPhones: turn the phone yourself
        } catch { /* not supported: the layout works without */ }
      } else if (document.fullscreenElement) {
        document.exitFullscreen?.()
      }
    }
    document.getElementById('ctrlmode').addEventListener('click', () => set(true))
    document.addEventListener('fullscreenchange', () => {
      if (!document.fullscreenElement) document.body.classList.remove('controller') // back gesture leaves it too
    })
    for (const btn of document.querySelectorAll('[data-do]')) {
      btn.addEventListener('click', () => (btn.dataset.do === 'exit' ? set(false) : document.getElementById(btn.dataset.do).click()))
    }
  }

  window.Page = { lang, t, translate, clock, connect, sizeCanvas, buttons, dpad, gamepads, controllerMode }
})()
