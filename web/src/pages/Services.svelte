<script>
  import { Braces, ChevronDown, Layers, CircleHelp, ExternalLink, Link, LinkOff, Pencil, Plus, RefreshCw, Trash } from '@lucide/svelte'
  import { untrack } from 'svelte'
  import SchemaForm from '../lib/SchemaForm.svelte'
  import { api } from '../lib/api.js'
  import { lang, t } from '../lib/i18n.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { markdown } from '../lib/markdown.js'
  import { byCategory, fieldsFor, serviceCat, serviceMeta } from '../lib/meta.js'
  import { neededServices } from '../lib/needs.js'
  import { poll } from '../lib/poll.js'
  import { defaultsFor } from '../lib/schema.js'
  import { attempt, catalog, confirmDialog, copyText, guardLeave, notify, session } from '../lib/state.svelte.js'
  import { focus } from '../lib/util.js'
  import ColorInput from '../lib/ui/ColorInput.svelte'
  import Modal from '../lib/ui/Modal.svelte'
  import SaveInfo from '../lib/ui/SaveInfo.svelte'
  import Segmented from '../lib/ui/Segmented.svelte'
  import Toggle from '../lib/ui/Toggle.svelte'

  let { path } = $props() // /services or /services/problems
  let services = $state([])
  let data = $state({})
  let editing = $state(null) // working copy
  let editStart = '' // the working copy as it was opened
  let isNew = $state(false)
  let origId = '' // ID of the service being edited; a different one renames it
  let adding = $state(false)
  let typeQuery = $state('')
  $effect(() => { if (adding) typeQuery = '' })
  let connecting = $state(null) // { id, redirect }
  let pasted = $state('')
  let now = $state(Date.now())
  let wanted = $state(null) // { id, type, back } from another page (e.g. the scene editor)
  let scenes = $state({})
  let query = $state('')
  let show = $derived(path === '/services/problems' ? 'problem' : 'all') // the buttons change it too
  let open = $state(new Set())

  // global values: {global.<name>} in every scene; colors also in every color field
  const HEX = /^#[0-9a-f]{3,8}$/i
  const toRows = (g) => Object.entries(g).map(([name, value]) => ({ name, value: String(value), color: HEX.test(String(value)) }))
  let globals = $state([])
  let globalsSaved = $state('')
  $effect(() => { api('/globals').then((g) => { globals = toRows(g); globalsSaved = JSON.stringify(globals) }) })
  const globalsSnap = $derived(JSON.stringify(globals))
  const globalsDirty = $derived(!!globalsSaved && globalsSnap !== globalsSaved)
  const globalsProblem = $derived.by(() => {
    const names = globals.map((g) => g.name.trim())
    if (names.some((n) => !/^[A-Za-z0-9_-]{1,40}$/.test(n))) return t('Names: letters, digits, - and _ only')
    return new Set(names).size === names.length ? '' : t('Every name only once')
  })
  let globalsError = $state('')
  const editDirty = () => !!editing && JSON.stringify(editing) !== editStart
  guardLeave(() => editDirty() || (globalsDirty && (globalsProblem || globalsError))) // globals: only what cannot be saved
  function addGlobal(color) {
    const used = new Set(globals.map((g) => g.name))
    let name = color ? 'color' : 'value'
    for (let n = 2; used.has(name); n++) name = `${color ? 'color' : 'value'}${n}`
    globals.push({ name, value: color ? '#ffb224' : '', color })
  }
  let undos = [] // closes the open "removed" messages when the page is left
  function removeGlobal(i) {
    const [g] = globals.splice(i, 1)
    undos.push(notify(t('"{name}" removed', { name: g.name }), false, { label: t('Undo'), run: () => globals.splice(i, 0, g) }))
  }
  // every change is saved by itself, a moment after the last one (like the playlist)
  async function saveGlobals() {
    const sent = globalsSnap
    const body = Object.fromEntries(globals.map((g) => [g.name.trim(), /^-?(0|[1-9]\d*)(\.\d+)?$/.test(g.value.trim()) ? Number(g.value) : g.value]))
    try {
      catalog.globals = await api('/globals', { method: 'PUT', body })
      globalsSaved = sent
      globalsError = ''
    } catch (e) {
      globalsError = e.message
    }
  }
  $effect(() => {
    if (globalsSnap && (!globalsDirty || globalsProblem)) return // reads the text: every change starts the wait again
    const timer = setTimeout(saveGlobals, 600)
    return () => clearTimeout(timer)
  })
  $effect(() => () => { undos.forEach((close) => close()); if (globalsDirty && !globalsProblem) saveGlobals() }) // leaving the page

  async function load() {
    ;[services, data, scenes] = await Promise.all([api('/services'), api('/data'), api('/scenes')])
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
    return poll(async () => { data = await api('/data'); now = Date.now() }, 4000)
  })

  const schemaOf = (type) => catalog.types.services[type]
  // help text of a service type: a string or { en, de } (from the service class's `help`)
  const helpOf = (type) => {
    const h = schemaOf(type)?.['x-help']
    return typeof h === 'string' ? h : (h?.[lang] ?? h?.en ?? '')
  }
  const valuesOf = (id) =>
    Object.entries(data).filter(([k]) => k.startsWith(id + '.') && !k.slice(id.length + 1).startsWith('_'))
  // a running value (e.g. a song's position, see nodes.base.running) shows where it is now
  const live = (v) => (v && typeof v === 'object' && 'rate' in v && 'at' in v
    ? Math.min(v.from + (Date.now() / 1000 - v.at) * v.rate, v.max ?? Infinity) : v)
  const fmt = (v) => { v = live(v); return typeof v === 'number' ? Math.round(v * 100) / 100 : typeof v === 'string' ? v : typeof v === 'boolean' ? (v ? t('yes') : t('no')) : JSON.stringify(v) }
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

  const problem = (s) => s.enabled && (!!data[s.id + '._error'] || (s._oauth && !s._oauth.connected))
  const shownTypes = $derived(Object.keys(catalog.types.services).filter((type) => {
    const q = typeQuery.trim().toLowerCase()
    const m = serviceMeta(type)
    return !q || [type, m.label, m.desc, serviceCat(type)].some((x) => x?.toLowerCase().includes(q))
  }))
  const byId = $derived(Object.fromEntries(services.map((s) => [s.id, s])))
  const shown = $derived(services.filter((s) => {
    if (show === 'problem' ? !problem(s) : show === 'off' ? s.enabled : false) return false
    const q = query.trim().toLowerCase()
    return !q || [s.id, s.type, serviceMeta(s.type).label].some((x) => x?.toLowerCase().includes(q))
  }))
  // scene names per service id, from what the scenes read
  const usedBy = $derived.by(() => {
    const out = {}
    for (const [sid, sc] of Object.entries(scenes)) {
      for (const id of neededServices(sc, catalog.types.nodes)) (out[id] ??= []).push(sc.name || sid)
    }
    return out
  })
  // the first few plain values, as a one-line summary
  const summary = (id) => valuesOf(id)
    .filter(([k, v]) => v !== '' && v !== null && typeof v !== 'object' && !/^#[0-9a-f]{3,8}$/i.test(String(v)) && !k.endsWith('color'))
    .slice(0, 3).map(([k, v]) => [k.slice(id.length + 1), v])
  function toggleOpen(id) {
    const next = new Set(open)
    next.has(id) ? next.delete(id) : next.add(id)
    open = next
  }
  async function setEnabled(svc, on) {
    const body = { ...$state.snapshot(svc), enabled: on }
    if (await attempt(() => api(`/services/${encodeURIComponent(svc.id)}`, { method: 'PUT', body }), on ? t('Switched on') : t('Switched off'))) load()
  }

  function openEditor(svc) {
    editing = svc
    editStart = JSON.stringify(svc)
  }
  async function mayCloseEditor() {
    document.activeElement?.blur() // numbers and lists take over their text on leaving the field
    return !editDirty() || confirmDialog({
      title: t('Discard changes?'), text: t('The changes to this service are not saved.'), confirm: t('Discard'), danger: true,
    })
  }
  function closeEditor() {
    editing = null
    wanted = null
  }

  function startAdd(type) {
    const used = new Set(services.map((s) => s.id))
    let id = wanted?.id ?? (type === 'google_calendar' ? 'calendar' : type) // the ID the scene uses
    for (let n = 2; used.has(id); n++) id = `${type}${n}`
    openEditor({ ...defaultsFor(schemaOf(type)), type, id })
    isNew = true
    adding = false
  }

  async function save() {
    const svc = $state.snapshot(editing)
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(svc.id)) return notify(t('ID: only letters, digits, - and _'), true)
    const renaming = !isNew && svc.id !== origId
    if ((isNew || renaming) && byId[svc.id]) return notify(t('A service with the ID "{id}" exists already', { id: svc.id }), true)
    if (renaming) {
      const n = (usedBy[origId] ?? []).length
      if (!(await confirmDialog({
        title: t('Change ID?'), confirm: t('Change ID'),
        text: t('"{old}" becomes "{new}". Scenes ({n}) and playlists that use it are adapted, e.g. {placeholder}.', { old: origId, new: svc.id, n, placeholder: `{${svc.id}.…}` }),
      }))) return
    }
    // saved under the old ID first: the rename then also adapts what this service says about itself
    if (await attempt(() => api(`/services/${encodeURIComponent(renaming ? origId : svc.id)}`, { method: 'PUT', body: svc }), t('Saved'))) {
      if (renaming) {
        const r = await attempt(() => api(`/services/${encodeURIComponent(origId)}/rename`, { method: 'POST', body: { id: svc.id } }))
        if (!r) return
        if (r.scenes.length || r.playlists.length) notify(t('Adapted: {n} scenes, {m} playlists', { n: r.scenes.length, m: r.playlists.length }))
      }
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
  const copyKey = (key) => copyText(`{${key}}`, `{${key}}`)
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Services <HelpButton doc="using/web-interface.md#services" /></h1>
      <p>{t('Data sources for scenes. Placeholders like')} <span class="mono amber">{'{weather.temp}'}</span> {t('show their values.')}</p>
    </div>
    <button class="btn primary" onclick={() => { wanted = null; adding = true }}><Plus size={16} /> Service</button>
  </div>

  <section class="panel globals">
    <div class="panel-head">
      <span class="label">{t('Global values')}</span>
      <span class="muted ghint">{t('Your own colors and texts for all scenes:')} <span class="mono">{'{global.name}'}</span></span>
      <span class="spacer"></span>
      <button class="btn sm ghost" onclick={() => addGlobal(true)}><Plus size={14} /> {t('Color')}</button>
      <button class="btn sm ghost" onclick={() => addGlobal(false)}><Plus size={14} /> {t('Value')}</button>
      {#if globals.length || globalsDirty}<SaveInfo problem={globalsProblem} error={globalsError} busy={globalsDirty} />{/if}
    </div>
    {#if globals.length}
      <div class="panel-body grid-g">
        {#each globals as g, i (i)}
          <div class="g">
            <input class="input mono gname" bind:value={g.name} aria-label={t('Name')} />
            <div class="gval">
              {#if g.color}<ColorInput bind:value={g.value} />{:else}<input class="input" bind:value={g.value} placeholder={t('Text or number')} />{/if}
            </div>
            <button class="btn icon sm ghost" title={t('Copy placeholder')} onclick={() => copyKey(`global.${g.name}`)}><Braces size={14} /></button>
            <button class="btn icon sm ghost" title={t('Delete')} onclick={() => removeGlobal(i)}><Trash size={14} /></button>
          </div>
        {/each}
      </div>
    {/if}
  </section>

  {#if services.length}
    <div class="tools sticky-tools">
      <input class="input search" type="search" bind:value={query} placeholder={t('Search…')} aria-label={t('Search…')} />
      <Segmented size="sm" bind:value={show} options={[
        { value: 'all', label: `${t('All')} ${services.length}` },
        { value: 'problem', label: `${t('Problems')} ${services.filter(problem).length}` },
        { value: 'off', label: `${t('Off')} ${services.filter((s) => !s.enabled).length}` },
      ]} />
    </div>

    {#each byCategory(shown.map((s) => s.id), (id) => serviceCat(byId[id].type)) as [cat, ids] (cat)}
      <h4 class="cat">{t(cat)}</h4>
      <div class="panel list">
        {#each ids as id (id)}
          {const svc = $derived(byId[id])}
          {const meta = $derived(serviceMeta(svc.type, schemaOf(svc.type)))}
          {const [led, text] = $derived(stateOf(svc))}
          {const err = $derived(data[svc.id + '._error'])}
          {const users = $derived(usedBy[svc.id] ?? [])}
          <div class={['svc', { off: !svc.enabled }]}>
            <div class="row">
              <span class="ico"><meta.icon size={17} /></span>
              <button class="info" onclick={() => toggleOpen(svc.id)} aria-expanded={open.has(svc.id)}>
                <span class="title"><strong>{svc.id}</strong><span class="muted">{meta.label}</span></span>
                {#if err}
                  <span class="err">{err}</span>
                {:else if summary(svc.id).length}
                  <span class="sum">{#each summary(svc.id) as [k, v], i}{#if i}<span class="sep">·</span>{/if}<span class="k">{k}</span><span class="mono">{fmt(v)}</span>{/each}</span>
                {/if}
              </button>
              <span class="state" title={data[svc.id + '._updated'] ? ago(data[svc.id + '._updated']) : t('no data yet')}>
                <span class={['led-dot', led, { pulse: led === 'on' }]}></span><span class="label">{text}</span>
                <small class="muted">{data[svc.id + '._updated'] ? ago(data[svc.id + '._updated']) : ''}</small>
              </span>
              <span class={['used chip', { unused: !users.length }]} title={users.join(', ') || t('No scene uses it yet')}>
                <Layers size={12} /><span class="n">{users.length}</span><span class="word">{users.length === 1 ? t('scene') : t('scenes')}</span>
              </span>
              <span class="acts">
                {#if svc._oauth && !svc._oauth.connected}
                  <button class="btn primary sm" onclick={() => connect(svc)}><Link size={14} /> {t('Connect')}</button>
                {/if}
                {#if svc._oauth?.connected}
                  <button class="btn icon sm ghost" title={t('Disconnect account')} onclick={() => disconnect(svc.id)}><LinkOff size={15} /></button>
                {/if}
                <button class="btn icon sm ghost" title={t('Fetch now')} disabled={!svc.enabled} onclick={() => refresh(svc.id)}><RefreshCw size={15} /></button>
                <button class="btn icon sm ghost" title={t('Edit')} onclick={() => { openEditor(structuredClone($state.snapshot(svc))); isNew = false; origId = svc.id }}><Pencil size={15} /></button>
                <button class="btn icon sm ghost" title={t('Delete')} onclick={() => remove(svc)}><Trash size={15} /></button>
                <Toggle checked={svc.enabled} onchange={(on) => setEnabled(svc, on)} label={t('Active')} />
                <button class={['btn icon sm ghost chev', { up: open.has(svc.id) }]} title={t('All values')} onclick={() => toggleOpen(svc.id)}><ChevronDown size={16} /></button>
              </span>
            </div>
            {#if open.has(svc.id)}
              <div class="values">
                {#each valuesOf(svc.id) as [k, v] (k)}
                  <button class="value" onclick={() => copyKey(k)} title={`{${k}} = ${fmt(v)}
${t('Copy placeholder')}`}>
                    <!-- long names (Home Assistant entities) wrap after . and _ instead of running out -->
                    <span class="k">{#each k.slice(svc.id.length + 1).split(/(?<=[._])/) as part, i (i)}{part}<wbr />{/each}</span><span class="v mono">{fmt(v)}</span>
                  </button>
                {:else}
                  <span class="muted small">{t('no data yet')}</span>
                {/each}
              </div>
            {/if}
          </div>
        {/each}
      </div>
    {:else}
      <p class="muted">{t('No services match.')}</p>
    {/each}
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
  <div class="tsearch">
    <input class="input search" type="search" bind:value={typeQuery} placeholder={t('Search…')} aria-label={t('Search…')} {@attach focus} />
  </div>
  {#each byCategory(shownTypes, serviceCat) as [cat, types], i (cat)}
    <h4 class={['cat', { first: i === 0 }]}>{t(cat)}</h4>
    <div class="types">
      {#each types as type (type)}
        {const m = $derived(serviceMeta(type, schemaOf(type)))}
        <button class="type" onclick={() => startAdd(type)}>
          <span class="ico"><m.icon size={18} /></span>
          <span><strong>{m.label}</strong><small>{m.desc}</small></span>
        </button>
      {/each}
    </div>
  {:else}
    <p class="muted">{t('No matches')}</p>
  {/each}
</Modal>

<Modal open={!!editing} title={editing ? t(isNew ? 'Create {name}' : 'Edit {name}', { name: serviceMeta(editing.type).label }) : ''} width="36rem" mayClose={mayCloseEditor} onclose={closeEditor}>
  {#if editing}
    {#if helpOf(editing.type)}
      <details class="help" open={isNew}>
        <summary><CircleHelp size={15} /> {t('How to set it up')}</summary>
        <div class="md">{@html markdown(helpOf(editing.type))}</div>
      </details>
    {/if}
    <label class="idfield">
      <span class="label">ID</span>
      <input class="input mono" bind:value={editing.id} />
      <small class="muted">{t('Placeholder prefix, e.g.')} <span class="mono">{`{${editing.id || 'id'}.…}`}</span></small>
    </label>
    <SchemaForm schema={schemaOf(editing.type)} value={editing} fields={fieldsFor(editing.type)} skip={['type', 'id', '_oauth']} />
  {/if}
  {#snippet footer()}
    <button class="btn ghost" onclick={async () => (await mayCloseEditor()) && closeEditor()}>{t('Cancel')}</button>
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
  .tools { display: flex; flex-wrap: wrap; gap: 0.7rem; align-items: center; margin-bottom: 0.4rem; }
  .globals { margin-bottom: 1.2rem; }
  .globals .panel-head { flex-wrap: wrap; }
  .ghint { font-size: 0.82rem; }
  .grid-g { display: grid; grid-template-columns: repeat(auto-fill, minmax(22rem, 1fr)); gap: 0.5rem 1rem; }
  .g { display: flex; align-items: center; gap: 0.4rem; }
  .gname { width: 8.5rem; flex: none; }
  .gval { flex: 1; min-width: 0; }
  .search { width: 16rem; max-width: 100%; }
  .list { padding: 0; overflow: hidden; }
  .svc + .svc { border-top: 1px solid var(--line); }
  .svc.off .ico, .svc.off .info { opacity: 0.55; }
  .row { display: flex; align-items: center; gap: 0.9rem; padding: 0.7rem 0.8rem 0.7rem 1rem; }
  .info {
    flex: 1; min-width: 0; display: grid; gap: 0.15rem; padding: 0; text-align: left; cursor: pointer;
    background: none; border: 0; color: inherit; font: inherit;
  }
  .info .title { display: flex; align-items: baseline; gap: 0.6rem; flex-wrap: wrap; }
  .sum, .info .err { font-size: 0.84rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .sum { color: var(--text-2); }
  .sum .k { color: var(--muted); margin-right: 0.3rem; }
  .sum .sep { margin: 0 0.45rem; color: var(--line-2); }
  .sum .mono { color: var(--amber); }
  .info .err { color: var(--red); }
  .state { display: flex; align-items: center; gap: 0.4rem; width: 9.5rem; flex: none; }
  .state small { font-size: 0.75rem; }
  .used { flex: none; display: inline-flex; align-items: center; gap: 0.3rem; min-width: 6.2rem; justify-content: center; }
  .used.unused { opacity: 0.5; }
  .acts { display: flex; align-items: center; gap: 0.2rem; flex: none; }
  .chev :global(svg) { transition: transform 0.15s; }
  .chev.up :global(svg) { transform: rotate(180deg); }
  .svc .values { padding: 0 1rem 0.9rem 4.1rem; }
  .ico { display: grid; place-items: center; width: 2rem; height: 2rem; flex: none; border-radius: 6px; background: var(--amber-dim); color: var(--amber); }
  .title { display: grid; line-height: 1.2; }
  .title strong { font: 600 1rem var(--font-display); letter-spacing: 0.03em; }
  .title .muted { font-size: 0.8rem; }
  .small { font-size: 0.8rem; }
  .dim.small { margin: 0 0 0.5rem; }
  .want { margin-bottom: 1rem !important; }
  .values { display: grid; grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr)); gap: 0.35rem; }
  .value {
    display: grid; grid-template-rows: 1fr auto; gap: 0.1rem; min-width: 0; /* values line up at the bottom */ padding: 0.4rem 0.55rem; text-align: left; cursor: copy;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text);
  }
  .value:hover { border-color: var(--amber); }
  .k { font-size: 0.72rem; color: var(--muted); overflow-wrap: anywhere; }
  .v { color: var(--amber); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  @media (max-width: 800px) {
    .row { flex-wrap: wrap; row-gap: 0.4rem; }
    .info { flex-basis: calc(100% - 3.2rem); }
    .state { width: auto; }
    .state small, .used .word { display: none; }
    .used { min-width: 0; }
    .acts { margin-left: auto; }
    .svc .values { padding-left: 1rem; }
  }
  .spacer { flex: 1; }
  .cat.first { margin-top: 0; }
  /* stays at the top while the types scroll (-1.1rem = the modal's padding) */
  .tsearch { position: sticky; top: -1.1rem; z-index: 1; padding: 0.5rem 0; margin-bottom: 0.6rem; background: var(--panel); }
  .tsearch .search { width: 100%; }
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
