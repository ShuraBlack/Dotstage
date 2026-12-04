<script>
  import Preview from '../lib/Preview.svelte'
  import { api } from '../lib/api.js'
  import { attempt, session } from '../lib/state.svelte.js'

  let scenes = $state([])
  let status = $state(session.status)
  let brightness = $state(session.status?.display.brightness ?? 80)

  async function load() {
    status = session.status = await api('/status')
    scenes = Object.keys(await api('/scenes'))
  }
  $effect(() => {
    load()
    const t = setInterval(load, 5000)
    return () => clearInterval(t)
  })

  async function pin(id) {
    await attempt(() => (id ? api(`/scenes/${id}/pin`, { method: 'POST' }) : api('/unpin', { method: 'POST' })))
    load()
  }

  let pending
  function setBrightness() {
    clearTimeout(pending)
    pending = setTimeout(() => attempt(() => api('/brightness', { method: 'POST', body: { value: brightness } })), 150)
  }
</script>

<h1>Übersicht</h1>
<Preview />
<div class="card grid">
  <label>
    <span class="muted">Anzeige</span>
    <select value={status?.pinned ?? ''} onchange={(e) => pin(e.target.value)}>
      <option value="">Playlist (aktuell: {status?.current ?? '–'})</option>
      {#each scenes as id}<option value={id}>Fest: {id}</option>{/each}
    </select>
  </label>
  <label>
    <span class="muted">Helligkeit {brightness}%</span>
    <input type="range" min="1" max="100" bind:value={brightness} oninput={setBrightness} />
  </label>
  <p class="muted mono">
    {status?.display.backend} · {status?.display.width}×{status?.display.height} · v{status?.version}
  </p>
</div>

<style>
  .grid { display: grid; gap: 0.8rem; margin-top: 1rem; }
  label { display: grid; gap: 0.3rem; }
  p { margin: 0; }
</style>
