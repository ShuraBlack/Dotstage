// Dotstage Live, shared by all Live pages: language (same choice as the Dotstage UI), the secure-page
// check for camera/screen/microphone, a timer that keeps running in background tabs, and the
// stream to the matrix (same protocol as the Retro page). Exposed as window.Live.
;(() => {
  'use strict'
  for (const k of Object.keys(localStorage)) if (k.startsWith('pyxel.')) { const n = 'dotstage' + k.slice(5); if (localStorage.getItem(n) === null) localStorage.setItem(n, localStorage.getItem(k)); localStorage.removeItem(k) } // keys from before the rename
  const IN_FLIGHT = 2 // frames sent but not yet confirmed by Dotstage: a busy Pi never gets a backlog

  const DE = {
    '← Dotstage': '← Dotstage', '← Live': '← Live',
    connecting: 'verbinde …', live: 'Matrix verbunden', offline: 'Matrix getrennt, neuer Versuch …',
    login: 'Bitte in Dotstage anmelden', 'On the matrix': 'Auf der Matrix',
    'Camera, screen and microphone need a secure page': 'Kamera, Bildschirm und Mikrofon brauchen eine sichere Seite',
    'Browsers only allow them over HTTPS or on localhost. Dotstage runs on plain http here, so the browser blocks them.':
      'Browser erlauben sie nur über HTTPS oder auf localhost. Dotstage läuft hier über einfaches http, deshalb sperrt der Browser sie.',
    'In Chrome or Edge you can allow this address: open': 'In Chrome oder Edge kannst du diese Adresse freigeben: öffne',
    ', enter': ', trage',
    ', choose Enabled and restart the browser.': ' ein, wähle „Enabled“ und starte den Browser neu.',
    'Drawing works everywhere.': 'Malen geht überall.',
  }
  const saved = localStorage.getItem('dotstage.lang')
  const lang = saved || ((navigator.languages || [navigator.language]).some((l) => l?.startsWith('de')) ? 'de' : 'en')
  const t = (s) => (lang === 'de' && DE[s]) || s

  // translate(de): adds the page's German strings, then fills [data-t] texts and [data-title] tooltips
  function translate(de = {}) {
    Object.assign(DE, de)
    document.documentElement.lang = lang
    for (const el of document.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t)
    for (const el of document.querySelectorAll('[data-title]')) el.title = el.ariaLabel = t(el.dataset.title)
  }

  // mediaBlocked(el): true (and a friendly explanation in el) if camera/screen/mic can't work here
  function mediaBlocked(el) {
    if (window.isSecureContext && navigator.mediaDevices) return false
    const code = (s) => `<code>${s}</code>`
    el.innerHTML = `<strong>${t('Camera, screen and microphone need a secure page')}</strong>
      ${t('Browsers only allow them over HTTPS or on localhost. Dotstage runs on plain http here, so the browser blocks them.')}
      <p>${t('In Chrome or Edge you can allow this address: open')} ${code('chrome://flags/#unsafely-treat-insecure-origin-as-secure')}${t(', enter')}
      ${code(location.origin)}${t(', choose Enabled and restart the browser.')}</p>
      <p>${t('Drawing works everywhere.')}</p>`
    el.hidden = false
    return true
  }

  // every(fps, fn): calls fn(now) about fps times a second. A worker timer, because background tabs
  // pause requestAnimationFrame and slow page timers down (e.g. while the shared tab is in front).
  function every(fps, fn) {
    const url = URL.createObjectURL(new Blob([`setInterval(() => postMessage(0), ${1000 / fps})`]))
    new Worker(url).onmessage = () => fn(performance.now())
  }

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
      ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ext/live/stream`)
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

  // fitInto(ctx, source, sw, sh, w, h, fit): draws source (sw x sh) onto ctx (w x h), black around it.
  //   fit 'fill': the middle, cut to the matrix shape; 'fit': the whole picture, letterboxed.
  function fitInto(ctx, source, sw, sh, w, h, fit) {
    ctx.fillStyle = '#000'
    ctx.fillRect(0, 0, w, h)
    if (!sw || !sh) return
    if (fit === 'fit') {
      const k = Math.min(w / sw, h / sh), dw = Math.round(sw * k), dh = Math.round(sh * k)
      return ctx.drawImage(source, 0, 0, sw, sh, (w - dw) >> 1, (h - dh) >> 1, dw, dh)
    }
    let cw = sw, ch = sh
    if (w / h > sw / sh) ch = sw * h / w
    else cw = sh * w / h
    ctx.drawImage(source, (sw - cw) / 2, (sh - ch) / 2, cw, ch, 0, 0, w, h)
  }

  // sizeCanvas(canvas, w, h): matrix-sized canvas, shown big via the --ar CSS variable
  function sizeCanvas(canvas, w, h) {
    canvas.width = w
    canvas.height = h
    canvas.style.setProperty('--ar', `${w} / ${h}`)
  }

  window.Live = { lang, t, translate, mediaBlocked, every, connect, fitInto, sizeCanvas }
})()
