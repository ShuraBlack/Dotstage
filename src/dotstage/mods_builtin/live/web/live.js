// Dotstage Live, shared by all Live pages on top of /ext/page.js: the secure-page check for
// camera/screen/microphone, a timer that keeps running in background tabs, and scaling to the matrix.
// Exposed as window.Live.
;(() => {
  'use strict'
  const DE = {
    '← Dotstage': '← Dotstage', '← Live': '← Live',
    'Camera, screen and microphone need a secure page': 'Kamera, Bildschirm und Mikrofon brauchen eine sichere Seite',
    'Browsers only allow them over HTTPS or on localhost. Dotstage runs on plain http here, so the browser blocks them.':
      'Browser erlauben sie nur über HTTPS oder auf localhost. Dotstage läuft hier über einfaches http, deshalb sperrt der Browser sie.',
    'In Chrome or Edge you can allow this address: open': 'In Chrome oder Edge kannst du diese Adresse freigeben: öffne',
    ', enter': ', trage',
    ', choose Enabled and restart the browser.': ' ein, wähle „Enabled“ und starte den Browser neu.',
    'Drawing works everywhere.': 'Malen geht überall.',
  }
  const { t, connect, sizeCanvas } = Page
  const translate = (de) => Page.translate({ ...DE, ...de })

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

  window.Live = { t, translate, mediaBlocked, every, connect, fitInto, sizeCanvas }
})()
