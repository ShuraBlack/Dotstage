<script>
  import SchemaForm from '../lib/SchemaForm.svelte'
  import { api } from '../lib/api.js'
  import { defaultsFor } from '../lib/schema.js'
  import { attempt, catalog } from '../lib/state.svelte.js'

  let services = $state([])
  let data = $state({})
  let editing = $state(null) // copy of the service being edited
  let newType = $state('weather')
  let newId = $state('')

  async function load() {
    services = await api('/services')
    data = await api('/data')
  }
  $effect(() => {
    load()
    const t = setInterval(async () => (data = await api('/data')), 5000)
    return () => clearInterval(t)
  })

  const valuesOf = (id) =>
    Object.entries(data).filter(([k]) => k.startsWith(id + '.') && !k.slice(id.length + 1).startsWith('_'))
  const fmt = (v) => (typeof v === 'number' ? Math.round(v * 100) / 100 : JSON.stringify(v))

  function create(e) {
    e.preventDefault()
    editing = { ...defaultsFor(catalog.types.services[newType]), type: newType, id: newId }
  }

  async function save() {
    const svc = $state.snapshot(editing)
    const ok = await attempt(
      () => api(`/services/${encodeURIComponent(svc.id)}`, { method: 'PUT', body: svc }),
      'Gespeichert',
    )
    if (ok) {
      editing = null
      newId = ''
      setTimeout(load, 1500)
    }
  }

  async function remove(id) {
    if (!confirm(`Service "${id}" löschen?`)) return
    await attempt(() => api(`/services/${id}`, { method: 'DELETE' }))
    load()
  }

  async function refresh(id) {
    await attempt(() => api(`/services/${id}/refresh`, { method: 'POST' }), 'Aktualisiert')
    load()
  }

  const copyKey = (key) => navigator.clipboard?.writeText(`{${key}}`)

  // OAuth: open the provider login, then paste the URL the browser was redirected to
  let connecting = $state(null) // service id
  let pasted = $state('')

  async function connect(svc) {
    const r = await attempt(() => api(`/services/${svc.id}/oauth/start`, { method: 'POST' }))
    if (!r) return
    window.open(r.url, '_blank', 'noopener')
    connecting = svc.id
    pasted = ''
  }

  async function finish() {
    const ok = await attempt(
      () => api(`/services/${connecting}/oauth/finish`, { method: 'POST', body: { url: pasted } }),
      'Verbunden',
    )
    if (ok) {
      connecting = null
      load()
    }
  }

  async function disconnect(id) {
    await attempt(() => api(`/services/${id}/oauth/disconnect`, { method: 'POST' }), 'Getrennt')
    load()
  }
</script>

<h1>Services</h1>
<p class="muted">
  Services holen Daten. In Texten nutzbar als Platzhalter, z.&nbsp;B.
  <span class="mono">{'{weather.temp:.0f}'}</span>. Klick auf einen Wert kopiert den Platzhalter.
</p>

{#if editing}
  <div class="card">
    <h2>{editing.type}: {editing.id}</h2>
    <SchemaForm schema={catalog.types.services[editing.type]} value={editing} skip={['type', 'id']} />
    <div class="toolbar" style="margin-top:1rem">
      <button onclick={save}>Speichern</button>
      <button class="ghost" onclick={() => (editing = null)}>Abbrechen</button>
    </div>
  </div>
{:else}
  <form class="toolbar" onsubmit={create}>
    <select bind:value={newType} style="width:auto">
      {#each Object.keys(catalog.types.services) as t}<option value={t}>{t}</option>{/each}
    </select>
    <input class="grow" placeholder="id, z. B. weather" bind:value={newId} pattern="[A-Za-z0-9_\-]+" />
    <button disabled={!newId}>Neuer Service</button>
  </form>
{/if}

{#each services as svc (svc.id)}
  <div class="card">
    <div class="toolbar">
      <strong class="grow">{svc.id} <span class="muted mono">{svc.type}{svc.enabled ? '' : ' · aus'}</span></strong>
      {#if svc._oauth}
        {#if svc._oauth.connected}
          <button class="ghost small" onclick={() => disconnect(svc.id)}>Trennen</button>
        {:else}
          <button class="small" onclick={() => connect(svc)}>Verbinden</button>
        {/if}
      {/if}
      <button class="ghost small" onclick={() => refresh(svc.id)}>Jetzt abrufen</button>
      <button class="ghost small" onclick={() => (editing = structuredClone(svc))}>Bearbeiten</button>
      <button class="danger small" onclick={() => remove(svc.id)}>Löschen</button>
    </div>
    {#if connecting === svc.id}
      <div class="oauth">
        <p>
          Im neuen Tab anmelden. Danach landet der Browser auf einer Seite, die nicht lädt
          (<span class="mono">{svc._oauth.redirect_uri}</span>). Das ist normal: die komplette Adresse aus der
          Adresszeile kopieren und hier einfügen.
        </p>
        <div class="toolbar">
          <input class="grow mono" placeholder="http://127.0.0.1:8888/callback?code=…" bind:value={pasted} />
          <button onclick={finish} disabled={!pasted}>Abschließen</button>
          <button class="ghost" onclick={() => (connecting = null)}>Abbrechen</button>
        </div>
      </div>
    {/if}
    {#if data[svc.id + '._error']}<p class="error">⚠ {data[svc.id + '._error']}</p>{/if}
    <div class="values mono">
      {#each valuesOf(svc.id) as [k, v]}
        <button class="ghost small" onclick={() => copyKey(k)} title="Platzhalter kopieren">{k} = {fmt(v)}</button>
      {/each}
    </div>
    {#if data[svc.id + '._updated']}
      <small class="muted">aktualisiert {new Date(data[svc.id + '._updated'] * 1000).toLocaleTimeString()}</small>
    {/if}
  </div>
{/each}

<style>
  .values { display: flex; flex-wrap: wrap; gap: 0.3rem; }
  .error { color: var(--danger); margin: 0 0 0.5rem; }
  .oauth { border: 1px dashed var(--accent); border-radius: 8px; padding: 0.6rem 0.8rem; margin-bottom: 0.6rem; }
  .oauth p { margin: 0 0 0.5rem; }
</style>
