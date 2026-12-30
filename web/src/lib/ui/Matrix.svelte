<script>
  // The "screen": live frames over a websocket ([u16 w][u16 h][RGB...]), drawn 1:1 into a
  // canvas and scaled by CSS with an LED mask on top. source: "live" (matrix) or "editor".
  // A hidden tab lets go of the stream, unless keep (live edit ends without it).
  // maxHeight limits the width instead of the height, so the aspect ratio always holds.
  import { t } from '../i18n.js'
  let { source = 'live', led = true, size = $bindable({ w: 64, h: 32 }), children, maxHeight = null, keep = false } = $props()

  let canvas = $state()
  let connected = $state(false)

  $effect(() => {
    let ws
    let retry
    let img

    function draw(buf) {
      const view = new DataView(buf)
      const w = view.getUint16(0, true)
      const h = view.getUint16(2, true)
      const rgb = new Uint8Array(buf, 4)
      if (canvas.width !== w || canvas.height !== h || !img) {
        canvas.width = w
        canvas.height = h
        img = new ImageData(w, h)
        size = { w, h }
      }
      const d = img.data
      for (let i = 0, j = 0; i < rgb.length; i += 3, j += 4) {
        d[j] = rgb[i]
        d[j + 1] = rgb[i + 1]
        d[j + 2] = rgb[i + 2]
        d[j + 3] = 255
      }
      canvas.getContext('2d').putImageData(img, 0, 0)
    }

    function connect() {
      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      const own = ws = new WebSocket(`${proto}://${location.host}/api/preview${source === 'editor' ? '?source=editor' : ''}`)
      ws.binaryType = 'arraybuffer'
      ws.onopen = () => (connected = true)
      ws.onmessage = (e) => draw(e.data)
      ws.onclose = () => {
        if (ws !== own) return // closed below
        connected = false
        retry = setTimeout(connect, 2000)
      }
    }
    function close() {
      clearTimeout(retry)
      const old = ws
      ws = null
      old?.close()
    }
    function visibility() {
      if (document.hidden && !keep) close()
      else if (!document.hidden && !ws) connect()
    }
    if (!document.hidden) connect()
    document.addEventListener('visibilitychange', visibility)
    return () => {
      document.removeEventListener('visibilitychange', visibility)
      close()
    }
  })
</script>

<div class="bezel">
  <div
    class={['screen', { 'led-mask': led }]} style:--cols={size.w} style:--rows={size.h}
    style:aspect-ratio="{size.w} / {size.h}"
    style:max-width={maxHeight ? `calc(${maxHeight} * ${size.w} / ${size.h})` : null}
  >
    <canvas bind:this={canvas} class="pixelated"></canvas>
    {#if !connected}<div class="offline label">{t('Connecting…')}</div>{/if}
    {#if children}<div class="overlay">{@render children()}</div>{/if}
  </div>
</div>

<style>
  .bezel {
    padding: 14px; border-radius: 14px;
    background: linear-gradient(160deg, #24272d, #121417 60%);
    border: 1px solid #2c3038;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06), inset 0 -2px 0 rgba(0, 0, 0, 0.5), 0 6px 14px -6px rgba(0, 0, 0, 0.6); /* ends inside the panel around it */
  }
  .screen {
    position: relative; width: 100%; margin: auto; background: #000; border-radius: 4px; overflow: hidden;
    box-shadow: 0 0 0 1px #000, inset 0 0 30px rgba(0, 0, 0, 0.8);
    animation: power 0.9s ease-out backwards;
  }
  canvas { display: block; width: 100%; height: 100%; }
  .offline { position: absolute; inset: 0; display: grid; place-items: center; color: var(--muted); }
  .overlay { position: absolute; inset: 0; z-index: 2; }
  @keyframes power {
    0% { filter: brightness(0); }
    30% { filter: brightness(1.6); }
    45% { filter: brightness(0.4); }
    100% { filter: brightness(1); }
  }
</style>
