<script>
  import { Braces, ExternalLink, Link, LinkOff, Pencil, Plus, RefreshCw, Trash } from '@lucide/svelte'
  import SchemaForm from '../lib/SchemaForm.svelte'
  import { api } from '../lib/api.js'
  import { serviceMeta } from '../lib/meta.js'
  import { defaultsFor } from '../lib/schema.js'
  import { attempt, catalog, confirmDialog, notify } from '../lib/state.svelte.js'
  import Modal from '../lib/ui/Modal.svelte'

  let services = $state([])
  let data = $state({})
  let editing = $state(null) // working copy
  let isNew = $state(false)
  let adding = $state(false)
  let connecting = $state(null) // { id, redirect }
  let pasted = $state('')
  let now = $state(Date.now())

  async function load() {
    ;[services, data] = await Promise.all([api('/services'), api('/data')])
  }
  $effect(() => {
    load()
    const t = setInterval(async () => { data = await api('/data'); now = Date.now() }, 4000)
    return () => clearInterval(t)
  })

  const schemaOf = (type) => catalog.types.services[type]
  const valuesOf = (id) =>
    Object.entries(data).filter(([k]) => k.startsWith(id + '.') && !k.slice(id.length + 1).startsWith('_'))
  const fmt = (v) => (typeof v === 'number' ? Math.round(v * 100) / 100 : typeof v === 'string' ? v : JSON.stringify(v))
  const ago = (ts) => {
    const s = Math.round(now / 1000 - ts)
    return s < 60 ? `vor ${s} s` : s < 3600 ? `vor ${Math.round(s / 60)} min` : `vor ${Math.round(s / 3600)} h`
  }
  function stateOf(svc) {
    if (!svc.enabled) return ['', 'aus']
    if (svc._oauth && !svc._oauth.connected) return ['warn', 'nicht verbunden']
    if (data[svc.id + '._error']) return ['err', 'Fehler']
    if (data[svc.id + '._updated']) return ['on', 'ok']
    return ['warn', 'wartet']
  }

  function startAdd(type) {
    const used = new Set(services.map((s) => s.id))
    let id = type === 'google_calendar' ? 'calendar' : type
    for (let n = 2; used.has(id); n++) id = `${type}${n}`
    editing = { ...defaultsFor(schemaOf(type)), type, id }
    isNew = true
    adding = false
  }

  async function save() {
    const svc = $state.snapshot(editing)
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(svc.id)) return notify('ID: nur Buchstaben, Ziffern, - und _', true)
    if (await attempt(() => api(`/services/${encodeURIComponent(svc.id)}`, { method: 'PUT', body: svc }), 'Gespeichert')) {
      editing = null
      setTimeout(load, 1200)
    }
  }

  async function remove(svc) {
    if (!(await confirmDialog({ title: 'Service löschen?', text: `„${svc.id}“ und seine Daten werden entfernt. Szenen mit {${svc.id}.…} zeigen danach „--“.`, confirm: 'Löschen', danger: true }))) return
    await attempt(() => api(`/services/${svc.id}`, { method: 'DELETE' }), 'Gelöscht')
    load()
  }

  async function refresh(id) {
    await attempt(() => api(`/services/${id}/refresh`, { method: 'POST' }), 'Aktualisiert')
    load()
  }

  async function connect(svc) {
    const r = await attempt(() => api(`/services/${svc.id}/oauth/start`, { method: 'POST' }))
    if (!r) return
    window.open(r.url, '_blank', 'noopener')
    connecting = { id: svc.id, redirect: svc._oauth.redirect_uri }
    pasted = ''
  }
  async function finish() {
    const ok = await attempt(() => api(`/services/${connecting.id}/oauth/finish`, { method: 'POST', body: { url: pasted } }), 'Verbunden')
    if (ok) {
      connecting = null
      load()
    }
  }
  async function disconnect(id) {
    await attempt(() => api(`/services/${id}/oauth/disconnect`, { method: 'POST' }), 'Getrennt')
    load()
  }
  function copyKey(key) {
    navigator.clipboard?.writeText(`{${key}}`)
    notify(`{${key}} kopiert`)
  }
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Services</h1>
      <p>Datenquellen für Szenen. Ihre Werte stehen als Platzhalter wie <span class="mono amber">{'{weather.temp}'}</span> bereit.</p>
    </div>
    <button class="btn primary" onclick={() => (adding = true)}><Plus size={16} /> Service</button>
  </div>

  {#if services.length}
    <div class="grid stagger">
      {#each services as svc (svc.id)}
        {@const meta = serviceMeta(svc.type, schemaOf(svc.type))}
        {@const [led, text] = stateOf(svc)}
        <article class="panel card">
          <div class="panel-head">
            <span class="ico"><meta.icon size={17} /></span>
            <div class="title">
              <strong>{svc.id}</strong>
              <span class="muted">{meta.label}</span>
            </div>
            <span class="spacer"></span>
            <span class="state"><span class="led-dot {led}" class:pulse={led === 'on'}></span><span class="label">{text}</span></span>
          </div>
          <div class="panel-body">
            {#if data[svc.id + '._error']}<p class="err">{data[svc.id + '._error']}</p>{/if}
            {#if svc._oauth && !svc._oauth.connected}
              <p class="dim small">Diese Quelle braucht eine Anmeldung beim Anbieter.</p>
              <button class="btn primary sm" onclick={() => connect(svc)}><Link size={14} /> Verbinden</button>
            {/if}
            <div class="values">
              {#each valuesOf(svc.id) as [k, v] (k)}
                <button class="value" onclick={() => copyKey(k)} title="Platzhalter kopieren">
                  <span class="k">{k.slice(svc.id.length + 1)}</span><span class="v mono">{fmt(v)}</span>
                </button>
              {/each}
            </div>
          </div>
          <div class="foot">
            <span class="muted small">{data[svc.id + '._updated'] ? ago(data[svc.id + '._updated']) : 'noch keine Daten'}</span>
            <span class="spacer"></span>
            {#if svc._oauth?.connected}
              <button class="btn icon sm ghost" title="Anmeldung trennen" onclick={() => disconnect(svc.id)}><LinkOff size={15} /></button>
            {/if}
            <button class="btn icon sm ghost" title="Jetzt abrufen" onclick={() => refresh(svc.id)}><RefreshCw size={15} /></button>
            <button class="btn icon sm ghost" title="Bearbeiten" onclick={() => { editing = structuredClone($state.snapshot(svc)); isNew = false }}><Pencil size={15} /></button>
            <button class="btn icon sm ghost" title="Löschen" onclick={() => remove(svc)}><Trash size={15} /></button>
          </div>
        </article>
      {/each}
    </div>
  {:else}
    <div class="empty">
      <Braces size={22} />
      <strong>Noch keine Datenquellen</strong>
      Wetter und System sind ein guter Anfang, beide ohne Anmeldung.
      <button class="btn primary" onclick={() => (adding = true)}><Plus size={16} /> Service</button>
    </div>
  {/if}
</div>

<Modal bind:open={adding} title="Service hinzufügen" width="44rem">
  <div class="types">
    {#each Object.keys(catalog.types.services) as type (type)}
      {@const m = serviceMeta(type, schemaOf(type))}
      <button class="type" onclick={() => startAdd(type)}>
        <span class="ico"><m.icon size={18} /></span>
        <span><strong>{m.label}</strong><small>{m.desc}</small></span>
      </button>
    {/each}
  </div>
</Modal>

<Modal open={!!editing} title={editing ? `${serviceMeta(editing.type).label}${isNew ? ' anlegen' : ' bearbeiten'}` : ''} width="36rem" onclose={() => (editing = null)}>
  {#if editing}
    <label class="idfield">
      <span class="label">ID</span>
      <input class="input mono" bind:value={editing.id} disabled={!isNew} />
      <small class="muted">Präfix der Platzhalter, z. B. <span class="mono">{`{${editing.id || 'id'}.…}`}</span></small>
    </label>
    <SchemaForm schema={schemaOf(editing.type)} value={editing} skip={['type', 'id', '_oauth']} />
  {/if}
  {#snippet footer()}
    <button class="btn ghost" onclick={() => (editing = null)}>Abbrechen</button>
    <button class="btn primary" onclick={save}>Speichern</button>
  {/snippet}
</Modal>

<Modal open={!!connecting} title="Anmeldung abschließen" width="36rem" onclose={() => (connecting = null)}>
  {#if connecting}
    <ol class="steps">
      <li>Im neuen Tab beim Anbieter anmelden und den Zugriff erlauben.</li>
      <li>Danach öffnet sich eine Seite, die <b>nicht lädt</b> (<span class="mono">{connecting.redirect}</span>). Das ist so gewollt.</li>
      <li>Die komplette Adresse aus der Adresszeile kopieren und hier einfügen.</li>
    </ol>
    <!-- svelte-ignore a11y_autofocus -->
    <input class="input mono" placeholder={`${connecting.redirect}?code=…`} bind:value={pasted} autofocus />
  {/if}
  {#snippet footer()}
    <button class="btn ghost" onclick={() => connecting && connect({ id: connecting.id, _oauth: { redirect_uri: connecting.redirect } })}><ExternalLink size={14} /> Erneut öffnen</button>
    <button class="btn primary" disabled={!pasted} onclick={finish}>Abschließen</button>
  {/snippet}
</Modal>

<style>
  .amber { color: var(--amber); }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(21rem, 1fr)); gap: 1rem; align-items: start; }
  .card { display: flex; flex-direction: column; }
  .ico { display: grid; place-items: center; width: 2rem; height: 2rem; flex: none; border-radius: 6px; background: var(--amber-dim); color: var(--amber); }
  .title { display: grid; line-height: 1.2; }
  .title strong { font: 600 1rem var(--font-display); letter-spacing: 0.03em; }
  .title .muted { font-size: 0.8rem; }
  .state { display: flex; align-items: center; gap: 0.4rem; }
  .err { color: var(--red); font-size: 0.85rem; margin: 0 0 0.6rem; }
  .small { font-size: 0.8rem; }
  .dim.small { margin: 0 0 0.5rem; }
  .values { display: grid; grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr)); gap: 0.35rem; }
  .value {
    display: grid; gap: 0.1rem; padding: 0.4rem 0.55rem; text-align: left; cursor: copy;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text);
  }
  .value:hover { border-color: var(--amber); }
  .k { font-size: 0.72rem; color: var(--muted); }
  .v { color: var(--amber); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .foot { display: flex; align-items: center; gap: 0.2rem; padding: 0.4rem 0.6rem 0.5rem 1rem; border-top: 1px solid var(--line); }
  .spacer { flex: 1; }
  .types { display: grid; grid-template-columns: repeat(auto-fill, minmax(12.5rem, 1fr)); gap: 0.5rem; }
  .type {
    display: flex; gap: 0.7rem; align-items: flex-start; padding: 0.7rem; text-align: left; cursor: pointer;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text);
  }
  .type:hover { border-color: var(--amber); box-shadow: var(--glow); }
  .type strong { display: block; font: 600 0.92rem var(--font-display); letter-spacing: 0.03em; }
  .type small { color: var(--muted); font-size: 0.78rem; }
  .idfield { display: grid; gap: 0.3rem; margin-bottom: 1rem; }
  .steps { margin: 0 0 1rem; padding-left: 1.2rem; display: grid; gap: 0.4rem; color: var(--text-2); }
</style>
