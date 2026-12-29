<script>
  import { Bell, ChevronRight, ListOrdered, Lock, Pencil, Send, Trash } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import { poll } from '../lib/poll.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { appsOf, modMeta, serviceMeta } from '../lib/meta.js'
  import { attempt, catalog, session } from '../lib/state.svelte.js'
  import ColorInput from '../lib/ui/ColorInput.svelte'
  import Matrix from '../lib/ui/Matrix.svelte'
  import Segmented from '../lib/ui/Segmented.svelte'
  import Thumb from '../lib/ui/Thumb.svelte'

  let scenes = $state({})
  let notes = $state([])
  let data = $state({})
  let stamp = $state(Date.now())
  let note = $state({ title: '', text: '', color: '#ffb224', duration: 10 })
  let types = $state({}) // service id -> type, for the icon
  let query = $state('')
  // live data: one line per service, opened ones show all values (kept per browser)
  let opened = $state(new Set(JSON.parse(localStorage.getItem('dotstage.dash.open') ?? '[]')))
  function toggle(svc) {
    opened.has(svc) ? opened.delete(svc) : opened.add(svc)
    opened = new Set(opened)
    localStorage.setItem('dotstage.dash.open', JSON.stringify([...opened]))
  }

  async function load() {
    let services
    ;[scenes, notes, data, services] = await Promise.all([api('/scenes'), api('/notifications'), api('/data'), api('/services')])
    types = Object.fromEntries(services.map((s) => [s.id, s.type]))
  }
  $effect(() => {
    attempt(load)
    return poll(async () => { [notes, data] = await Promise.all([api('/notifications'), api('/data')]) }, 5000)
  })

  async function pin(id) {
    await attempt(() => (id ? api(`/scenes/${encodeURIComponent(id)}/pin`, { method: 'POST' }) : api('/unpin', { method: 'POST' })))
    session.status = await api('/status')
  }

  async function send(e) {
    e.preventDefault()
    if (!(await attempt(() => api('/notify', { method: 'POST', body: $state.snapshot(note) }), t('Sent')))) return
    note.title = ''
    note.text = ''
    notes = await api('/notifications')
  }

  const groups = $derived.by(() => {
    const out = {}
    for (const [k, v] of Object.entries(data)) {
      const [svc, ...rest] = k.split('.')
      const key = rest.join('.')
      if (key.startsWith('_') || svc === 'notify' || typeof v === 'object') continue
      ;(out[svc] ??= []).push([key, v])
    }
    const q = query.trim().toLowerCase()
    return Object.entries(out).filter(([svc, values]) => !q || svc.toLowerCase().includes(q)
      || values.some(([k, v]) => k.toLowerCase().includes(q) || String(v).toLowerCase().includes(q)))
  })
  const total = $derived(new Set(Object.keys(data).map((k) => k.split('.')[0]).filter((s) => s !== 'notify')).size)
  const fmt = (v) => (typeof v === 'number' ? Math.round(v * 10) / 10 : typeof v === 'boolean' ? (v ? t('yes') : t('no')) : v)
  const st = $derived(session.status)
  const noData = t('No data sources. Add one under {link}.').split('{link}')
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>{t('Overview')} <HelpButton doc="using/web-interface.md#overview" /></h1>
      <p>{t('What is running on the matrix right now. Switch scenes quickly and send messages.')}</p>
    </div>
  </div>

  <div class="layout stagger">
    <section class="panel hero">
      <div class="panel-head">
        <span class="label">Matrix</span>
        <span class="chip">{st?.display.width}×{st?.display.height}</span>
        {#if st?.display.backend === 'preview'}<span class="chip">{t('Preview')}</span>{/if}
        <span class="spacer"></span>
        {#if st?.current}<a class="btn sm ghost" href={`#/scenes/${encodeURIComponent(st.current)}`} title={t('Edit')} aria-label={t('Edit')}><Pencil size={14} /> <span class="word">{t('Edit')}</span></a>{/if}
      </div>
      <div class="panel-body"><Matrix /></div>

      <div class="switcher">
        <button class={['scene', { on: !st?.pinned }]} onclick={() => pin(null)}>
          <div class="pl" style:aspect-ratio="{st?.display.width ?? 64} / {st?.display.height ?? 32}"><ListOrdered size={22} /></div>
          <span>{st?.playlist || 'Playlist'}</span>
        </button>
        {#each Object.keys(scenes) as id (id)}
          <button class={['scene', { on: st?.pinned === id, live: st?.current === id }]} onclick={() => pin(id)}>
            <Thumb src={`/api/scenes/${encodeURIComponent(id)}/thumb.png?v=${stamp}`} />
            <span>{#if st?.pinned === id}<Lock size={11} />{/if}{scenes[id].name || id}</span>
          </button>
        {/each}
      </div>
    </section>

    <div class="side">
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
      <section class="panel">
        <div class="panel-head">
          <span class="label">{t('Notification')}</span>
          <span class="spacer"></span>
          {#if notes.length}
            <button class="btn icon sm ghost" title={t('Clear all')}
              onclick={async () => { await api('/notifications', { method: 'DELETE' }); notes = [] }}><Trash size={14} /></button>
          {/if}
        </div>
        <form class="panel-body compose" onsubmit={send}>
          <input class="input" placeholder={t('Title, e.g. Front door')} bind:value={note.title} maxlength="200" />
          <input class="input" placeholder="Text (optional)" bind:value={note.text} maxlength="1000" />
          <div class="row">
            <ColorInput bind:value={note.color} />
          </div>
          <div class="row">
            <Segmented size="sm" bind:value={note.duration}
              options={[{ value: 0, label: t('List only') }, { value: 5, label: '5 s' }, { value: 10, label: '10 s' }, { value: 30, label: '30 s' }]} />
            <button class="btn primary sm" disabled={!note.title}><Send size={14} /> {t('Send')}</button>
          </div>
        </form>
        <div class="notes">
          {#each notes.slice(0, 5) as n (n.id)}
            <div class="note" style:--c={n.color}>
              <span class="mono muted">{n.time}</span>
              <div><strong>{n.title}</strong>{#if n.text}<p>{n.text}</p>{/if}</div>
            </div>
          {:else}
            <div class="quiet"><Bell size={15} /> {t('No messages. To send via webhook, see System → Network.')}</div>
          {/each}
        </div>
      </section>

      <section class="panel">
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
            <div class={['svc', { open }]}>
              <button type="button" class="svc-head" onclick={() => toggle(svc)} aria-expanded={open}>
                <ChevronRight size={14} class="chev" />
                <Icon size={15} />
                <span class="name">{svc}</span>
                {#if data[`${svc}._error`]}<span class="err" title={data[`${svc}._error`]}></span>{/if}
                {#if !open}
                  <span class="peek">
                    {#each values.slice(0, 2) as [k, v]}<span class="mono" title={k}>{fmt(v)}</span>{/each}
                  </span>
                {:else}
                  <span class="muted count">{values.length}</span>
                {/if}
              </button>
              {#if open}
                <div class="kvs">
                  {#each values as [k, v]}
                    <div class="kv"><span class="dim">{k}</span><span class="mono">{fmt(v)}</span></div>
                  {/each}
                </div>
              {/if}
            </div>
          {:else}
            <div class="quiet">{#if total}{t('No matches')}{:else}{noData[0]}<a href="#/services">Services</a>{noData[1]}{/if}</div>
          {/each}
        </div>
      </section>
    </div>
  </div>
</div>

<style>
  .layout { display: grid; grid-template-columns: minmax(0, 1.7fr) minmax(19rem, 1fr); gap: 1.2rem; align-items: start; }
  .layout > * { min-width: 0; }
  .side { display: grid; grid-template-columns: minmax(0, 1fr); gap: 1.2rem; } /* long live-data rows must not widen the column */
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
  .switcher {
    display: flex; gap: 0.7rem; overflow-x: auto; padding: 0 1.2rem 1.2rem;
    scroll-snap-type: x proximity; scroll-padding-inline: 1.2rem; /* snap next to the padding, not onto the edge */
    /* fade within the padding: scrolled cards don't get cut off hard at the panel edge */
    mask-image: linear-gradient(90deg, transparent, #000 1.2rem, #000 calc(100% - 1.2rem), transparent);
  }
  .scene {
    flex: none; width: 8.5rem; display: grid; gap: 0.4rem; padding: 0.45rem; cursor: pointer; scroll-snap-align: start;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text-2);
    font: 500 0.78rem var(--font-display); letter-spacing: 0.03em; text-align: left; transition: all 0.15s;
  }
  .scene span { display: flex; align-items: center; gap: 0.3rem; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
  .scene:hover { border-color: var(--line-2); color: var(--text); }
  .scene.live { border-color: rgba(62, 229, 142, 0.45); }
  .scene.on { border-color: var(--amber); color: var(--amber); box-shadow: var(--glow); }
  .pl { width: 100%; display: grid; place-items: center; background: #000; border-radius: 4px; color: var(--muted); }
  .scene.on .pl { color: var(--amber); }
  .compose { display: grid; gap: 0.5rem; }
  .row { display: flex; gap: 0.5rem; align-items: center; justify-content: space-between; flex-wrap: wrap; }
  .notes { display: grid; border-top: 1px solid var(--line); }
  .note {
    display: grid; grid-template-columns: auto 1fr; gap: 0.7rem; padding: 0.6rem 1rem; border-bottom: 1px solid var(--line);
    border-left: 3px solid var(--c);
  }
  .note strong { font-family: var(--font-display); letter-spacing: 0.03em; }
  .note p { margin: 0.1rem 0 0; color: var(--text-2); font-size: 0.88rem; }
  .quiet { display: flex; gap: 0.5rem; align-items: center; padding: 0.9rem 1rem; color: var(--muted); font-size: 0.86rem; }
  .search { width: 9rem; height: 1.9rem; }
  /* one line per service; the list scrolls inside the panel instead of stretching the page */
  .data { max-height: 28rem; overflow-y: auto; overscroll-behavior: contain; }
  .svc { border-bottom: 1px solid var(--line); }
  .svc:last-child { border-bottom: 0; }
  .svc-head {
    display: flex; align-items: center; gap: 0.5rem; width: 100%; padding: 0.55rem 1rem; min-width: 0;
    background: none; border: 0; color: var(--text-2); cursor: pointer; text-align: left; font-size: 0.86rem;
  }
  .svc-head:hover { background: var(--inset); color: var(--text); }
  .svc-head :global(.chev) { flex: none; color: var(--muted); transition: transform 0.15s; }
  .svc.open .svc-head :global(.chev) { transform: rotate(90deg); }
  .name { flex: none; font-family: var(--font-display); letter-spacing: 0.03em; color: var(--text); }
  .peek { flex: 1; min-width: 0; display: flex; justify-content: flex-end; gap: 0.6rem; overflow: hidden; }
  .peek .mono { color: var(--amber); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 50%; }
  .count { margin-left: auto; font-size: 0.78rem; }
  .err { flex: none; width: 7px; height: 7px; border-radius: 50%; background: var(--red); box-shadow: 0 0 6px var(--red); }
  .kvs { padding: 0 1rem 0.6rem 2.6rem; }
  .kv { display: flex; justify-content: space-between; gap: 1rem; font-size: 0.84rem; padding: 0.1rem 0; border-bottom: 1px dotted var(--line); min-width: 0; }
  .kv .dim { flex: none; }
  .kv .mono { color: var(--amber); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  @media (max-width: 1000px) { .layout { grid-template-columns: 1fr; } }
</style>
