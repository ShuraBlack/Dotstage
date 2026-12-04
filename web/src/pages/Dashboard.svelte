<script>
  import { Bell, ListOrdered, Lock, Pencil, Send, Trash } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { attempt, session } from '../lib/state.svelte.js'
  import ColorInput from '../lib/ui/ColorInput.svelte'
  import Matrix from '../lib/ui/Matrix.svelte'
  import Segmented from '../lib/ui/Segmented.svelte'
  import Thumb from '../lib/ui/Thumb.svelte'

  let scenes = $state({})
  let notes = $state([])
  let data = $state({})
  let stamp = $state(Date.now())
  let note = $state({ title: '', text: '', color: '#ffb224', duration: 10 })

  async function load() {
    ;[scenes, notes, data] = await Promise.all([api('/scenes'), api('/notifications'), api('/data')])
  }
  $effect(() => {
    load()
    const t = setInterval(async () => {
      ;[notes, data] = await Promise.all([api('/notifications'), api('/data')])
    }, 5000)
    return () => clearInterval(t)
  })

  async function pin(id) {
    await attempt(() => (id ? api(`/scenes/${encodeURIComponent(id)}/pin`, { method: 'POST' }) : api('/unpin', { method: 'POST' })))
    session.status = await api('/status')
  }

  async function send(e) {
    e.preventDefault()
    await attempt(() => api('/notify', { method: 'POST', body: $state.snapshot(note) }), 'Gesendet')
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
    return Object.entries(out)
  })
  const fmt = (v) => (typeof v === 'number' ? Math.round(v * 10) / 10 : typeof v === 'boolean' ? (v ? 'ja' : 'nein') : v)
  const st = $derived(session.status)
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Übersicht</h1>
      <p>Was gerade auf der Matrix läuft, schnell wechseln und Nachrichten schicken.</p>
    </div>
  </div>

  <div class="layout stagger">
    <section class="panel hero">
      <div class="panel-head">
        <span class="label">Matrix</span>
        <span class="chip">{st?.display.width}×{st?.display.height}</span>
        {#if st?.display.backend === 'preview'}<span class="chip">Vorschau</span>{/if}
        <span class="spacer"></span>
        <a class="btn sm ghost" href={`#/scenes/${encodeURIComponent(st?.current ?? '')}`}><Pencil size={14} /> Bearbeiten</a>
      </div>
      <div class="panel-body"><Matrix /></div>

      <div class="switcher">
        <button class="scene" class:on={!st?.pinned} onclick={() => pin(null)}>
          <div class="pl"><ListOrdered size={22} /></div>
          <span>Playlist</span>
        </button>
        {#each Object.keys(scenes) as id (id)}
          <button class="scene" class:on={st?.pinned === id} class:live={st?.current === id} onclick={() => pin(id)}>
            <Thumb src={`/api/scenes/${encodeURIComponent(id)}/thumb.png?v=${stamp}`} />
            <span>{#if st?.pinned === id}<Lock size={11} />{/if}{scenes[id].name || id}</span>
          </button>
        {/each}
      </div>
    </section>

    <div class="side">
      <section class="panel">
        <div class="panel-head">
          <span class="label">Benachrichtigung</span>
          <span class="spacer"></span>
          {#if notes.length}
            <button class="btn icon sm ghost" title="Alle löschen"
              onclick={async () => { await api('/notifications', { method: 'DELETE' }); notes = [] }}><Trash size={14} /></button>
          {/if}
        </div>
        <form class="panel-body compose" onsubmit={send}>
          <input class="input" placeholder="Titel, z. B. Haustür" bind:value={note.title} maxlength="200" />
          <input class="input" placeholder="Text (optional)" bind:value={note.text} maxlength="1000" />
          <div class="row">
            <ColorInput bind:value={note.color} />
          </div>
          <div class="row">
            <Segmented size="sm" bind:value={note.duration}
              options={[{ value: 0, label: 'Nur Liste' }, { value: 5, label: '5 s' }, { value: 10, label: '10 s' }, { value: 30, label: '30 s' }]} />
            <button class="btn primary sm" disabled={!note.title}><Send size={14} /> Senden</button>
          </div>
        </form>
        <div class="notes">
          {#each notes.slice(0, 5) as n (n.id)}
            <div class="note" style:--c={n.color}>
              <span class="mono muted">{n.time}</span>
              <div><strong>{n.title}</strong>{#if n.text}<p>{n.text}</p>{/if}</div>
            </div>
          {:else}
            <div class="quiet"><Bell size={15} /> Keine Nachrichten. Per Webhook senden: siehe System → Benachrichtigungen.</div>
          {/each}
        </div>
      </section>

      <section class="panel">
        <div class="panel-head"><span class="label">Live-Daten</span></div>
        <div class="panel-body data">
          {#each groups as [svc, values] (svc)}
            <div class="svc">
              <span class="label">{svc}</span>
              {#each values.slice(0, 6) as [k, v]}
                <div class="kv"><span class="dim">{k}</span><span class="mono">{fmt(v)}</span></div>
              {/each}
            </div>
          {:else}
            <div class="quiet">Keine Datenquellen. Unter <a href="#/services">Services</a> anlegen.</div>
          {/each}
        </div>
      </section>
    </div>
  </div>
</div>

<style>
  .layout { display: grid; grid-template-columns: minmax(0, 1.7fr) minmax(19rem, 1fr); gap: 1.2rem; align-items: start; }
  .layout > * { min-width: 0; }
  .side { display: grid; gap: 1.2rem; }
  .hero .panel-body { padding: 1.2rem; }
  .switcher {
    display: flex; gap: 0.7rem; overflow-x: auto; padding: 0 1.2rem 1.2rem;
    scroll-snap-type: x proximity;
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
  .pl { aspect-ratio: 2 / 1; display: grid; place-items: center; background: #000; border-radius: 4px; color: var(--muted); }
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
  .data { display: grid; gap: 0.9rem; }
  .svc { display: grid; gap: 0.2rem; }
  .kv { display: flex; justify-content: space-between; gap: 1rem; font-size: 0.86rem; padding: 0.1rem 0; border-bottom: 1px dotted var(--line); }
  .kv .mono { color: var(--amber); }
  @media (max-width: 1000px) { .layout { grid-template-columns: 1fr; } }
</style>
