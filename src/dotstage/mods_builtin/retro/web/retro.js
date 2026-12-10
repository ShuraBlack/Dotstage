// Dotstage Retro: the emulator runs here (NES: jsnes, Game Boy/Color: binjgb); every few frames the
// picture is scaled to the matrix size and sent to Dotstage over /api/ext/retro/stream.
// A ROM stays in the browser unless you add it to the library on the Pi. Each system only emulates one frame at a time into `pixels`;
// timing (fixed steps, draw on every animation frame), sound, input and streaming are shared.
;(() => {
  'use strict'
  for (const k of Object.keys(localStorage)) if (k.startsWith('pyxel.')) { const n = 'dotstage' + k.slice(5); if (localStorage.getItem(n) === null) localStorage.setItem(n, localStorage.getItem(k)); localStorage.removeItem(k) } // keys from before the rename
  const SEND_FPS = 30, IN_FLIGHT = 2 // frames sent but not yet confirmed by Dotstage

  // --- language: same choice as the Dotstage UI ----------------------------------------------
  const DE = {
    'Drop a ROM (.nes, .gb, .gbc, .gba) here or click to choose one': 'ROM (.nes, .gb, .gbc, .gba) hier ablegen oder klicken zum Auswählen',
    'The file stays in your browser; nothing is uploaded.': 'Die Datei bleibt im Browser, es wird nichts hochgeladen.',
    'On the matrix': 'Auf der Matrix',
    Pause: 'Pause', Resume: 'Weiter', Reset: 'Neustart', 'Other ROM': 'Andere ROM', Picture: 'Bild',
    'Fill (middle, sides cut)': 'Füllen (Mitte, Seiten abgeschnitten)', 'Whole picture': 'Ganzes Bild',
    'Smooth scaling': 'Weich skalieren', 'Game Boy colors': 'Game-Boy-Farben', Palette: 'Palette',
    'Arrows = D-pad · X = A · Y/Z = B · A/S = L/R · Enter = Start · Ctrl = Select · M = sound. Gamepads work too.':
      'Pfeiltasten = Steuerkreuz · X = A · Y/Z = B · A/S = L/R · Enter = Start · Strg = Select · M = Ton. Gamepads gehen auch.',
    Volume: 'Lautstärke', 'Sound on': 'Ton an', Muted: 'Stumm', 'Sound on / off': 'Ton an / aus',
    'Double-click: back to {v}': 'Doppelklick: zurück auf {v}',
    connecting: 'verbinde …', live: 'Matrix verbunden', offline: 'Matrix getrennt, neuer Versuch …',
    login: 'Bitte in Dotstage anmelden', 'Not a ROM this page can play': 'Keine ROM, die diese Seite abspielen kann',
    'Could not start the ROM: ': 'ROM lässt sich nicht starten: ',
    'Quick save': 'Schnell speichern', 'Quick load': 'Schnell laden',
    'Matrix look': 'Bild auf der Matrix', Brightness: 'Helligkeit', Contrast: 'Kontrast', 'Depth (gamma)': 'Tiefen (Gamma)',
    Saturation: 'Sättigung', Sharpen: 'Schärfen', 'LED preset': 'LED-optimiert', Neutral: 'Neutral',
    'Controller mode': 'Controller-Modus', 'Pause / resume': 'Pause / weiter', 'Leave controller mode': 'Controller-Modus verlassen',
    'This game has no save memory: use Quick save.': 'Dieses Spiel hat keinen Spielstand-Speicher: nutze „Schnell speichern“.',
    'Could not load the save game, autosave is off: ': 'Spielstand ließ sich nicht laden, automatisches Sichern ist aus: ',
    'Save game loaded from Dotstage.': 'Spielstand von Dotstage geladen.',
    'In-game saves are stored on Dotstage automatically.': 'Spielstände aus dem Spiel werden automatisch auf Dotstage gesichert.',
    'Game saved on Dotstage at ': 'Spielstand auf Dotstage gesichert um ',
    'Saving failed, trying again …': 'Sichern fehlgeschlagen, neuer Versuch …',
    'Quick save stored at ': 'Schnellspeicher gesichert um ', 'Quick save failed: ': 'Schnell speichern fehlgeschlagen: ',
    'No quick save for this game yet.': 'Für dieses Spiel gibt es noch keinen Schnellspeicher.',
    'Quick save loaded.': 'Schnellspeicher geladen.', 'Quick load failed: ': 'Schnell laden fehlgeschlagen: ',
    'The file stays in your browser unless you add it to the library.': 'Die Datei bleibt im Browser, außer du nimmst sie in die Bibliothek auf.',
    Library: 'Bibliothek', 'Upload ROMs': 'ROMs hochladen', Save: 'Speichern', 'Not now': 'Nicht jetzt',
    'Your games, kept on Dotstage: open them from any device. Upload ROMs or open one and keep it.':
      'Deine Spiele, auf Dotstage gespeichert: von jedem Gerät aus starten. ROMs hochladen oder eine öffnen und behalten.',
    'Keep "{name}" in the library on Dotstage?': '„{name}“ in der Bibliothek auf Dotstage speichern?',
    'Saved in the library.': 'In der Bibliothek gespeichert.', 'Could not save: ': 'Speichern fehlgeschlagen: ',
    'Could not load: ': 'Laden fehlgeschlagen: ', Play: 'Spielen', Rename: 'Umbenennen', Delete: 'Löschen',
    'New name': 'Neuer Name', 'Remove "{name}" from the library?': '„{name}“ aus der Bibliothek löschen?',
    'Delete its save games too? (Cancel keeps them for later.)': 'Auch die Spielstände löschen? (Abbrechen behält sie für später.)',
    'Save game': 'Spielstand', 'Quick save state': 'Schnellspeicher', 'never played': 'noch nie gespielt', 'played ': 'gespielt ',
    '1 game': '1 Spiel', '{n} games': '{n} Spiele', '{name}: not a ROM this page can play': '{name}: keine ROM, die diese Seite abspielen kann',
  }
  const saved = localStorage.getItem('dotstage.lang')
  const lang = saved || ((navigator.languages || [navigator.language]).some((l) => l?.startsWith('de')) ? 'de' : 'en')
  const t = (s, params) => Object.entries(params || {}).reduce((out, [k, v]) => out.replaceAll(`{${k}}`, v), (lang === 'de' && DE[s]) || s)
  document.documentElement.lang = lang
  for (const el of document.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t)
  for (const el of document.querySelectorAll('[data-title]')) el.title = el.ariaLabel = t(el.dataset.title)

  // --- elements ------------------------------------------------------------------------------
  const $ = (id) => document.getElementById(id)
  const status = $('status'), drop = $('drop'), mini = $('mini'), pauseBtn = $('pause'), resetBtn = $('reset')
  const miniCtx = mini.getContext('2d', { willReadFrequently: true })
  let size = { width: 64, height: 64 }

  function setStatus(key, cls, html) {
    status.className = `chip ${cls || ''}`
    status.innerHTML = html || t(key)
  }

  // --- screen + sound (shared) -----------------------------------------------------------------
  const screen = document.createElement('canvas')
  $('nes').append(screen)
  const screenCtx = screen.getContext('2d')
  let image = null
  function resizeScreen(w, h) {
    screen.width = w
    screen.height = h
    $('nes').parentElement.style.aspectRatio = `${w} / ${h}`
    image = screenCtx.createImageData(w, h)
    return image
  }

  // ring buffer between the emulator and the audio callback; empty -> silence, never extra frames
  const RING = 16384, ringL = new Float32Array(RING), ringR = new Float32Array(RING)
  let write = 0, read = 0, audio = null
  function pushSample(l, r) {
    ringL[write] = l
    ringR[write] = r
    write = (write + 1) % RING
    if (write === read) read = (read + 1) % RING // full: drop the oldest sample
  }
  function startAudio() {
    if (audio) return audio.resume()
    audio = new (window.AudioContext || window.webkitAudioContext)()
    const node = audio.createScriptProcessor(1024, 0, 2)
    node.onaudioprocess = (e) => {
      const l = e.outputBuffer.getChannelData(0), r = e.outputBuffer.getChannelData(1)
      for (let i = 0; i < l.length; i++) {
        if (read === write) { l[i] = r[i] = 0; continue }
        l[i] = ringL[read]
        r[i] = ringR[read]
        read = (read + 1) % RING
      }
    }
    gain = audio.createGain()
    node.connect(gain).connect(audio.destination)
    showSound()
  }

  // --- volume and mute (kept per browser) ----------------------------------------------------------
  let gain = null
  let volume = Number(localStorage.getItem('dotstage.retro.volume') ?? 80)
  let muted = localStorage.getItem('dotstage.retro.muted') === '1'
  function showSound() {
    const level = muted ? 0 : (volume / 100) ** 2 // squared: the slider feels even to the ear
    if (gain) gain.gain.value = level
    sys?.volume?.(level) // mGBA plays its own sound
    const icon = muted || !volume ? '🔇' : '🔊'
    $('mute').textContent = `${icon} ${t(muted ? 'Muted' : 'Sound on')}`
    $('mute').setAttribute('aria-pressed', String(muted))
    $('mute').classList.toggle('off', muted)
    for (const b of document.querySelectorAll('.mutebtn')) b.textContent = icon
    $('volume').value = volume
    paintSlider($('volume'), `${volume} %`)
    localStorage.setItem('dotstage.retro.volume', volume)
    localStorage.setItem('dotstage.retro.muted', muted ? '1' : '0')
  }
  $('mute').addEventListener('click', () => { muted = !muted; showSound() })
  $('volume').addEventListener('input', (e) => { volume = Number(e.target.value); muted = false; showSound() })
  document.addEventListener('keydown', (e) => {
    if (e.code === 'KeyM' && !e.repeat && !e.target.closest?.('input, select, textarea')) $('mute').click()
  })

  // sliders: the filled part of the bar and the value next to the name; amber = changed
  function paintSlider(el, text, changed = false) {
    el.style.setProperty('--p', `${((el.value - el.min) * 100) / (el.max - el.min)}%`)
    const out = el.parentElement.querySelector('output')
    out.textContent = text
    out.classList.toggle('changed', changed)
  }

  // --- systems ---------------------------------------------------------------------------------
  // create(romBytes) -> { fps, visible: {x, y, w, h}, frame(), reset(), press(player, name, on) }
  const BUTTONS = ['A', 'B', 'SELECT', 'START', 'UP', 'DOWN', 'LEFT', 'RIGHT']

  function createNES(bytes) {
    const img = resizeScreen(256, 240)
    const pixels = new Uint32Array(img.data.buffer)
    const nes = new jsnes.NES({
      onFrame: (buf) => { for (let i = 0; i < buf.length; i++) pixels[i] = 0xff000000 | buf[i] }, // BGR -> ABGR
      onAudioSample: pushSample,
      sampleRate: audio.sampleRate,
    })
    let rom = ''
    for (let i = 0; i < bytes.length; i += 0x8000) rom += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000))
    nes.loadROM(rom)
    return {
      fps: 60.0988,
      visible: { x: 0, y: 8, w: 256, h: 224 }, // rows 0-7 and 232-239 are usually garbage (overscan)
      frame: () => nes.frame(),
      reset: () => nes.reloadROM(),
      press(player, name, on) {
        const button = jsnes.Controller[`BUTTON_${name}`] // undefined for L/R: a NES has none
        if (button !== undefined) nes[on ? 'buttonDown' : 'buttonUp'](player, button)
      },
      battery: nes.rom.batteryRam ? { // battery-backed cartridge RAM at $6000-$7FFF
        get: () => Uint8Array.from(nes.cpu.mem.slice(0x6000, 0x8000)),
        set: (b) => { if (b.length === 0x2000) for (let i = 0; i < 0x2000; i++) nes.cpu.mem[0x6000 + i] = b[i] },
      } : null,
      saveState: () => new TextEncoder().encode(JSON.stringify(nes.toJSON())),
      loadState: (b) => nes.fromJSON(JSON.parse(new TextDecoder().decode(b))),
    }
  }

  // binjgb (WebAssembly), loaded on first use. API as in its own docs/simple.js demo.
  const GB_TICKS_PER_FRAME = 70224, GB_AUDIO_FRAMES = 2048
  const EVENT_NEW_FRAME = 1, EVENT_AUDIO_BUFFER_FULL = 2, EVENT_UNTIL_TICKS = 4
  const GB_PALETTES = 84
  let binjgb = null, gbPalette = Number(localStorage.getItem('dotstage.retro.palette') ?? 79)
  async function createGB(bytes) {
    const m = (binjgb ??= await Binjgb())
    const img = resizeScreen(160, 144)
    const romSize = (bytes.length + 0x7fff) & ~0x7fff // binjgb wants a multiple of 32 KB
    const romPtr = m._malloc(romSize)
    let joypad = 0
    function boot() { // binjgb has no reset call: a fresh emulator on the same ROM
      new Uint8Array(m.HEAP8.buffer, romPtr, romSize).fill(0).set(bytes)
      const emu = m._emulator_new_simple(romPtr, romSize, audio.sampleRate, GB_AUDIO_FRAMES, 2) // 2: GBC colors like Gambatte
      if (!emu) return emu
      m._emulator_set_builtin_palette(emu, gbPalette)
      // without this callback the emulator never reads the set_joyp_* buttons (its demo hides it in rewind)
      if (joypad) m._joypad_delete(joypad)
      joypad = m._joypad_new()
      m._emulator_set_default_joypad_callback(emu, joypad)
      return emu
    }
    let e = boot()
    if (!e) {
      m._free(romPtr)
      throw new Error('invalid ROM')
    }
    const view = (ptr, n) => new Uint8Array(m.HEAP8.buffer, ptr, n) // re-created: wasm memory may grow
    function withFileData(fd, cb) { // as in binjgb's demo
      const result = cb(fd, view(m._get_file_data_ptr(fd), m._get_file_data_size(fd)))
      m._file_data_delete(fd)
      m._free(fd)
      return result
    }
    const setters = {
      A: m._set_joyp_A, B: m._set_joyp_B, SELECT: m._set_joyp_select, START: m._set_joyp_start,
      UP: m._set_joyp_up, DOWN: m._set_joyp_down, LEFT: m._set_joyp_left, RIGHT: m._set_joyp_right,
    }
    return {
      fps: 59.7275,
      visible: { x: 0, y: 0, w: 160, h: 144 },
      frame() {
        const until = m._emulator_get_ticks_f64(e) + GB_TICKS_PER_FRAME
        for (;;) {
          const event = m._emulator_run_until_f64(e, until)
          if (event & EVENT_NEW_FRAME) img.data.set(view(m._get_frame_buffer_ptr(e), m._get_frame_buffer_size(e)))
          if (event & EVENT_AUDIO_BUFFER_FULL) {
            const buf = view(m._get_audio_buffer_ptr(e), GB_AUDIO_FRAMES * 2)
            for (let i = 0; i < GB_AUDIO_FRAMES; i++) pushSample(buf[2 * i] / 255, buf[2 * i + 1] / 255)
          }
          if (event & EVENT_UNTIL_TICKS) break
        }
      },
      reset() {
        m._emulator_delete(e)
        e = boot()
      },
      press: (player, name, on) => player === 1 && setters[name]?.(e, on ? 1 : 0), // no L/R on a Game Boy
      palette(idx) { m._emulator_set_builtin_palette(e, idx) },
      battery: { // cartridge RAM; empty for games without it
        get: () => withFileData(m._ext_ram_file_data_new(e), (fd, buf) => { m._emulator_write_ext_ram(e, fd); return buf.slice() }),
        set: (b) => withFileData(m._ext_ram_file_data_new(e), (fd, buf) => {
          if (buf.length === b.length) { buf.set(b); m._emulator_read_ext_ram(e, fd) }
        }),
      },
      saveState: () => withFileData(m._state_file_data_new(e), (fd, buf) => { m._emulator_write_state(e, fd); return buf.slice() }),
      loadState: (b) => withFileData(m._state_file_data_new(e), (fd, buf) => {
        if (buf.length !== b.length) throw new Error('snapshot does not fit this game')
        buf.set(b)
        m._emulator_read_state(e, fd)
      }),
    }
  }
  // mGBA (WebAssembly, single-threaded build: runs on plain http), loaded on first use. Unlike the two
  // above it runs its own loop and draws into its own WebGL canvas (`canvas`); Retro copies that.
  let mgba = null
  async function createGBA(bytes, id) {
    if (!mgba) {
      const canvas = document.createElement('canvas')
      const getContext = canvas.getContext.bind(canvas)
      // keep the last picture readable for the matrix copy (WebGL clears it after every paint)
      canvas.getContext = (type, attrs) => getContext(type, { ...attrs, preserveDrawingBuffer: true })
      $('nes').append(canvas)
      mgba = await mGBA({ canvas })
      // in memory only, not FSInit (IndexedDB): saves and snapshots go to the Pi
      for (const dir of ['data', 'data/games', 'data/saves', 'data/states', 'data/cheats', 'data/patches', 'data/screenshots', 'autosave']) {
        mgba.FS.mkdir(`/${dir}`)
      }
      const setting = mgba.cwrap('setIntegerCoreSetting', null, ['string', 'number'])
      setting('autoSaveStateEnable', 0) // saves and snapshots live on the Pi, not in this browser
      setting('restoreAutoSaveStateOnLoad', 0)
      mgba.toggleInput(false) // Retro reads keyboard, pads and touch itself
    }
    const m = mgba, rom = `/data/games/${id}.gba`, save = `/data/saves/${id}.sav`, state = `/data/states/${id}.ss1`
    m.FS.writeFile(rom, bytes)
    if (m.FS.analyzePath(save).exists) m.FS.unlink(save) // the save game comes from the Pi
    if (!m.loadGame(rom)) throw new Error('invalid ROM')
    let volume = 1
    return {
      canvas: m.canvas,
      visible: { x: 0, y: 0, w: 240, h: 160 },
      reset: () => m.quickReload(),
      press: (player, name, on) => player === 1 && m[on ? 'buttonPress' : 'buttonUnpress'](name),
      run: (on) => (on ? m.resumeGame() : m.pauseGame()),
      volume(v) {
        volume = v
        m.setVolume(v)
      },
      stop() {
        m.quitGame()
        m.FS.unlink(rom) // up to 32 MB each
      },
      battery: {
        lazy: true, // the save file only appears once the game saves for the first time
        get: () => m.getSave() ?? new Uint8Array(0),
        set(b) { // the core reads the save while loading the game, so load it again
          m.FS.writeFile(save, b)
          m.loadGame(rom)
          m.setVolume(volume)
        },
      },
      saveState() {
        if (!m.saveState(1)) throw new Error('snapshot failed')
        return m.FS.readFile(state)
      },
      loadState(b) {
        m.FS.writeFile(state, b)
        if (!m.loadState(1)) throw new Error('snapshot does not fit this game')
      },
    }
  }

  // --- save games: stored on the Pi per ROM, so they work on every device ----------------------
  let romId = '', lastBattery = null, batteryReady = false
  function hashRom(bytes) { // FNV-1a + length: an id for the ROM, not a security hash
    let h = 0x811c9dc5
    for (let i = 0; i < bytes.length; i++) h = Math.imul(h ^ bytes[i], 0x01000193) >>> 0
    return h.toString(16).padStart(8, '0') + bytes.length.toString(16).padStart(8, '0')
  }
  const saveUrl = (kind) => `/api/ext/retro/saves/${romId}/${kind}`
  async function fetchSave(kind) { // null = nothing saved yet; other failures throw
    const r = await fetch(saveUrl(kind), { cache: 'no-store' })
    if (r.status === 404) return null
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    return new Uint8Array(await r.arrayBuffer())
  }
  async function storeSave(kind, bytes, keepalive = false) {
    const r = await fetch(saveUrl(kind), { method: 'PUT', body: bytes, keepalive })
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
  }
  const saveInfo = (text) => { $('saveinfo').textContent = text }
  const clock = () => new Date().toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' })
  const same = (a, b) => !!a && !!b && a.length === b.length && a.every((v, i) => v === b[i])

  async function restoreBattery() {
    batteryReady = false
    lastBattery = null
    if (!sys.battery || (!sys.battery.lazy && !sys.battery.get().length)) return saveInfo(t('This game has no save memory: use Quick save.'))
    try {
      lastBattery = await fetchSave('battery')
    } catch (e) {
      // never autosave over a save game we could not read
      return saveInfo(t('Could not load the save game, autosave is off: ') + e.message)
    }
    if (lastBattery) sys.battery.set(lastBattery)
    batteryReady = true
    saveInfo(t(lastBattery ? 'Save game loaded from Dotstage.' : 'In-game saves are stored on Dotstage automatically.'))
  }

  async function syncBattery(keepalive = false) {
    if (!sys?.battery || !batteryReady) return
    const now = sys.battery.get()
    if (!now.length || same(now, lastBattery)) return
    const previous = lastBattery
    lastBattery = now
    try {
      await storeSave('battery', now, keepalive && now.length <= 65536)
      saveInfo(t('Game saved on Dotstage at ') + clock())
    } catch {
      lastBattery = previous // try again next round
      saveInfo(t('Saving failed, trying again …'))
    }
  }
  setInterval(syncBattery, 3000)
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState !== 'hidden') return
    stopMatrix() // no frames while hidden: don't leave a still picture on the matrix
    syncBattery(true)
  })

  $('qsave').addEventListener('click', async () => {
    try {
      await storeSave('state', sys.saveState())
      saveInfo(t('Quick save stored at ') + clock())
    } catch (e) {
      saveInfo(t('Quick save failed: ') + e.message)
    }
  })
  $('qload').addEventListener('click', async () => {
    try {
      const state = await fetchSave('state')
      if (!state) return saveInfo(t('No quick save for this game yet.'))
      sys.loadState(state)
      saveInfo(t('Quick save loaded.'))
    } catch (e) {
      saveInfo(t('Quick load failed: ') + e.message)
    }
  })

  // --- loading ---------------------------------------------------------------------------------
  let sys = null, running = false
  function setRunning(on) {
    running = on
    sys?.run?.(on)
    if (!on) stopMatrix() // back to the playlist right away
    on ? startAudio() : audio?.suspend() // paused: no frames, so the matrix goes back to the playlist
    pauseBtn.textContent = t(on ? 'Pause' : 'Resume')
  }

  const isNESRom = (b) => b[0] === 0x4e && b[1] === 0x45 && b[2] === 0x53 && b[3] === 0x1a
  const isGBRom = (b) => b.length >= 0x150 && b[0x104] === 0xce && b[0x105] === 0xed // Nintendo logo
  const isGBARom = (b) => b.length >= 0xc0 && b[4] === 0x24 && b[5] === 0xff && b[0xb2] === 0x96 // logo + fixed byte
  const isRom = (b) => isNESRom(b) || isGBRom(b) || isGBARom(b)
  const titleOf = (file) => file.name.replace(/\.(nes|gbc?|gba)$/i, '')

  async function loadFile(file) { // from this device: afterwards offer to keep it in the library
    if (!file) return
    startAudio() // inside the click/drop: browsers only allow sound after a user action
    const bytes = new Uint8Array(await file.arrayBuffer())
    if (await loadBytes(bytes)) offerLibrary(bytes, titleOf(file))
  }

  async function loadBytes(bytes) {
    if (!isRom(bytes)) return alert(t('Not a ROM this page can play'))
    startAudio()
    await syncBattery() // the game we leave
    await storeCover()
    setRunning(false)
    sys?.stop?.()
    const id = hashRom(bytes)
    try {
      sys = isGBARom(bytes) ? await createGBA(bytes, id) : isNESRom(bytes) ? createNES(bytes) : await createGB(bytes)
    } catch (e) {
      sys = null
      return alert(t('Could not start the ROM: ') + e.message)
    }
    romId = id
    if (sys.canvas) resizeScreen(sys.visible.w, sys.visible.h) // only for the stage's shape
    screen.hidden = !!sys.canvas
    if (mgba) mgba.canvas.hidden = !sys.canvas
    document.body.classList.toggle('gba', !!sys.canvas) // L/R on the touch pad
    libAsk.hidden = true
    playedSince = Date.now()
    renderLibrary()
    await restoreBattery()
    $('gbcolors').hidden = !sys.palette
    drop.hidden = true
    pauseBtn.disabled = resetBtn.disabled = $('qsave').disabled = $('qload').disabled = false
    owed = 0
    setRunning(true)
    showSound()
    return true
  }

  // --- library: your ROMs kept on the Pi, sent back to any browser to play -----------------------
  const LIB = '/api/ext/retro/library'
  const libGrid = $('library'), libAsk = $('libask')
  let library = [], playedSince = 0, offered = null
  async function loadLibrary() {
    const r = await fetch(LIB, { cache: 'no-store' })
    if (!r.ok) return
    library = await r.json()
    renderLibrary()
  }
  const inLibrary = (id) => library.some((g) => g.id === id)
  async function keep(bytes, name) {
    const r = await fetch(`${LIB}/${hashRom(bytes)}?name=${encodeURIComponent(name)}`, { method: 'PUT', body: bytes })
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`)
  }
  function offerLibrary(bytes, name) {
    if (inLibrary(romId)) return
    offered = { bytes, name }
    $('libasktext').textContent = t('Keep "{name}" in the library on Dotstage?', { name })
    libAsk.hidden = false
  }
  $('libyes').addEventListener('click', async () => {
    libAsk.hidden = true
    try {
      await keep(offered.bytes, offered.name)
      saveInfo(t('Saved in the library.'))
      await loadLibrary()
    } catch (e) {
      saveInfo(t('Could not save: ') + e.message)
    }
  })
  $('libno').addEventListener('click', () => { libAsk.hidden = true })
  $('libadd').addEventListener('change', async (e) => {
    for (const file of e.target.files) {
      const bytes = new Uint8Array(await file.arrayBuffer())
      if (!isRom(bytes)) {
        alert(t('{name}: not a ROM this page can play', { name: file.name }))
        continue
      }
      try {
        await keep(bytes, titleOf(file))
      } catch (err) {
        alert(`${file.name}: ${t('Could not save: ')}${err.message}`)
      }
    }
    e.target.value = ''
    loadLibrary()
  })

  // a small picture of the game for its library card, taken after a while of playing
  async function storeCover(keepalive = false) {
    if (!sys || !inLibrary(romId) || Date.now() - playedSince < 15000) return
    const c = document.createElement('canvas')
    const src = sys.canvas || screen
    c.width = Math.min(160, src.width)
    c.height = Math.round((src.height * c.width) / src.width)
    c.getContext('2d').drawImage(src, 0, 0, c.width, c.height)
    const png = await new Promise((done) => c.toBlob(done, 'image/png'))
    if (png) await fetch(`${LIB}/${romId}/cover`, { method: 'PUT', body: png, keepalive }).catch(() => {})
  }
  setInterval(() => running && storeCover(), 60000)
  document.addEventListener('visibilitychange', () => document.visibilityState === 'hidden' && storeCover(true))

  async function play(game) {
    startAudio() // still inside the click
    const r = await fetch(`${LIB}/${game.id}/rom`, { cache: 'no-store' })
    if (!r.ok) return alert(t('Could not load: ') + `HTTP ${r.status}`)
    if (await loadBytes(new Uint8Array(await r.arrayBuffer()))) {
      window.scrollTo({ top: 0, behavior: 'smooth' })
      loadLibrary()
    }
  }
  async function rename(game) {
    const name = prompt(t('New name'), game.name)
    if (!name?.trim()) return
    await fetch(`${LIB}/${game.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }) })
    loadLibrary()
  }
  async function remove(game) {
    if (!confirm(t('Remove "{name}" from the library?', { name: game.name }))) return
    const saves = game.saves.length > 0 && confirm(t('Delete its save games too? (Cancel keeps them for later.)'))
    await fetch(`${LIB}/${game.id}?saves=${saves}`, { method: 'DELETE' })
    loadLibrary()
  }

  const SYSTEMS = { nes: 'NES', gb: 'GB', gbc: 'GBC', gba: 'GBA' }
  const when = (s) => new Date(s * 1000).toLocaleString(lang, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
  function el(tag, cls, text) {
    const e = document.createElement(tag)
    if (cls) e.className = cls
    if (text != null) e.textContent = text
    return e
  }
  function renderLibrary() { // DOM nodes and textContent only: names are your own text
    $('libcount').textContent = library.length ? t(library.length === 1 ? '1 game' : '{n} games', { n: library.length }) : ''
    $('libempty').hidden = library.length > 0
    libGrid.replaceChildren(...library.map((game) => {
      const card = el('article', game.id === romId ? 'game current' : 'game')
      const cover = el('button', 'cover')
      cover.title = t('Play')
      if (game.cover) {
        const img = el('img')
        img.src = `${LIB}/${game.id}/cover?v=${game.played}`
        img.alt = ''
        cover.append(img)
      } else {
        cover.append(el('span', 'sys', SYSTEMS[game.system]))
      }
      cover.addEventListener('click', () => play(game))
      const meta = el('div', 'meta')
      const title = el('strong', 'name', game.name)
      title.title = game.name
      meta.append(title, el('span', 'chip', SYSTEMS[game.system]),
        el('small', '', game.played ? t('played ') + when(game.played) : t('never played')))
      // always there (empty if none), so every card has the same height
      meta.append(el('small', 'saves', game.saves.map((k) => t(k === 'battery' ? 'Save game' : 'Quick save state')).join(' · ')))
      const acts = el('div', 'acts')
      for (const [label, icon, fn] of [[t('Rename'), '✎', rename], [t('Delete'), '🗑', remove]]) {
        const b = el('button', 'btn icon', icon)
        b.title = b.ariaLabel = label
        b.addEventListener('click', () => fn(game))
        acts.append(b)
      }
      card.append(cover, meta, acts)
      return card
    }))
  }
  loadLibrary()

  for (const input of [$('file'), $('file2')]) input.addEventListener('change', (e) => loadFile(e.target.files[0]))
  drop.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('over') })
  drop.addEventListener('dragleave', () => drop.classList.remove('over'))
  drop.addEventListener('drop', (e) => { e.preventDefault(); drop.classList.remove('over'); loadFile(e.dataTransfer.files[0]) })
  pauseBtn.addEventListener('click', () => setRunning(!running))
  resetBtn.addEventListener('click', () => {
    sys?.reset()
    if (lastBattery) sys.battery?.set(lastBattery) // like a power cycle: the cartridge keeps its saves
  })
  $('palette').addEventListener('click', () => {
    gbPalette = (gbPalette + 1) % GB_PALETTES
    localStorage.setItem('dotstage.retro.palette', gbPalette)
    sys?.palette?.(gbPalette)
  })

  // --- input -------------------------------------------------------------------------------------
  const press = (player, name, on) => sys?.press(player, name, on)

  const KEYS = {
    ArrowUp: 'UP', ArrowDown: 'DOWN', ArrowLeft: 'LEFT', ArrowRight: 'RIGHT', KeyX: 'A', KeyZ: 'B', KeyY: 'B',
    KeyA: 'L', KeyS: 'R', // GBA shoulder buttons
    Enter: 'START', NumpadEnter: 'START', ControlLeft: 'SELECT', ControlRight: 'SELECT',
  }
  for (const type of ['keydown', 'keyup']) {
    document.addEventListener(type, (e) => {
      const name = KEYS[e.code]
      if (!name || e.target.closest?.('select, input')) return
      e.preventDefault() // arrows would scroll the page
      if (!e.repeat) press(1, name, type === 'keydown')
    })
  }

  const buzz = () => navigator.vibrate?.(8) // a short tick where the phone supports it (Android)
  for (const btn of document.querySelectorAll('#pad [data-b]:not(.dpad *)')) {
    const set = (on) => (e) => {
      e.preventDefault()
      if (on) buzz()
      btn.classList.toggle('on', on)
      press(1, btn.dataset.b, on)
    }
    btn.addEventListener('pointerdown', set(true))
    for (const ev of ['pointerup', 'pointercancel', 'pointerleave']) btn.addEventListener(ev, set(false))
  }

  // the D-pad reads where the thumb is, so it can slide between directions and press diagonals
  const dpad = document.querySelector('.dpad')
  const dirs = { UP: false, DOWN: false, LEFT: false, RIGHT: false }
  function setDirs(next) {
    for (const k of Object.keys(dirs)) {
      const on = !!next[k]
      if (on === dirs[k]) continue
      dirs[k] = on
      if (on) buzz()
      dpad.querySelector(`[data-b="${k}"]`).classList.toggle('on', on)
      press(1, k, on)
    }
  }
  function thumb(e) {
    const r = dpad.getBoundingClientRect()
    const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5
    // middle: nothing; only 35-55° off an axis (the empty corners) is a diagonal, so a thumb low on ▶
    // stays ▶ and does not also press ▼ (ducking in many games)
    const ax = Math.abs(x), ay = Math.abs(y), dead = 0.1
    return { LEFT: x < -dead && ax > ay * 0.7, RIGHT: x > dead && ax > ay * 0.7,
             UP: y < -dead && ay > ax * 0.7, DOWN: y > dead && ay > ax * 0.7 }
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

  // gamepads with the standard layout (Xbox, PlayStation, Switch Pro …). Right/top face button = A,
  // bottom/left = B, LB/RB = L/R; a second pad is player 2.
  const PAD = { 0: 'B', 2: 'B', 1: 'A', 3: 'A', 4: 'L', 5: 'R', 8: 'SELECT', 9: 'START', 12: 'UP', 13: 'DOWN', 14: 'LEFT', 15: 'RIGHT' }
  const held = new Map()
  function pollGamepads() {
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

  // --- stream to the matrix ----------------------------------------------------------------------
  let ws = null, inFlight = 0
  function connect() {
    setStatus('connecting')
    inFlight = 0
    ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ext/retro/stream`)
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
      if (e.code === 4401 || e.code === 403 || e.code === 1008) {
        return setStatus('login', 'err', `<a href="/">${t('login')}</a>`)
      }
      setStatus('offline', 'err')
      setTimeout(connect, 2000)
    }
  }
  connect()
  function stopMatrix() {
    if (ws?.readyState === WebSocket.OPEN) ws.send('stop')
  }

  function drawMini() {
    const { width: w, height: h } = size
    const v = sys.visible, src = sys.canvas || screen
    miniCtx.imageSmoothingEnabled = $('smooth').checked
    miniCtx.imageSmoothingQuality = 'high'
    miniCtx.fillStyle = '#000'
    miniCtx.fillRect(0, 0, w, h)
    const zoom = look.zoom / 100 // > 100 %: a smaller part of the game, bigger on the matrix
    if ($('fit').value === 'fit') {
      const k = Math.min(w / v.w, h / v.h) * zoom
      const dw = Math.round(v.w * k), dh = Math.round(v.h * k)
      miniCtx.drawImage(src, v.x, v.y, v.w, v.h, (w - dw) >> 1, (h - dh) >> 1, dw, dh)
    } else {
      // crop the middle to the matrix aspect ratio
      let sw = v.w, sh = v.h
      if (w / h > v.w / v.h) sh = v.w * h / w
      else sw = v.h * w / h
      sw /= zoom
      sh /= zoom
      miniCtx.drawImage(src, v.x + (v.w - sw) / 2, v.y + (v.h - sh) / 2, sw, sh, 0, 0, w, h)
    }
  }

  // --- look on the matrix: LEDs have no gamma curve, so bright games turn into a glaring blob ------
  const LOOK_NEUTRAL = { zoom: 100, bright: 100, contrast: 100, gamma: 100, sat: 100, sharp: 0 }
  const LOOK_LED = { bright: 90, contrast: 115, gamma: 180, sat: 130, sharp: 60 }
  let look = { ...LOOK_NEUTRAL }
  try { Object.assign(look, JSON.parse(localStorage.getItem('dotstage.retro.look'))) } catch { /* keep neutral */ }
  const lut = new Uint8ClampedArray(256) // gamma, contrast and brightness in one table
  const clamp = (v) => (v < 0 ? 0 : v > 255 ? 255 : Math.round(v))

  function applyLook(d, w, h) {
    const a = look.sharp / 100, s = look.sat / 100
    if (a) { // unsharp mask against the 4 neighbours: thin lines survive the downscaling
      const src = d.slice(), row = w * 4
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          const i = (y * w + x) * 4
          const l = x ? i - 4 : i, r = x < w - 1 ? i + 4 : i, u = y ? i - row : i, b = y < h - 1 ? i + row : i
          for (let c = 0; c < 3; c++) {
            d[i + c] = src[i + c] * (1 + 4 * a) - a * (src[l + c] + src[r + c] + src[u + c] + src[b + c])
          }
        }
      }
    }
    for (let i = 0; i < d.length; i += 4) {
      let r = d[i], g = d[i + 1], b = d[i + 2]
      if (s !== 1) {
        const y = 0.299 * r + 0.587 * g + 0.114 * b
        r = clamp(y + (r - y) * s)
        g = clamp(y + (g - y) * s)
        b = clamp(y + (b - y) * s)
      }
      d[i] = lut[r]
      d[i + 1] = lut[g]
      d[i + 2] = lut[b]
    }
  }

  function renderMini() { // the preview shows exactly what the matrix gets
    drawMini()
    const img = miniCtx.getImageData(0, 0, size.width, size.height)
    applyLook(img.data, size.width, size.height)
    miniCtx.putImageData(img, 0, 0)
    return img.data
  }

  const sliders = document.querySelectorAll('[data-look]')
  function showLook() {
    const g = look.gamma / 100, c = look.contrast / 100, k = look.bright / 100
    for (let i = 0; i < 256; i++) lut[i] = (((i / 255) ** g - 0.5) * c + 0.5) * k * 255
    for (const el of sliders) {
      const key = el.dataset.look, v = (el.value = look[key])
      paintSlider(el, key === 'gamma' ? (v / 100).toFixed(1) : `${v} %`, v !== LOOK_NEUTRAL[key])
    }
    localStorage.setItem('dotstage.retro.look', JSON.stringify(look))
    if (sys) renderMini() // also while paused
  }
  for (const el of sliders) {
    el.addEventListener('input', () => { look[el.dataset.look] = Number(el.value); showLook() })
    const neutral = LOOK_NEUTRAL[el.dataset.look]
    el.parentElement.title = t('Double-click: back to {v}', { v: el.dataset.look === 'gamma' ? (neutral / 100).toFixed(1) : `${neutral} %` })
    el.addEventListener('dblclick', () => { look[el.dataset.look] = neutral; showLook() })
  }
  for (const btn of document.querySelectorAll('[data-preset]')) {
    btn.addEventListener('click', () => { Object.assign(look, btn.dataset.preset === 'led' ? LOOK_LED : LOOK_NEUTRAL); showLook() })
  }
  for (const id of ['fit', 'smooth']) $(id).addEventListener('change', () => sys && renderMini())
  showLook()
  showSound()

  function send() {
    const rgba = renderMini()
    if (!ws || ws.readyState !== WebSocket.OPEN || inFlight >= IN_FLIGHT) return
    inFlight++
    const rgb = new Uint8Array(size.width * size.height * 3)
    for (let i = 0, j = 0; i < rgba.length; i += 4, j += 3) {
      rgb[j] = rgba[i]
      rgb[j + 1] = rgba[i + 1]
      rgb[j + 2] = rgba[i + 2]
    }
    ws.send(rgb)
  }

  // --- main loop: fixed-rate emulation steps, draw every animation frame -----------------------
  let previous = 0, owed = 0, lastSend = 0
  function loop(now) {
    requestAnimationFrame(loop)
    const elapsed = previous ? Math.min(now - previous, 100) : 0 // after a background tab: no fast-forward
    previous = now
    if (!running || !sys) return
    pollGamepads()
    if (sys.canvas) { // mGBA runs and draws on its own: only pass its picture on
      if (now - lastSend >= 1000 / SEND_FPS - 2) {
        lastSend = now
        send()
      }
      return
    }
    owed += elapsed * sys.fps / 1000
    let frames = 0
    while (owed >= 1 && frames < 4) {
      try {
        sys.frame()
      } catch (e) {
        console.error(e)
        setRunning(false)
        return
      }
      owed -= 1
      frames++
    }
    owed = Math.min(owed, 2) // a device too slow for full speed runs slower instead of falling behind
    if (!frames) return
    screenCtx.putImageData(image, 0, 0)
    if (now - lastSend >= 1000 / SEND_FPS - 2) {
      lastSend = now
      send()
    }
  }
  requestAnimationFrame(loop)
})()
