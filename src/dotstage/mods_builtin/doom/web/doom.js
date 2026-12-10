// Dotstage Doom: the engine (jacobenget/doom.wasm, GPL-2.0, shareware WAD built in) runs here; Dotstage
// downloads it on the first start. About 30 times a second the picture is scaled to the matrix and sent
// over /api/ext/doom/stream, the same protocol as the Retro page. Input: keyboard, gamepads, touch pad.
;(() => {
  'use strict'
  for (const k of Object.keys(localStorage)) if (k.startsWith('pyxel.')) { const n = 'dotstage' + k.slice(5); if (localStorage.getItem(n) === null) localStorage.setItem(n, localStorage.getItem(k)); localStorage.removeItem(k) } // keys from before the rename
  const SEND_FPS = 30, IN_FLIGHT = 2 // frames sent but not yet confirmed by Dotstage
  const TICRATE = 35, ASPECT = 4 / 3 // Doom's 320x200 (here doubled) was made for a 4:3 screen
  const API = '/api/ext/doom'

  // --- language: same choice as the Dotstage UI ----------------------------------------------
  const DE = {
    'Loading the Doom engine …': 'Doom-Engine wird geladen …',
    'The first start downloads it from GitHub (4.5 MB).': 'Beim ersten Start wird sie von GitHub geladen (4,5 MB).',
    'Could not start Doom: ': 'Doom lässt sich nicht starten: ',
    'Doom has stopped. Reload the page to play again.': 'Doom wurde beendet. Seite neu laden, um weiterzuspielen.',
    'On the matrix': 'Auf der Matrix', Pause: 'Pause', Resume: 'Weiter', Picture: 'Bild',
    'Fill (middle, sides cut)': 'Füllen (Mitte, Seiten abgeschnitten)', 'Whole picture': 'Ganzes Bild',
    'Smooth scaling': 'Weich skalieren', 'Always run': 'Immer rennen',
    'Controller mode': 'Controller-Modus', 'Pause / resume': 'Pause / weiter', 'Leave controller mode': 'Controller-Modus verlassen',
    connecting: 'verbinde …', live: 'Matrix verbunden', offline: 'Matrix getrennt, neuer Versuch …', login: 'Bitte in Dotstage anmelden',
    'Save games are stored on Dotstage (6 slots).': 'Spielstände werden auf Dotstage gespeichert (6 Plätze).',
    'Could not load the save games, saving is off: ': 'Spielstände ließen sich nicht laden, Speichern ist aus: ',
    'Slot {n} saved on Dotstage at ': 'Platz {n} auf Dotstage gesichert um ', 'Saving failed: ': 'Speichern fehlgeschlagen: ',
    'Arrows = move/turn · Ctrl = fire · Space = use/open · Shift = run · Alt + arrows or , . = strafe · 1-7 = weapon · Tab = map · Esc = menu · F2/F3 = save/load · −/+ = view size (smaller view = bigger on the matrix: try fullscreen with +).':
      'Pfeiltasten = laufen/drehen · Strg = schießen · Leertaste = benutzen/öffnen · Umschalt = rennen · Alt + Pfeile oder , . = seitwärts · 1-7 = Waffe · Tab = Karte · Esc = Menü · F2/F3 = speichern/laden · −/+ = Bildgröße (mit + bis Vollbild: größer auf der Matrix).',
    'Gamepad: left stick = move/strafe · right stick = turn · RT = fire · A = use/OK · B = back · LB/RB or Y = weapon · LT = run · View = map · Start = menu.':
      'Gamepad: linker Stick = laufen/seitwärts · rechter Stick = drehen · RT = schießen · A = benutzen/OK · B = zurück · LB/RB oder Y = Waffe · LT = rennen · View = Karte · Start = Menü.',
  }
  const lang = localStorage.getItem('dotstage.lang') || ((navigator.languages || [navigator.language]).some((l) => l?.startsWith('de')) ? 'de' : 'en')
  const t = (s, params) => Object.entries(params || {}).reduce((out, [k, v]) => out.replaceAll(`{${k}}`, v), (lang === 'de' && DE[s]) || s)
  document.documentElement.lang = lang
  for (const el of document.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t)
  for (const el of document.querySelectorAll('[data-title]')) el.title = el.ariaLabel = t(el.dataset.title)

  const $ = (id) => document.getElementById(id)
  const status = $('status'), mini = $('mini'), pauseBtn = $('pause')
  const miniCtx = mini.getContext('2d', { willReadFrequently: true })
  const canvas = document.createElement('canvas')
  $('screen').append(canvas)
  const canvasCtx = canvas.getContext('2d')
  let size = { width: 64, height: 64 }
  function setStatus(key, cls, html) {
    status.className = `chip ${cls || ''}`
    status.innerHTML = html || t(key)
  }
  const saveInfo = (text) => { $('saveinfo').textContent = text }
  const clockText = () => new Date().toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' })

  // --- clock: real time, but a gap (paused, hidden tab) counts as at most 100 ms, so Doom never
  // fast-forwards. It must keep moving inside tickGame: Doom busy-waits on it for the next tic.
  let clock = 1, lastReal = performance.now(), base = null // base: Doom counts its tics from its first reading
  function now(advance = true) {
    const real = performance.now()
    if (advance) clock += Math.min(real - lastReal, 100)
    lastReal = real
    return Math.floor(clock)
  }

  // --- save games: Doom's 6 slots, kept on the Pi; read before the start, written right away ------
  const saves = new Map()
  let savesOk = false
  async function loadSaves() {
    try {
      const r = await fetch(`${API}/saves`, { cache: 'no-store' })
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      for (const slot of await r.json()) {
        const s = await fetch(`${API}/saves/${slot}`, { cache: 'no-store' })
        if (!s.ok) throw new Error(`HTTP ${s.status}`)
        saves.set(slot, new Uint8Array(await s.arrayBuffer()))
      }
      savesOk = true
      saveInfo(t('Save games are stored on Dotstage (6 slots).'))
    } catch (e) {
      // never let Doom show a slot as empty and overwrite a save we could not read
      saveInfo(t('Could not load the save games, saving is off: ') + e.message)
    }
  }
  function writeSave(slot, ptr, length) {
    if (!savesOk) return 0 // Doom then says it could not save
    const data = mem(ptr, length).slice()
    saves.set(slot, data)
    fetch(`${API}/saves/${slot}`, { method: 'PUT', body: data })
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        saveInfo(t('Slot {n} saved on Dotstage at ', { n: slot + 1 }) + clockText())
      })
      .catch((e) => saveInfo(t('Saving failed: ') + e.message))
    return length
  }

  // --- engine ----------------------------------------------------------------------------------
  let doom = null, image = null, pixels = null, running = false
  const mem = (ptr, n) => new Uint8Array(doom.memory.buffer, ptr, n) // re-created: wasm memory may grow
  const message = (ptr, n) => new TextDecoder().decode(mem(ptr, n))

  function drawFrame(ptr) { // Doom's pixels are BGRA bytes, the canvas wants RGBA
    const src = new Uint32Array(doom.memory.buffer, ptr, pixels.length)
    for (let i = 0; i < src.length; i++) {
      const p = src[i]
      pixels[i] = 0xff000000 | (p & 0xff00) | ((p >> 16) & 0xff) | ((p & 0xff) << 16)
    }
    canvasCtx.putImageData(image, 0, 0)
  }

  async function start() {
    $('loadinfo').textContent = t('The first start downloads it from GitHub (4.5 MB).')
    const [engine] = await Promise.all([fetch(`${API}/engine`), loadSaves()])
    if (!engine.ok) throw new Error((await engine.json().catch(() => ({}))).detail || `HTTP ${engine.status}`)
    const { instance } = await WebAssembly.instantiate(await engine.arrayBuffer(), {
      loading: {
        onGameInit(w, h) {
          canvas.width = w
          canvas.height = h
          image = canvasCtx.createImageData(w, h)
          pixels = new Uint32Array(image.data.buffer)
        },
        wadSizes() {}, // no WAD of our own: the built-in shareware WAD
        readWads() {},
      },
      ui: { drawFrame },
      runtimeControl: {
        timeInMilliseconds() {
          const ms = now()
          base ??= ms
          return BigInt(ms)
        },
      },
      console: {
        onInfoMessage: (ptr, n) => console.log('[Doom]', message(ptr, n)),
        onErrorMessage: (ptr, n) => console.error('[Doom]', message(ptr, n)),
      },
      gameSaving: {
        sizeOfSaveGame: (slot) => saves.get(slot)?.length ?? 0,
        readSaveGame(slot, ptr) {
          const data = saves.get(slot)
          mem(ptr, data.length).set(data)
          return data.length
        },
        writeSaveGame: writeSave,
      },
    })
    doom = instance.exports
    doom.initGame()
    if ($('run').checked) key('SHIFT', true)
    $('loading').hidden = true
    pauseBtn.disabled = false
    setRunning(true)
  }
  start().catch((e) => { $('loadinfo').textContent = t('Could not start Doom: ') + e.message })

  function setRunning(on) {
    running = on
    if (!on) stopMatrix() // back to the playlist right away
    pauseBtn.textContent = t(on ? 'Pause' : 'Resume')
  }
  pauseBtn.addEventListener('click', () => setRunning(!running))

  // --- input: keyboard, pad and touch may hold the same Doom key, so count who holds it -----------
  const held = new Map()
  const code = (name) => (typeof name === 'number' ? name : name.length === 1 ? name.charCodeAt(0) : doom[`KEY_${name}`])
  function key(name, on) {
    if (!doom) return
    const k = code(name), n = (held.get(k) || 0) + (on ? 1 : -1)
    if (n < 0) return
    held.set(k, n)
    if (on && n === 1) doom.reportKeyDown(k)
    if (!on && n === 0) doom.reportKeyUp(k)
  }
  // Doom reads which keys are down once per tic, so a tap has to last longer than one (29 ms)
  const tap = (name) => { key(name, true); setTimeout(() => key(name, false), 100) }
  // pads and the touch button cycle the weapon numbers; Doom ignores the ones you don't have yet
  let weapon = 1
  function nextWeapon(step) {
    weapon = ((weapon - 1 + step + 7) % 7) + 1
    tap(String(weapon))
  }

  const KEYS = {
    ArrowUp: 'UPARROW', ArrowDown: 'DOWNARROW', ArrowLeft: 'LEFTARROW', ArrowRight: 'RIGHTARROW',
    ControlLeft: 'FIRE', ControlRight: 'FIRE', Space: 'USE', ShiftLeft: 'SHIFT', ShiftRight: 'SHIFT',
    AltLeft: 'ALT', AltRight: 'ALT', Tab: 'TAB', Escape: 'ESCAPE', Enter: 'ENTER', NumpadEnter: 'ENTER',
    Backspace: 'BACKSPACE', Comma: 'STRAFE_L', Period: 'STRAFE_R', Pause: 0xff,
    F1: 0xbb, F2: 0xbc, F3: 0xbd, F6: 0xc0, F7: 0xc1, F8: 0xc2, F9: 0xc3, // help, save, load, quick save, end, messages, quick load
  }
  const down = new Map() // e.code -> Doom key, so the key up matches even if Shift changed the character
  document.addEventListener('keydown', (e) => {
    if (e.target.closest?.('select, textarea') || e.metaKey) return
    if (e.repeat) return void (down.has(e.code) && e.preventDefault())
    let k = KEYS[e.code]
    if (k === undefined && e.key.length === 1) {
      const ch = (e.key === '+' ? '=' : e.key.toLowerCase()).charCodeAt(0) // "+" on German keyboards: Doom wants "="
      if (ch < 128) k = ch
    }
    if (k === undefined) return
    e.preventDefault() // arrows would scroll, Tab would move the focus, Alt open the browser menu
    if (k >= 49 && k <= 55) weapon = k - 48
    down.set(e.code, k)
    key(k, true)
  })
  document.addEventListener('keyup', (e) => {
    const k = down.get(e.code)
    if (k === undefined) return
    e.preventDefault()
    down.delete(e.code)
    key(k, false)
  })
  window.addEventListener('blur', () => { // Alt+Tab: the key ups never arrive
    for (const k of down.values()) key(k, false)
    down.clear()
  })

  $('run').checked = localStorage.getItem('dotstage.doom.run') !== '0'
  $('run').addEventListener('change', (e) => {
    localStorage.setItem('dotstage.doom.run', e.target.checked ? '1' : '0')
    key('SHIFT', e.target.checked)
    e.target.blur() // keys go to the game again
  })

  // touch pad
  const buzz = () => navigator.vibrate?.(8) // a short tick where the phone supports it (Android)
  for (const btn of document.querySelectorAll('#pad [data-k], #pad [data-weapon]')) {
    const names = btn.dataset.k?.split(' ') ?? []
    let on = false
    const set = (next) => (e) => {
      e.preventDefault()
      if (next === on) return // pointerleave after pointerup: release only once
      on = next
      if (on) buzz()
      btn.classList.toggle('on', on)
      if (btn.dataset.weapon) on && nextWeapon(1)
      else for (const name of names) key(name, on)
    }
    btn.addEventListener('pointerdown', set(true))
    for (const ev of ['pointerup', 'pointercancel', 'pointerleave']) btn.addEventListener(ev, set(false))
  }

  // the D-pad reads where the thumb is, so it can slide between directions and press diagonals
  const dpad = document.querySelector('.dpad')
  const dirs = { UPARROW: false, DOWNARROW: false, LEFTARROW: false, RIGHTARROW: false }
  function setDirs(next) {
    for (const k of Object.keys(dirs)) {
      const on = !!next[k]
      if (on === dirs[k]) continue
      dirs[k] = on
      if (on) buzz()
      dpad.querySelector(`[data-b="${k}"]`).classList.toggle('on', on)
      key(k, on)
    }
  }
  function thumb(e) {
    const r = dpad.getBoundingClientRect()
    const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5
    const ax = Math.abs(x), ay = Math.abs(y), dead = 0.1 // diagonals only in the empty corners
    return { LEFTARROW: x < -dead && ax > ay * 0.7, RIGHTARROW: x > dead && ax > ay * 0.7,
             UPARROW: y < -dead && ay > ax * 0.7, DOWNARROW: y > dead && ay > ax * 0.7 }
  }
  dpad.addEventListener('pointerdown', (e) => { e.preventDefault(); dpad.setPointerCapture(e.pointerId); setDirs(thumb(e)) })
  dpad.addEventListener('pointermove', (e) => { if (dpad.hasPointerCapture(e.pointerId)) setDirs(thumb(e)) })
  for (const ev of ['pointerup', 'pointercancel']) dpad.addEventListener(ev, () => setDirs({}))
  $('pad').addEventListener('contextmenu', (e) => e.preventDefault()) // long press: no menu

  // controller mode: fullscreen, landscape, big buttons; the matrix is the screen
  async function setController(on) {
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
  $('ctrlmode').addEventListener('click', () => setController(true))
  document.addEventListener('fullscreenchange', () => {
    if (!document.fullscreenElement) document.body.classList.remove('controller') // back gesture leaves it too
  })
  for (const btn of document.querySelectorAll('[data-do]')) {
    btn.addEventListener('click', () => (btn.dataset.do === 'exit' ? setController(false) : $(btn.dataset.do).click()))
  }

  // gamepads with the standard layout (Xbox, PlayStation, Switch Pro …); A also answers Doom's "press Y"
  const PAD = { 0: ['USE', 'ENTER', 'y'], 1: ['ESCAPE'], 2: ['USE'], 6: ['SHIFT'], 7: ['FIRE'], 8: ['TAB'], 9: ['ESCAPE'],
                12: ['UPARROW'], 13: ['DOWNARROW'], 14: ['LEFTARROW'], 15: ['RIGHTARROW'] }
  const PAD_WEAPON = { 3: 1, 4: -1, 5: 1 } // Y, LB, RB
  const padHeld = new Map()
  function pollGamepads() {
    for (const gp of navigator.getGamepads?.() ?? []) {
      if (!gp || gp.mapping !== 'standard') continue
      const [lx = 0, ly = 0, rx = 0] = gp.axes
      const inputs = [
        ['lu', ly < -0.5, ['UPARROW']], ['ld', ly > 0.5, ['DOWNARROW']], ['ll', lx < -0.5, ['STRAFE_L']],
        ['lr', lx > 0.5, ['STRAFE_R']], ['rl', rx < -0.5, ['LEFTARROW']], ['rr', rx > 0.5, ['RIGHTARROW']],
        ...Object.entries(PAD).map(([i, names]) => [i, !!gp.buttons[i]?.pressed, names]),
        ...Object.entries(PAD_WEAPON).map(([i, step]) => [i, !!gp.buttons[i]?.pressed, step]),
      ]
      for (const [id, pressed, what] of inputs) {
        const k = `${gp.index}:${id}`
        if (pressed === !!padHeld.get(k)) continue
        padHeld.set(k, pressed)
        if (typeof what === 'number') pressed && nextWeapon(what)
        else for (const name of what) key(name, pressed)
      }
    }
  }

  // --- stream to the matrix (same protocol as the Retro page) ------------------------------------
  let ws = null, inFlight = 0
  function connect() {
    setStatus('connecting')
    inFlight = 0
    ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${API}/stream`)
    ws.onmessage = (e) => {
      if (e.data === 'ok') return void (inFlight = Math.max(0, inFlight - 1))
      size = JSON.parse(e.data)
      mini.width = size.width
      mini.height = size.height
      mini.style.aspectRatio = `${size.width} / ${size.height}`
      setStatus('live', 'ok')
    }
    ws.onclose = (e) => {
      ws = null
      if (e.code === 4401 || e.code === 403 || e.code === 1008) return setStatus('login', 'err', `<a href="/">${t('login')}</a>`)
      setStatus('offline', 'err')
      setTimeout(connect, 2000)
    }
  }
  connect()
  function stopMatrix() {
    if (ws?.readyState === WebSocket.OPEN) ws.send('stop')
  }
  document.addEventListener('visibilitychange', () => document.visibilityState === 'hidden' && stopMatrix())

  function drawMini() { // Doom's picture at 4:3, scaled or cropped to the matrix
    const { width: w, height: h } = size, sw = canvas.width, sh = canvas.height
    miniCtx.imageSmoothingEnabled = $('smooth').checked
    miniCtx.imageSmoothingQuality = 'high'
    miniCtx.fillStyle = '#000'
    miniCtx.fillRect(0, 0, w, h)
    if ($('fit').value === 'fit') {
      const k = Math.min(w / ASPECT, h), dw = Math.round(k * ASPECT), dh = Math.round(k)
      miniCtx.drawImage(canvas, (w - dw) >> 1, (h - dh) >> 1, dw, dh)
    } else if (w / h < ASPECT) { // matrix narrower than 4:3: cut the sides
      const cw = (sw * w) / h / ASPECT
      miniCtx.drawImage(canvas, (sw - cw) / 2, 0, cw, sh, 0, 0, w, h)
    } else { // wider: cut top and bottom
      const ch = (sh * ASPECT * h) / w
      miniCtx.drawImage(canvas, 0, (sh - ch) / 2, sw, ch, 0, 0, w, h)
    }
  }
  for (const id of ['fit', 'smooth']) {
    $(id).addEventListener('change', (e) => {
      localStorage.setItem(`dotstage.doom.${id}`, id === 'fit' ? e.target.value : e.target.checked ? '1' : '0')
      e.target.blur()
      if (doom) drawMini()
    })
  }
  $('fit').value = localStorage.getItem('dotstage.doom.fit') || 'fill'
  $('smooth').checked = localStorage.getItem('dotstage.doom.smooth') !== '0'

  function send() {
    drawMini()
    if (!ws || ws.readyState !== WebSocket.OPEN || inFlight >= IN_FLIGHT) return
    inFlight++
    const rgba = miniCtx.getImageData(0, 0, size.width, size.height).data
    const rgb = new Uint8Array(size.width * size.height * 3)
    for (let i = 0, j = 0; i < rgba.length; i += 4, j += 3) {
      rgb[j] = rgba[i]
      rgb[j + 1] = rgba[i + 1]
      rgb[j + 2] = rgba[i + 2]
    }
    ws.send(rgb)
  }

  // --- main loop: one Doom tic whenever the clock reaches the next one (35 a second) --------------
  let lastTic = -1, lastSend = 0
  function loop(frameTime) {
    requestAnimationFrame(loop)
    const ms = now(running) // paused: the clock stands still
    if (!running || !doom || base === null) return
    pollGamepads()
    const tic = Math.floor(((ms - base) * TICRATE) / 1000)
    if (tic === lastTic) return
    lastTic = tic
    try {
      doom.tickGame()
    } catch (e) { // "Quit game" in Doom's menu ends the program, as does a fatal error
      console.error(e)
      doom = null
      setRunning(false)
      pauseBtn.disabled = true
      $('loadinfo').textContent = t('Doom has stopped. Reload the page to play again.')
      $('loading').firstElementChild.hidden = true
      $('loading').hidden = false
      return
    }
    if (frameTime - lastSend >= 1000 / SEND_FPS - 2) {
      lastSend = frameTime
      send()
    }
  }
  requestAnimationFrame(loop)
})()
