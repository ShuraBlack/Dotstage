// Dotstage Live · Visualizer: microphone -> WebAudio AnalyserNode -> a picture at matrix size, about
// 30 times a second. Keeps running in the background (e.g. music playing in another tab).
;(() => {
  'use strict'
  const { t } = Live
  Live.translate({
    'Start the microphone and play some music': 'Starte das Mikrofon und spiel Musik ab',
    'The sound stays in your browser; only the picture goes to the matrix.':
      'Der Ton bleibt im Browser, nur das Bild geht auf die Matrix.',
    'Start microphone': 'Mikrofon starten', Stop: 'Stopp', Style: 'Stil', 'Spectrum bars': 'Spektrum-Balken',
    Waveform: 'Wellenform', Radial: 'Strahlenkranz', Colors: 'Farben', Fire: 'Feuer', Ocean: 'Ozean',
    Rainbow: 'Regenbogen', Neon: 'Neon', Amber: 'Bernstein', Sensitivity: 'Empfindlichkeit',
    'Could not start: ': 'Start fehlgeschlagen: ',
  })

  const $ = (id) => document.getElementById(id)
  const screen = $('screen'), ctx = screen.getContext('2d', { willReadFrequently: true })
  const stream = Live.connect({ onSize: (w, h) => Live.sizeCanvas(screen, w, h) })
  Live.sizeCanvas(screen, 64, 64)
  if (Live.mediaBlocked($('notice'))) $('start').disabled = true

  for (const id of ['style', 'theme', 'gain']) { // remembered like the Retro page's settings
    const el = $(id), key = `dotstage.live.${id}`
    if (localStorage.getItem(key)) el.value = localStorage.getItem(key)
    el.addEventListener('change', () => localStorage.setItem(key, el.value))
  }

  const THEMES = { // color stops from low/quiet to high/loud
    fire: ['#5a0000', '#ff2000', '#ff8a00', '#ffe600', '#ffffff'],
    ocean: ['#002060', '#0050ff', '#00d5ff', '#c8fff4'],
    rainbow: ['#ff0040', '#ff8a00', '#ffe600', '#3ee58e', '#00d5ff', '#a259ff'],
    neon: ['#ff00a8', '#a259ff', '#00d5ff'],
    amber: ['#4a2600', '#ffb224', '#fff2cc'],
  }
  function paint(g) {
    const stops = THEMES[$('theme').value]
    stops.forEach((c, i) => g.addColorStop(i / (stops.length - 1), c))
    return g
  }

  // --- audio ---------------------------------------------------------------------------------
  let audio = null, analyser = null, mic = null, freq = null, wave = null
  async function start() {
    audio = new AudioContext() // inside the click: browsers only allow sound processing after a user action
    try {
      mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } })
    } catch (e) {
      stop()
      return void ($('err').textContent = t('Could not start: ') + e.message)
    }
    if (!audio) return void mic.getTracks().forEach((track) => track.stop()) // stopped while asking
    await audio.resume()
    analyser = audio.createAnalyser()
    analyser.fftSize = 2048
    analyser.smoothingTimeConstant = 0.6
    audio.createMediaStreamSource(mic).connect(analyser) // not to the speakers: no feedback
    freq = new Uint8Array(analyser.frequencyBinCount)
    wave = new Uint8Array(analyser.fftSize)
    $('err').textContent = ''
    $('hint').hidden = true
    $('start').textContent = t('Stop')
  }
  function stop() {
    for (const track of mic?.getTracks() ?? []) track.stop()
    audio?.close()
    audio = analyser = mic = null
    $('hint').hidden = false
    $('start').textContent = t('Start microphone')
    ctx.fillStyle = '#000'
    ctx.fillRect(0, 0, screen.width, screen.height)
    stream.stop() // back to the playlist at once
  }
  $('start').addEventListener('click', () => (audio ? stop() : start()))

  const sens = () => $('gain').value / 100
  function bands(n) { // n levels 0..1, log-spaced from 40 Hz to 16 kHz (the loudest bin of each)
    analyser.maxDecibels = -10 - 50 * sens() // more sensitive: quieter sound fills the height
    analyser.getByteFrequencyData(freq)
    const hz = audio.sampleRate / analyser.fftSize, out = []
    for (let i = 0; i < n; i++) {
      const a = Math.floor(40 * 400 ** (i / n) / hz), b = Math.max(a + 1, Math.floor(40 * 400 ** ((i + 1) / n) / hz))
      let m = 0
      for (let k = a; k < b && k < freq.length; k++) m = Math.max(m, freq[k])
      out.push(m / 255)
    }
    return out
  }
  const level = [], peak = []
  function smooth(lv) { // bars rise at once and fall softly; peaks fall slower still
    return lv.map((v, i) => {
      level[i] = Math.max(v, (level[i] ?? 0) - 0.05)
      peak[i] = Math.max(level[i], (peak[i] ?? 0) - 0.01)
      return level[i]
    })
  }

  // --- styles: each draws one frame at matrix size (w x h) on black ------------------------------
  const STYLES = {
    bars(w, h) {
      const n = Math.max(4, Math.min(32, w >> 1)), slot = w / n, bw = Math.max(1, Math.floor(slot) - 1)
      const lv = smooth(bands(n))
      ctx.fillStyle = paint(ctx.createLinearGradient(0, h, 0, 0))
      lv.forEach((v, i) => {
        const bh = Math.round(v * h)
        ctx.fillRect(Math.round(i * slot), h - bh, bw, bh)
      })
      ctx.fillStyle = '#fff' // peak dots
      lv.forEach((_, i) => ctx.fillRect(Math.round(i * slot), h - 1 - Math.round(peak[i] * (h - 1)), bw, 1))
    },
    wave(w, h) {
      analyser.getByteTimeDomainData(wave)
      const k = 2 ** (sens() * 4) // quiet microphones: a bigger wave
      ctx.fillStyle = paint(ctx.createLinearGradient(0, 0, w, 0))
      let prev = -1
      for (let x = 0; x < w; x++) {
        const v = (wave[Math.floor(x * wave.length / w)] - 128) / 128 * k
        const y = Math.min(h - 1, Math.max(0, Math.round((h - 1) / 2 - v * h / 2)))
        const top = prev < 0 ? y : Math.min(y, prev), bottom = prev < 0 ? y : Math.max(y, prev)
        ctx.fillRect(x, top, 1, bottom - top + 1) // vertical steps joined: a line, no dots
        prev = y
      }
    },
    radial(w, h) {
      const n = 24, lv = smooth(bands(n)), cx = w / 2, cy = h / 2, R = Math.min(w, h) / 2
      const r0 = R * (0.15 + 0.15 * (lv[0] + lv[1] + lv[2]) / 3) // the middle pulses with the bass
      const g = paint(ctx.createRadialGradient(cx, cy, 0, cx, cy, R))
      ctx.strokeStyle = ctx.fillStyle = g
      ctx.lineWidth = Math.max(1, R / 20)
      ctx.beginPath()
      for (let i = 0; i < 2 * n; i++) { // mirrored: low tones at the top, high at the bottom, both sides
        const v = lv[i < n ? i : 2 * n - 1 - i], a = -Math.PI / 2 + (i + 0.5) * Math.PI / n
        ctx.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0)
        ctx.lineTo(cx + Math.cos(a) * (r0 + v * (R - r0)), cy + Math.sin(a) * (r0 + v * (R - r0)))
      }
      ctx.stroke()
      ctx.beginPath()
      ctx.arc(cx, cy, r0 * 0.8, 0, 2 * Math.PI)
      ctx.fill()
    },
  }

  Live.every(30, () => {
    if (!analyser) return
    const { width: w, height: h } = screen
    ctx.fillStyle = '#000'
    ctx.fillRect(0, 0, w, h)
    STYLES[$('style').value](w, h)
    stream.send(ctx.getImageData(0, 0, w, h).data)
  })
})()
