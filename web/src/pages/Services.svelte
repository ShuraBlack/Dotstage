<script>
  import { Braces, CircleHelp, ExternalLink, Link, LinkOff, Pencil, Plus, RefreshCw, Trash } from '@lucide/svelte'
  import { untrack } from 'svelte'
  import SchemaForm from '../lib/SchemaForm.svelte'
  import { api } from '../lib/api.js'
  import { lang, t } from '../lib/i18n.js'
  import { markdown } from '../lib/markdown.js'
  import { byCategory, serviceCat, serviceMeta } from '../lib/meta.js'
  import { defaultsFor } from '../lib/schema.js'
  import { attempt, catalog, confirmDialog, copyText, notify, session } from '../lib/state.svelte.js'
  import Modal from '../lib/ui/Modal.svelte'

  let services = $state([])
  let data = $state({})
  let editing = $state(null) // working copy
  let isNew = $state(false)
  let adding = $state(false)
  let connecting = $state(null) // { id, redirect }
  let pasted = $state('')
  let now = $state(Date.now())
  let wanted = $state(null) // { id, type, back } from another page (e.g. the scene editor)

  async function load() {
    ;[services, data] = await Promise.all([api('/services'), api('/data')])
  }
  $effect(() => {
    untrack(() => { // taken once on arrival; must not re-run this effect
      wanted = session.addService
      session.addService = null
    })
    load().then(() => {
      if (!wanted) return
      if (wanted.type) startAdd(wanted.type)
      else adding = true // unknown type: pick one; the ID is preset when it opens
    })
    const t = setInterval(async () => { data = await api('/data'); now = Date.now() }, 4000)
    return () => clearInterval(t)
  })

  const schemaOf = (type) => catalog.types.services[type]
  // help text of a service type: a string or { en, de } (from the service class's `help`)
  const helpOf = (type) => {
    const h = schemaOf(type)?.['x-help']
    return typeof h === 'string' ? h : (h?.[lang] ?? h?.en ?? '')
  }
  const valuesOf = (id) =>
    Object.entries(data).filter(([k]) => k.startsWith(id + '.') && !k.slice(id.length + 1).startsWith('_'))
  const fmt = (v) => (typeof v === 'number' ? Math.round(v * 100) / 100 : typeof v === 'string' ? v : JSON.stringify(v))
  const ago = (ts) => {
    const s = Math.round(now / 1000 - ts)
    return s < 60 ? t('{n} s ago', { n: s }) : s < 3600 ? t('{n} min ago', { n: Math.round(s / 60) }) : t('{n} h ago', { n: Math.round(s / 3600) })
  }
  function stateOf(svc) {
    if (!svc.enabled) return ['', t('off')]
    if (svc._oauth && !svc._oauth.connected) return ['warn', t('not connected')]
    if (data[svc.id + '._error']) return ['err', t('error')]
    if (data[svc.id + '._updated']) return ['on', 'ok']
    return ['warn', t('waiting')]
  }

  function startAdd(type) {
    const used = new Set(services.map((s) => s.id))
    let id = wanted?.id ?? (type === 'google_calendar' ? 'calendar' : type) // the ID the scene uses
    for (let n = 2; used.has(id); n++) id = `${type}${n}`
    editing = { ...defaultsFor(schemaOf(type)), type, id }
    isNew = true
    adding = false
  }

  async function save() {
    const svc = $state.snapshot(editing)
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(svc.id)) return notify(t('ID: only letters, digits, - and _'), true)
    if (await attempt(() => api(`/services/${encodeURIComponent(svc.id)}`, { method: 'PUT', body: svc }), t('Saved'))) {
      editing = null
      if (wanted?.back && svc.id === wanted.id) location.hash = wanted.back // back to the scene
      else setTimeout(load, 1200)
      wanted = null
    }
  }

  async function remove(svc) {
    if (!(await confirmDialog({ title: t('Delete service?'), text: t('"{id}" and its data will be removed. Scenes using {placeholder} will then show "--".', { id: svc.id, placeholder: `{${svc.id}.…}` }), confirm: t('Delete'), danger: true }))) return
    await attempt(() => api(`/services/${svc.id}`, { method: 'DELETE' }), t('Deleted'))
    load()
  }

  async function refresh(id) {
    await attempt(() => api(`/services/${id}/refresh`, { method: 'POST' }), t('Updated'))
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
    const ok = await attempt(() => api(`/services/${connecting.id}/oauth/finish`, { method: 'POST', body: { url: pasted } }), t('Connected'))
    if (ok) {
      connecting = null
      load()
    }
  }
  async function disconnect(id) {
    await attempt(() => api(`/services/${id}/oauth/disconnect`, { method: 'POST' }), t('Disconnected'))
    load()
  }
  async function copyKey(key) {
    if (await copyText(`{${key}}`)) notify(t('{name} copied', { name: `{${key}}` }))
    else notify(t('Copy failed'), true)
  }
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Services</h1>
      <p>{t('Data sources for scenes. Placeholders like')} <span class="mono amber">{'{weather.temp}'}</span> {t('show their values.')}</p>
    </div>
    <button class="btn primary" onclick={() => { wanted = null; adding = true }}><Plus size={16} /> Service</button>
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
              <p class="dim small">{t('This source needs you to sign in with the provider.')}</p>
              <button class="btn primary sm" onclick={() => connect(svc)}><Link size={14} /> {t('Connect')}</button>
            {/if}
            <div class="values">
              {#each valuesOf(svc.id) as [k, v] (k)}
                <button class="value" onclick={() => copyKey(k)} title={t('Copy placeholder')}>
                  <span class="k">{k.slice(svc.id.length + 1)}</span><span class="v mono">{fmt(v)}</span>
                </button>
              {/each}
            </div>
          </div>
          <div class="foot">
            <span class="muted small">{data[svc.id + '._updated'] ? ago(data[svc.id + '._updated']) : t('no data yet')}</span>
            <span class="spacer"></span>
            {#if svc._oauth?.connected}
              <button class="btn icon sm ghost" title={t('Disconnect account')} onclick={() => disconnect(svc.id)}><LinkOff size={15} /></button>
            {/if}
            <button class="btn icon sm ghost" title={t('Fetch now')} onclick={() => refresh(svc.id)}><RefreshCw size={15} /></button>
            <button class="btn icon sm ghost" title={t('Edit')} onclick={() => { editing = structuredClone($state.snapshot(svc)); isNew = false }}><Pencil size={15} /></button>
            <button class="btn icon sm ghost" title={t('Delete')} onclick={() => remove(svc)}><Trash size={15} /></button>
          </div>
        </article>
      {/each}
    </div>
  {:else}
    <div class="empty">
      <Braces size={22} />
      <strong>{t('No data sources yet')}</strong>
      {t('Weather and System are a good start, neither needs an account.')}
      <button class="btn primary" onclick={() => { wanted = null; adding = true }}><Plus size={16} /> Service</button>
    </div>
  {/if}
</div>

<Modal bind:open={adding} title={t('Add service')} width="44rem">
  {#if wanted && !wanted.type}
    <p class="dim small want">{t('Which kind of service is "{id}"? It gets this ID so the scene finds it.', { id: wanted.id })}</p>
  {/if}
  {#each byCategory(Object.keys(catalog.types.services), serviceCat) as [cat, types], i (cat)}
    <h4 class="cat" class:first={i === 0}>{t(cat)}</h4>
    <div class="types">
      {#each types as type (type)}
        {@const m = serviceMeta(type, schemaOf(type))}
        <button class="type" onclick={() => startAdd(type)}>
          <span class="ico"><m.icon size={18} /></span>
          <span><strong>{m.label}</strong><small>{m.desc}</small></span>
        </button>
      {/each}
    </div>
  {/each}
</Modal>

<Modal open={!!editing} title={editing ? t(isNew ? 'Create {name}' : 'Edit {name}', { name: serviceMeta(editing.type).label }) : ''} width="36rem" onclose={() => { editing = null; wanted = null }}>
  {#if editing}
    {#if helpOf(editing.type)}
      <details class="help" open={isNew}>
        <summary><CircleHelp size={15} /> {t('How to set it up')}</summary>
        <div class="md">{@html markdown(helpOf(editing.type))}</div>
      </details>
    {/if}
    <label class="idfield">
      <span class="label">ID</span>
      <input class="input mono" bind:value={editing.id} disabled={!isNew} />
      <small class="muted">{t('Placeholder prefix, e.g.')} <span class="mono">{`{${editing.id || 'id'}.…}`}</span></small>
    </label>
    <SchemaForm schema={schemaOf(editing.type)} value={editing} skip={['type', 'id', '_oauth']} />
  {/if}
  {#snippet footer()}
    <button class="btn ghost" onclick={() => { editing = null; wanted = null }}>{t('Cancel')}</button>
    <button class="btn primary" onclick={save}>{t('Save')}</button>
  {/snippet}
</Modal>

<Modal open={!!connecting} title={t('Complete sign-in')} width="36rem" onclose={() => (connecting = null)}>
  {#if connecting}
    <ol class="steps">
      <li>{t('Sign in with the provider in the new tab and allow access.')}</li>
      <li>{t('Then a page opens that')} <b>{t('does not load')}</b> (<span class="mono">{connecting.redirect}</span>). {t('This is intended.')}</li>
      <li>{t('Copy the full address from the address bar and paste it here.')}</li>
    </ol>
    <!-- svelte-ignore a11y_autofocus -->
    <input class="input mono" placeholder={`${connecting.redirect}?code=…`} bind:value={pasted} autofocus />
  {/if}
  {#snippet footer()}
    <button class="btn ghost" onclick={() => connecting && connect({ id: connecting.id, _oauth: { redirect_uri: connecting.redirect } })}><ExternalLink size={14} /> {t('Open again')}</button>
    <button class="btn primary" disabled={!pasted} onclick={finish}>{t('Finish')}</button>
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
  p.err { color: var(--red); font-size: 0.85rem; margin: 0 0 0.6rem; }
  .small { font-size: 0.8rem; }
  .dim.small { margin: 0 0 0.5rem; }
  .want { margin-bottom: 1rem !important; }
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
  .cat { margin: 1.2rem 0 0.5rem; color: var(--text-2); font: 600 0.8rem var(--font-display); letter-spacing: 0.06em; text-transform: uppercase; }
  .cat.first { margin-top: 0; }
  .types { display: grid; grid-template-columns: repeat(auto-fill, minmax(12.5rem, 1fr)); gap: 0.5rem; }
  .type {
    display: flex; gap: 0.7rem; align-items: flex-start; padding: 0.7rem; text-align: left; cursor: pointer;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text);
  }
  .type:hover { border-color: var(--amber); box-shadow: var(--glow); }
  .type strong { display: block; font: 600 0.92rem var(--font-display); letter-spacing: 0.03em; }
  .type small { color: var(--muted); font-size: 0.78rem; }
  .idfield { display: grid; gap: 0.3rem; margin-bottom: 1rem; }
  .help {
    margin-bottom: 1rem; border: 1px solid rgba(255, 178, 36, 0.3); border-radius: var(--radius-sm);
    background: linear-gradient(180deg, rgba(255, 178, 36, 0.07), rgba(255, 178, 36, 0.02));
  }
  .help summary {
    display: flex; align-items: center; gap: 0.45rem; padding: 0.55rem 0.8rem; cursor: pointer; list-style: none;
    font: 600 0.78rem var(--font-display); letter-spacing: 0.08em; text-transform: uppercase; color: var(--amber);
  }
  .help summary::-webkit-details-marker { display: none; }
  .md { padding: 0 0.9rem 0.8rem; color: var(--text-2); font-size: 0.88rem; line-height: 1.55; }
  .md :global(p) { margin: 0 0 0.6rem; }
  .md :global(ul) { margin: 0 0 0.6rem; padding-left: 1.1rem; display: grid; gap: 0.3rem; }
  .md :global(:last-child) { margin-bottom: 0; }
  .md :global(a) { color: var(--amber); text-decoration: underline; text-underline-offset: 2px; }
  .md :global(strong) { color: var(--text); }
  .md :global(code) {
    font-family: var(--font-mono); font-size: 0.78em; padding: 0.05rem 0.3rem; border-radius: 4px;
    background: var(--inset); border: 1px solid var(--line); color: var(--amber-2); word-break: break-all;
  }
  .steps { margin: 0 0 1rem; padding-left: 1.2rem; display: grid; gap: 0.4rem; color: var(--text-2); }
</style>
