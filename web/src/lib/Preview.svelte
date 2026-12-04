<script>
  // Live matrix preview: frames arrive as [u16 width, u16 height, RGB bytes...].
  let { scale = 0 } = $props()
  let canvas
  let info = $state('verbinde…')

  $effect(() => {
    const small = document.createElement('canvas')
    let ws
    let retry
    let closed = false

    function draw(buf) {
      const view = new DataView(buf)
      const w = view.getUint16(0, true)
      const h = view.getUint16(2, true)
      const rgb = new Uint8Array(buf, 4)
      small.width = w
      small.height = h
      const img = new ImageData(w, h)
      for (let i = 0, j = 0; i < rgb.length; i += 3, j += 4) {
        img.data[j] = rgb[i]
        img.data[j + 1] = rgb[i + 1]
        img.data[j + 2] = rgb[i + 2]
        img.data[j + 3] = 255
      }
      small.getContext('2d').putImageData(img, 0, 0)
      const s = scale || Math.max(2, Math.floor((canvas.parentElement.clientWidth || 640) / w))
      canvas.width = w * s
      canvas.height = h * s
      const ctx = canvas.getContext('2d')
      ctx.imageSmoothingEnabled = false
      ctx.drawImage(small, 0, 0, w * s, h * s)
      if (s >= 4) {
        // dark gaps between pixels for an LED look
        ctx.fillStyle = 'rgba(0,0,0,0.55)'
        for (let x = 0; x <= w; x++) ctx.fillRect(x * s - 0.5, 0, 1, h * s)
        for (let y = 0; y <= h; y++) ctx.fillRect(0, y * s - 0.5, w * s, 1)
      }
      info = `${w}×${h}`
    }

    function connect() {
      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      ws = new WebSocket(`${proto}://${location.host}/api/preview`)
      ws.binaryType = 'arraybuffer'
      ws.onmessage = (e) => draw(e.data)
      ws.onclose = () => {
        if (closed) return
        info = 'getrennt, verbinde neu…'
        retry = setTimeout(connect, 2000)
      }
    }
    connect()
    return () => {
      closed = true
      clearTimeout(retry)
      ws?.close()
    }
  })
</script>

<div class="preview">
  <canvas bind:this={canvas}></canvas>
  <small>{info}</small>
</div>

<style>
  .preview { background: #000; border: 1px solid var(--line); border-radius: 8px; padding: 0.5rem; }
  canvas { display: block; max-width: 100%; margin: auto; image-rendering: pixelated; }
  small { color: var(--muted); }
</style>
