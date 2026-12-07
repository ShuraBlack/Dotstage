// Dotstage Live · Mirror: a shared screen/tab or the camera plays in a hidden <video>; about 25 times a
// second it is scaled to the matrix size and sent. Keeps running while this tab is in the background.
;(() => {
  'use strict'
  const { t } = Live
  Live.translate({
    Mirror: 'Spiegeln', 'Share a screen, a tab or your camera': 'Teile einen Bildschirm, einen Tab oder die Kamera',
    'The picture goes straight to the matrix; nothing is stored.': 'Das Bild geht direkt auf die Matrix, nichts wird gespeichert.',
    'Share screen or tab': 'Bildschirm oder Tab teilen', Camera: 'Kamera', 'Switch camera': 'Kamera wechseln', Stop: 'Stopp',
    Picture: 'Bild', 'Fill (middle, sides cut)': 'Füllen (Mitte, Seiten abgeschnitten)', 'Whole picture': 'Ganzes Bild',
    'Tip: share a single browser tab (e.g. a video) and switch to it; the matrix keeps up while this page is in the background.':
      'Tipp: Teile einen einzelnen Browser-Tab (z. B. ein Video) und wechsle dorthin; die Matrix läuft weiter, während diese Seite im Hintergrund ist.',
    'This browser cannot share the screen (phones usually can\'t); the camera works.':
      'Dieser Browser kann den Bildschirm nicht teilen (Handys meist nicht); die Kamera geht.',
    'Could not start: ': 'Start fehlgeschlagen: ',
  })

  const $ = (id) => document.getElementById(id)
  const screen = $('screen'), video = $('video'), msg = $('msg')
  const ctx = screen.getContext('2d', { willReadFrequently: true })
  const stream = Live.connect({ onSize: (w, h) => Live.sizeCanvas(screen, w, h) })
  Live.sizeCanvas(screen, 64, 64)

  if (Live.mediaBlocked($('notice'))) {
    $('share').disabled = $('camera').disabled = true
  } else if (!navigator.mediaDevices.getDisplayMedia) {
    $('share').disabled = true
    msg.textContent = t('This browser cannot share the screen (phones usually can\'t); the camera works.')
  }

  let media = null, facing = 'user'
  function stop() {
    for (const track of media?.getTracks() ?? []) track.stop()
    media = video.srcObject = null
    $('flip').hidden = $('stop').disabled = true
    $('hint').hidden = false
    ctx.fillStyle = '#000'
    ctx.fillRect(0, 0, screen.width, screen.height)
    stream.stop() // back to the playlist at once
  }

  async function start(getMedia, camera) {
    if (camera) stop() // many phones can't open a second camera while one is on
    let next
    try {
      next = await getMedia()
    } catch (e) {
      if (camera || e.name !== 'NotAllowedError') $('err').textContent = t('Could not start: ') + e.message // screen: cancelled
      return
    }
    stop()
    media = video.srcObject = next
    next.getVideoTracks()[0]?.addEventListener('ended', stop) // "Stop sharing" in the browser's own bar
    video.play().catch(() => {})
    $('flip').hidden = !camera
    $('stop').disabled = false
    $('hint').hidden = true
    $('err').textContent = ''
  }

  $('share').addEventListener('click', () => start(() => navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 30 }, audio: false }), false))
  const camera = () => start(() => navigator.mediaDevices.getUserMedia({ video: { facingMode: facing, width: { ideal: 1280 } }, audio: false }), true)
  $('camera').addEventListener('click', camera)
  $('flip').addEventListener('click', () => {
    facing = facing === 'user' ? 'environment' : 'user'
    camera()
  })
  $('stop').addEventListener('click', stop)

  Live.every(25, () => {
    if (!media || video.readyState < 2) return
    const { width: w, height: h } = screen
    ctx.imageSmoothingQuality = 'high'
    Live.fitInto(ctx, video, video.videoWidth, video.videoHeight, w, h, $('fit').value)
    stream.send(ctx.getImageData(0, 0, w, h).data)
  })
})()
