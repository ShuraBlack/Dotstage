<script>
  import { Bell, ChevronRight, Cpu, Download, ListOrdered, Pencil, Send, Sunrise, Trash, Zap } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import { poll } from '../lib/poll.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { appsOf, modMeta, serviceMeta } from '../lib/meta.js'
  import { attempt, catalog, session } from '../lib/state.svelte.js'
  import FirstSteps from '../lib/FirstSteps.svelte'
  import Matrix from '../lib/ui/Matrix.svelte'

  let scenes = $state({})
  let notes = $state([])
  let data = $state({})
  let services = $state([])
  let playlists = $state(null)
  let update = $state(null)
  let mem = $state(null)
  let cpu = $state(null)
  let query = $state('')
  // live data: one card per service, opened ones show all values (kept per browser)
  let opened = $state(new Set(JSON.parse(localStorage.getItem('dotstage.dash.open') ?? '[]')))
  function toggle(svc) {
    opened.has(svc) ? opened.delete(svc) : opened.add(svc)
    opened = new Set(opened)
    localStorage.setItem('dotstage.dash.open', JSON.stringify([...opened]))
  }

  async function load() {
    [scenes, notes, data, services, playlists] = await Promise.all(
      ['/scenes', '/notifications', '/data', '/services', '/playlists'].map((p) => api(p)))
  }
  const loadSystem = async () => { [mem, cpu] = await Promise.all([api('/system/memory'), api('/system/cpu')]) }
  $effect(() => {
    attempt(load)
    attempt(loadSystem)
    attempt(async () => { update = await api('/update') })
    const stops = [
      poll(async () => { [notes, data] = await Promise.all([api('/notifications'), api('/data')]) }, 5000),
      poll(loadSystem, 10000), // the server takes a value every 10 s
    ]
    return () => stops.forEach((stop) => stop())
  })

  // the tiles next to the matrix: [icon, label, value, detail, link, state]
  const tiles = $derived.by(() => {
    const out = []
    const active = playlists?.playlists.find((p) => p.id === playlists.active)
    out.push([ListOrdered, 'Playlist', st?.playlist ?? '–', t('{n} scenes', { n: active?.count || Object.keys(scenes).length }), '#/playlist'])
    const on = services.filter((s) => s.enabled)
    const bad = on.filter((s) => data[`${s.id}._error`] || (s._oauth && !s._oauth.connected)).map((s) => s.id)
    out.push([Zap, 'Services', t('{n} active', { n: on.length }), bad.length ? t('Problem: {names}', { names: bad.join(', ') }) : t('no problems'),
      bad.length ? '#/services/problems' : '#/services', bad.length ? 'err' : ''])
    const now = cpu?.history.at(-1)
    if (now && mem?.total) { // only on the Pi
      const load = Math.round(now[1].reduce((a, v) => a + v, 0) / now[1].length)
      const low = cpu.undervoltage.now
      out.push([Cpu, 'System', `CPU ${load} %${now[2] != null ? ` · ${Math.round(now[2])} °C` : ''}`,
        low ? t('Undervoltage right now') : `${t('RAM')} ${Math.round(mem.history.at(-1)?.[1] ?? 0)} %`, '#/settings/maintenance', low ? 'err' : ''])
    }
    if (st?.sun) out.push([Sunrise, t('Sun times'), `${st.sun.sunrise} – ${st.sun.sunset}`, t('at your place'), '#/settings/display/display'])
    if (update?.available) out.push([Download, 'Update', `v${update.latest}`, t('ready to install'), '#/settings/maintenance', 'new'])
    return out
  })

  const groups = $derived.by(() => {
    const out = {}
    for (const [k, v] of Object.entries(data)) {
      const [svc, ...rest] = k.split('.')
      const key = rest.join('.')
      if (svc === 'notify' || (key !== '_error' && (key.startsWith('_') || typeof v === 'object'))) continue
      out[svc] ??= []
      if (key !== '_error') out[svc].push([key, v])
    }
    const q = query.trim().toLowerCase()
    return Object.entries(out).filter(([svc, values]) => !q || svc.toLowerCase().includes(q)
      || values.some(([k, v]) => k.toLowerCase().includes(q) || String(v).toLowerCase().includes(q)))
  })
  const total = $derived(new Set(Object.keys(data).map((k) => k.split('.')[0]).filter((s) => s !== 'notify')).size)
  // closed cards: the first values that say something
  const first = (values) => values.filter(([k, v]) => v !== '' && !k.endsWith('color')).slice(0, 4)
  const types = $derived(Object.fromEntries(services.map((s) => [s.id, s.type]))) // for the icon
  const fmt = (v) => (typeof v === 'number' ? Math.round(v * 10) / 10 : typeof v === 'boolean' ? (v ? t('yes') : t('no')) : v)
  const st = $derived(session.status)
  const noData = t('No data sources. Add one under {link}.').split('{link}')
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>{t('Overview')} <HelpButton doc="using/web-interface.md#overview" /></h1>
    </div>
  </div>

  {#if playlists}<FirstSteps {scenes} {services} />{/if}<!-- once everything is loaded -->

  <div class="layout stagger" style:--ratio={(st?.display.width ?? 64) / (st?.display.height ?? 32)}>
    <section class="panel hero">
      <div class="panel-head">
        <span class="label">Matrix</span>
        <span class="chip">{st?.display.width}×{st?.display.height}</span>
        {#if st?.display.backend === 'preview'}<span class="chip">{t('Preview')}</span>{/if}
        <span class="spacer"></span>
        {#if st?.current}<a class="btn sm ghost" href={`#/scenes/${encodeURIComponent(st.current)}`} title={t('Edit')} aria-label={t('Edit')}><Pencil size={14} /> <span class="word">{t('Edit')}</span></a>{/if}
      </div>
      <div class="panel-body"><Matrix /></div>
    </section>

    <div class="side">
      <div class="tiles">
        {#each tiles as [Icon, label, value, detail, href, state] (label)}
          <a class={['tile', state]} {href}>
            <span class="label"><Icon size={14} /> {label}</span>
            <strong>{value}</strong>
            <small title={detail}>{detail}</small>
          </a>
        {/each}
      </div>
      <section class="panel messages">
        <div class="panel-head">
          <span class="label">{t('Notifications')}</span>
          {#if notes.length}<span class="chip">{notes.length}</span>{/if}
          <span class="spacer"></span>
          <a class="btn sm ghost" href="#/settings/network/notify" title={t('Send')} aria-label={t('Send')}><Send size={14} /> <span class="word">{t('Send')}</span></a>
          {#if notes.length}
            <button class="btn icon sm ghost" title={t('Clear all')} aria-label={t('Clear all')}
              onclick={() => attempt(async () => { await api('/notifications', { method: 'DELETE' }); notes = [] })}><Trash size={14} /></button>
          {/if}
        </div>
        <div class="notes">
          {#each notes as n (n.id)}
            <div class="note" style:--c={n.color}>
              <span class="mono muted">{n.time}</span>
              <div><strong>{n.title}</strong>{#if n.text}<p>{n.text}</p>{/if}</div>
            </div>
          {:else}
            <div class="quiet"><Bell size={15} /> {t('No messages')}</div>
          {/each}
        </div>
      </section>
      {#if appsOf(catalog.mods).length}
        <section class="panel appcard">
          <div class="panel-head"><span class="label">Apps</span></div>
          <div class="panel-body apps">
            {#each appsOf(catalog.mods) as m (m.name)}
              {const meta = $derived(modMeta(m.name))}
              <a class="app" href={m.page}>
                <span class="ico"><meta.icon size={18} /></span>
                <span><strong>{meta.app}</strong>{#if meta.page}<small>{meta.page}</small>{/if}</span>
              </a>
            {/each}
          </div>
        </section>
      {/if}
    </div>

    <section class="panel live">
      <div class="panel-head">
        <span class="label">{t('Live data')}</span>
        {#if total}<span class="chip">{total}</span>{/if}
        <span class="spacer"></span>
        {#if total > 5}
          <input class="input search" type="search" bind:value={query} placeholder={t('Search…')} aria-label={t('Search…')} />
        {/if}
      </div>
      <div class="data">
        {#each groups as [svc, values] (svc)}
          {const Icon = $derived(serviceMeta(types[svc]).icon)}
          {const open = $derived(opened.has(svc) || (query.trim() !== '' && groups.length <= 3))}
          {const error = $derived(data[`${svc}._error`])}
          <div class={['svc', { open }]}>
            <button type="button" class="svc-head" onclick={() => toggle(svc)} aria-expanded={open}>
              <Icon size={15} />
              <span class="name">{svc}</span>
              <span class="muted count">{values.length}</span>
              <ChevronRight size={14} class="chev" />
            </button>
            {#if error}<p class="err" title={error}>{error}</p>{/if}
            {#each open ? values : first(values) as [k, v] (k)}
              <div class="kv"><span class="dim" title={k}>{k}</span><span class="mono" title={String(v)}>{fmt(v)}</span></div>
            {/each}
          </div>
        {:else}
          <div class="quiet">{#if total}{t('No matches')}{:else}{noData[0]}<a href="#/services">Services</a>{noData[1]}{/if}</div>
        {/each}
      </div>
    </section>
  </div>
</div>

<style>
  /* the matrix is as wide as its height allows, so the live data below stays in view; the rest is for the side */
  .layout {
    --screen: max(44vh, 16rem);
    display: grid; gap: 1.2rem;
    grid-template: 'hero side' auto 'live live' auto / minmax(0, calc(var(--screen) * var(--ratio) + 4.4rem)) minmax(20rem, 1fr);
  }
  .layout > * { min-width: 0; }
  .hero { grid-area: hero; }
  .side { grid-area: side; display: flex; flex-direction: column; gap: 1.2rem; }
  .live { grid-area: live; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr)); gap: 0.7rem; }
  .tile {
    display: grid; gap: 0.2rem; min-width: 0; padding: 0.7rem 0.85rem; color: var(--text);
    background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius-sm); transition: border-color 0.15s;
  }
  .tile:hover { border-color: var(--amber); }
  .tile .label { display: flex; align-items: center; gap: 0.4rem; }
  .tile strong { font: 600 1rem var(--font-display); letter-spacing: 0.02em; }
  .tile small { color: var(--muted); font-size: 0.8rem; }
  .tile strong, .tile small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .tile.err { border-color: rgba(255, 93, 82, 0.5); }
  .tile.err small { color: var(--red); }
  .tile.new { border-color: rgba(255, 178, 36, 0.5); }
  .tile.new strong { color: var(--amber); }
  @media (min-width: 861px) { .appcard { display: none; } } /* the navigation lists them there */
  .apps { display: grid; gap: 0.5rem; }
  .app {
    display: flex; align-items: center; gap: 0.75rem; padding: 0.6rem 0.7rem; color: var(--text);
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); transition: border-color 0.15s;
  }
  .app:hover { border-color: var(--amber); }
  .app .ico { display: grid; place-items: center; width: 2.2rem; height: 2.2rem; flex: none; border-radius: 6px; background: var(--amber-dim); color: var(--amber); }
  .app strong { display: block; font: 600 0.92rem var(--font-display); letter-spacing: 0.03em; }
  .app small { display: block; color: var(--muted); font-size: 0.8rem; line-height: 1.3; }
  .hero .panel-body { padding: 1.2rem; }
  @media (max-width: 480px) { .hero .word { display: none; } }
  @media (max-width: 600px) { .svc:not(.open) .kv { display: none; } } /* phones: closed cards are one line */
  /* fills the height next to the matrix; more messages scroll */
  .messages { flex: 1 1 0; min-height: 12rem; display: flex; flex-direction: column; container-type: inline-size; }
  @container (max-width: 25rem) { .messages .word { display: none; } } /* beside a wide matrix */
  .notes { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain; }
  .note {
    display: grid; grid-template-columns: auto 1fr; gap: 0.7rem; padding: 0.6rem 1rem; border-bottom: 1px solid var(--line);
    border-left: 3px solid var(--c);
  }
  .note > div { min-width: 0; overflow-wrap: anywhere; }
  .note strong { font-family: var(--font-display); letter-spacing: 0.03em; }
  .note p { margin: 0.1rem 0 0; color: var(--text-2); font-size: 0.88rem; }
  .quiet { display: flex; gap: 0.5rem; align-items: center; padding: 0.9rem 1rem; color: var(--muted); font-size: 0.86rem; }
  .search { width: 9rem; height: 1.9rem; }
  .data { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(16rem, 100%), 1fr)); gap: 0.8rem; padding: 1rem; align-items: start; }
  .data .quiet { grid-column: 1 / -1; padding: 0; }
  .svc { min-width: 0; padding: 0 0.8rem 0.6rem; background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); }
  .svc-head {
    display: flex; align-items: center; gap: 0.5rem; width: 100%; padding: 0.6rem 0 0.45rem; min-width: 0;
    background: none; border: 0; color: var(--text-2); cursor: pointer; text-align: left; font-size: 0.86rem;
  }
  .svc-head:hover .name { color: var(--amber); }
  .svc-head :global(svg) { flex: none; }
  .svc-head :global(.chev) { color: var(--muted); transition: transform 0.15s; }
  .svc.open .svc-head :global(.chev) { transform: rotate(90deg); }
  .name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: var(--font-display); letter-spacing: 0.03em; color: var(--text); }
  .count { margin-left: auto; font-size: 0.78rem; }
  p.err { margin: 0 0 0.3rem; color: var(--red); font-size: 0.8rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .svc.open p.err { white-space: normal; overflow-wrap: anywhere; }
  .kv { display: flex; justify-content: space-between; gap: 1rem; font-size: 0.84rem; padding: 0.12rem 0; border-top: 1px dotted var(--line); min-width: 0; }
  .kv .dim { flex: none; max-width: 60%; }
  .kv .mono { color: var(--amber); }
  .kv > * { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  @media (max-width: 1000px) {
    .layout { grid-template: 'hero' auto 'side' auto 'live' auto / minmax(0, 1fr); }
    .hero .panel-body { width: 100%; max-width: calc(max(60vh, 16rem) * var(--ratio) + 4.4rem); margin: 0 auto; }
    .messages { flex: none; min-height: 0; max-height: 24rem; }
  }
</style>
