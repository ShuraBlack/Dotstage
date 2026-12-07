// Dotstage Live · Draw: a pixel board at matrix size. Every change goes to the matrix; erased pixels are
// transparent (black on the matrix), so a saved PNG can sit on top of other things in a scene.
;(() => {
  'use strict'
  const { t } = Live
  Live.translate({
    Draw: 'Malen', Pen: 'Stift', Eraser: 'Radierer', Fill: 'Füllen', 'Pen size': 'Stiftgröße', Color: 'Farbe',
    Undo: 'Rückgängig', Clear: 'Leeren', 'Save as image': 'Als Bild speichern',
    'Shown on the matrix while this page is open. Saved drawings are under Assets → Images, ready for your scenes. Ctrl+Z undoes.':
      'Auf der Matrix zu sehen, solange diese Seite offen ist. Gespeicherte Bilder liegen unter Assets → Bilder, bereit für deine Szenen. Strg+Z macht rückgängig.',
    'Saved as ': 'Gespeichert als ', 'Saving failed: ': 'Speichern fehlgeschlagen: ',
  })

  const $ = (id) => document.getElementById(id)
  const board = $('board'), wrap = $('wrap'), ctx = board.getContext('2d', { willReadFrequently: true })
  const PALETTE = ['#ffffff', '#8a8f98', '#ff3b30', '#ff8a00', '#ffb224', '#ffe600',
                   '#3ee58e', '#00b894', '#00d5ff', '#2f6bff', '#a259ff', '#ff4fa3']
  const ERASE = [0, 0, 0, 0]
  let w = 0, h = 0, px = new ImageData(1, 1), tool = 'pen', size = 1, color = [255, 178, 36, 255]
  const undo = []

  // --- the picture: px is the truth, the canvas shows it ---------------------------------------
  let dirty = true, lastSend = 0
  function show() {
    ctx.putImageData(px, 0, 0)
    dirty = true
  }
  function resize(nw, nh) { // keeps what fits when the matrix size differs from the first guess
    if (nw === w && nh === h) return
    const old = px
    w = nw
    h = nh
    px = new ImageData(w, h)
    for (let y = 0; y < Math.min(h, old.height); y++) {
      px.data.set(old.data.subarray(y * old.width * 4, (y * old.width + Math.min(w, old.width)) * 4), y * w * 4)
    }
    undo.length = 0
    Live.sizeCanvas(board, w, h)
    wrap.style.setProperty('--ar', `${w} / ${h}`)
    wrap.style.backgroundSize = `${100 / w}% ${100 / h}%` // one grid cell per pixel
    show()
  }
  resize(64, 64)
  const stream = Live.connect({ onSize: resize, stopWhenHidden: true })
  document.addEventListener('visibilitychange', () => { dirty ||= !document.hidden })

  // send changes right away, and the same picture every second so it stays on the matrix
  Live.every(30, (now) => {
    if (document.hidden || (!dirty && now - lastSend < 1000)) return
    if (stream.send(px.data)) {
      dirty = false
      lastSend = now
    }
  })

  // --- tools -------------------------------------------------------------------------------------
  function put(x, y, c) {
    if (x >= 0 && y >= 0 && x < w && y < h) px.data.set(c, (y * w + x) * 4)
  }
  function dab(x, y) { // square pen: 1, 2 or 3 pixels wide
    const c = tool === 'eraser' ? ERASE : color, o = size === 3 ? -1 : 0
    for (let dy = 0; dy < size; dy++) for (let dx = 0; dx < size; dx++) put(x + o + dx, y + o + dy, c)
  }
  function line(x0, y0, x1, y1) { // Bresenham: no gaps when the finger moves fast
    const dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1
    let err = dx + dy
    for (;;) {
      dab(x0, y0)
      if (x0 === x1 && y0 === y1) return
      const e2 = 2 * err
      if (e2 >= dy) { err += dy; x0 += sx }
      if (e2 <= dx) { err += dx; y0 += sy }
    }
  }
  function fill(x, y) {
    const p = new Uint32Array(px.data.buffer), target = p[y * w + x]
    const c = new Uint32Array(Uint8ClampedArray.from(color).buffer)[0]
    if (target === c) return
    const todo = [y * w + x]
    while (todo.length) {
      const i = todo.pop()
      if (p[i] !== target) continue
      p[i] = c
      const cx = i % w
      if (cx > 0) todo.push(i - 1)
      if (cx < w - 1) todo.push(i + 1)
      if (i >= w) todo.push(i - w)
      if (i < w * (h - 1)) todo.push(i + w)
    }
  }
  function snapshot() {
    undo.push(px.data.slice())
    if (undo.length > 50) undo.shift()
  }
  function doUndo() {
    const prev = undo.pop()
    if (!prev) return
    px.data.set(prev)
    show()
  }

  // --- drawing with mouse, pen or finger -----------------------------------------------------
  function cell(e) {
    const r = board.getBoundingClientRect()
    const x = Math.floor((e.clientX - r.left) / r.width * w), y = Math.floor((e.clientY - r.top) / r.height * h)
    return [Math.min(w - 1, Math.max(0, x)), Math.min(h - 1, Math.max(0, y))]
  }
  let last = null
  board.addEventListener('pointerdown', (e) => {
    if (e.button > 0) return // right/middle mouse button
    e.preventDefault()
    snapshot()
    const [x, y] = cell(e)
    if (tool === 'fill') {
      fill(x, y)
      return show()
    }
    board.setPointerCapture(e.pointerId)
    last = [x, y]
    dab(x, y)
    show()
  })
  board.addEventListener('pointermove', (e) => {
    if (!last || !board.hasPointerCapture(e.pointerId)) return
    const [x, y] = cell(e)
    line(last[0], last[1], x, y)
    last = [x, y]
    show()
  })
  for (const ev of ['pointerup', 'pointercancel']) board.addEventListener(ev, () => { last = null })
  board.addEventListener('contextmenu', (e) => e.preventDefault()) // long press: no menu

  // --- side panel ----------------------------------------------------------------------------
  function pick(selector, el) {
    for (const b of document.querySelectorAll(selector)) b.classList.toggle('on', b === el)
  }
  const toolBtn = (name) => document.querySelector(`[data-tool="${name}"]`)
  for (const b of document.querySelectorAll('[data-tool]')) b.addEventListener('click', () => { tool = b.dataset.tool; pick('[data-tool]', b) })
  for (const b of document.querySelectorAll('[data-size]')) b.addEventListener('click', () => { size = Number(b.dataset.size); pick('[data-size]', b) })

  function setColor(hex, swatch) {
    color = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).concat(255)
    $('color').value = hex
    pick('#swatches button', swatch)
    if (tool === 'eraser') { tool = 'pen'; pick('[data-tool]', toolBtn('pen')) } // picking a color means painting
  }
  for (const hex of PALETTE) {
    const b = document.createElement('button')
    b.style.background = hex
    b.title = b.ariaLabel = hex
    b.addEventListener('click', () => setColor(hex, b))
    $('swatches').append(b)
  }
  $('color').addEventListener('input', (e) => setColor(e.target.value, null))

  $('undo').addEventListener('click', doUndo)
  $('clear').addEventListener('click', () => {
    snapshot()
    px.data.fill(0)
    show()
  })
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
      e.preventDefault()
      doUndo()
    }
  })

  // into Dotstage's images (Assets), like an upload on the Assets page
  $('save').addEventListener('click', () => board.toBlob(async (blob) => {
    const name = `drawing-${new Date().toLocaleString('sv').replace(/\D/g, '')}.png` // drawing-20261205143012.png
    const form = new FormData()
    form.append('file', blob, name)
    try {
      const r = await fetch('/api/assets/images', { method: 'POST', body: form })
      if (!r.ok) throw new Error(r.status === 401 ? t('login') : `HTTP ${r.status}`)
      $('saved').textContent = t('Saved as ') + name
    } catch (e) {
      $('saved').textContent = t('Saving failed: ') + e.message
    }
  }, 'image/png'))
})()
