<script>
  import Preview from '../lib/Preview.svelte'
  import { api } from '../lib/api.js'
  import { attempt, session } from '../lib/state.svelte.js'

  let scenes = $state([])
  let status = $state(session.status)
  let brightness = $state(session.status?.display.brightness ?? 80)
  let notes = $state([])
  let note = $state({ title: '', text: '', color: '#ffaa00', duration: 10 })

  async function load() {
    status = session.status = await api('/status')
    scenes = Object.keys(await api('/scenes'))
    notes = await api('/notifications')
  }

  async function send(e) {
    e.preventDefault()
    await attempt(() => api('/notify', { method: 'POST', body: $state.snapshot(note) }), 'Gesendet')
    note.title = ''
    note.text = ''
    load()
  }

  async function clearNotes() {
    await attempt(() => api('/notifications', { method: 'DELETE' }))
    load()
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

<div class="card">
  <div class="toolbar">
    <h2 class="grow" style="margin:0">Benachrichtigungen</h2>
    {#if notes.length}<button class="ghost small" onclick={clearNotes}>Alle löschen</button>{/if}
  </div>
  <form class="send" onsubmit={send}>
    <input placeholder="Titel" bind:value={note.title} maxlength="200" />
    <input placeholder="Text (optional)" bind:value={note.text} maxlength="1000" />
    <input type="color" bind:value={note.color} title="Farbe" />
    <input type="number" min="0" max="600" bind:value={note.duration} title="Overlay-Sekunden (0 = nur Liste)" />
    <button disabled={!note.title}>Senden</button>
  </form>
  {#each notes as n (n.id)}
    <div class="note"><span class="mono muted">{n.time}</span> <b style:color={n.color}>{n.title}</b> {n.text}</div>
  {:else}
    <p class="muted">Keine Benachrichtigungen.</p>
  {/each}
  <details>
    <summary class="muted">Per Webhook senden (z. B. aus Home Assistant)</summary>
    <pre class="mono">curl -X POST http://{location.host}/api/notify   -H "Authorization: Bearer &lt;notify_token aus den Einstellungen&gt;"   -H "Content-Type: application/json"   -d '{JSON.stringify({ title: 'Haustür', text: 'Es hat geklingelt', color: '#ff4444', duration: 10 })}'</pre>
    <p class="muted">Eigenes Aussehen: eine Szene mit der ID <span class="mono">notification</span> anlegen,
      Platzhalter <span class="mono">{'{notify.last_title}'}</span>, <span class="mono">{'{notify.last_text}'}</span>,
      <span class="mono">{'{notify.last_color}'}</span>.</p>
  </details>
</div>

<style>
  .send { display: grid; grid-template-columns: 1fr 2fr 2.5rem 5rem auto; gap: 0.4rem; margin-bottom: 0.6rem; }
  .send input[type='color'] { padding: 0; height: 100%; }
  .note { padding: 0.25rem 0; border-bottom: 1px solid var(--line); }
  pre { white-space: pre-wrap; background: var(--bg); padding: 0.6rem; border-radius: 6px; }
  details { margin-top: 0.8rem; }
  .grid { display: grid; gap: 0.8rem; margin-top: 1rem; }
  label { display: grid; gap: 0.3rem; }
  p { margin: 0; }
</style>
