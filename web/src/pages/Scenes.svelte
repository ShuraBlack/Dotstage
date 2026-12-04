<script>
  import { Copy, Layers, Lock, MonitorPlay, Plus, Trash } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { attempt, confirmDialog, promptDialog, session } from '../lib/state.svelte.js'
  import Modal from '../lib/ui/Modal.svelte'
  import Thumb from '../lib/ui/Thumb.svelte'

  let scenes = $state({})
  let stamp = $state(Date.now())
  let creating = $state(false)
  let templates = $state({})
  let previews = $state({})
  let chosen = $state('')
  let newName = $state('')

  const ID_OK = /^[A-Za-z0-9_-]{1,64}$/
  const slug = (s) =>
    s.toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
      .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 64)

  const load = async () => {
    scenes = await api('/scenes')
    stamp = Date.now()
  }
  $effect(() => { load() })

  async function openCreate() {
    creating = true
    chosen = ''
    newName = ''
    if (Object.keys(templates).length) return
    templates = await api('/templates')
    for (const [name, tpl] of Object.entries(templates)) {
      // rendered once for the gallery
      const res = await fetch('/api/render', {
        method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(tpl),
      })
      if (res.ok) previews[name] = URL.createObjectURL(await res.blob())
    }
  }

  async function create() {
    const id = slug(newName)
    if (!ID_OK.test(id)) return
    if (scenes[id] && !(await confirmDialog({
      title: 'Szene überschreiben?', text: `„${id}“ gibt es schon.`, confirm: 'Überschreiben', danger: true,
    }))) return
    const body = chosen ? { ...templates[chosen], name: newName } : { type: 'scene', name: newName, children: [] }
    if (await attempt(() => api(`/scenes/${id}`, { method: 'PUT', body }))) {
      creating = false
      location.hash = `#/scenes/${id}`
    }
  }

  async function remove(id) {
    const ok = await confirmDialog({
      title: 'Szene löschen?', text: `„${scenes[id].name || id}“ wird endgültig gelöscht.`, confirm: 'Löschen', danger: true,
    })
    if (!ok) return
    await attempt(() => api(`/scenes/${id}`, { method: 'DELETE' }), 'Gelöscht')
    load()
  }

  async function duplicate(id) {
    const name = await promptDialog({ title: 'Szene kopieren', text: 'Name der Kopie', value: `${scenes[id].name || id} Kopie` })
    if (!name || !slug(name)) return
    await attempt(() => api(`/scenes/${slug(name)}`, { method: 'PUT', body: { ...scenes[id], name } }), 'Kopiert')
    load()
  }

  async function show(id) {
    await attempt(() => api(`/scenes/${encodeURIComponent(id)}/pin`, { method: 'POST' }), 'Wird angezeigt')
    session.status = await api('/status')
  }

  const st = $derived(session.status)
  const tplLabel = (n) => n.split('/').pop().replace(/[-_]/g, ' ')
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Szenen</h1>
      <p>Jede Szene ist ein Bild aus Elementen. Ein Klick öffnet den Editor.</p>
    </div>
    <button class="btn primary" onclick={openCreate}><Plus size={16} /> Neue Szene</button>
  </div>

  {#if Object.keys(scenes).length}
    <div class="grid stagger">
      {#each Object.entries(scenes) as [id, scene] (id)}
        <article class="card panel" class:live={st?.current === id}>
          <a class="shot" href={`#/scenes/${encodeURIComponent(id)}`}>
            <Thumb src={`/api/scenes/${encodeURIComponent(id)}/thumb.png?v=${stamp}`} />
          </a>
          <div class="info">
            <a class="name" href={`#/scenes/${encodeURIComponent(id)}`}>{scene.name || id}</a>
            <div class="meta">
              <span class="mono muted">{id}</span>
              {#if st?.current === id}<span class="chip green">live</span>{/if}
              {#if st?.pinned === id}<span class="chip amber"><Lock size={10} /> fest</span>{/if}
            </div>
          </div>
          <div class="foot">
            <span class="chip"><Layers size={11} /> {scene.children.length}</span>
            <span class="chip">{scene.duration}s</span>
            <span class="spacer"></span>
            <button class="btn icon sm ghost" title="Auf der Matrix anzeigen" onclick={() => show(id)}><MonitorPlay size={15} /></button>
            <button class="btn icon sm ghost" title="Kopieren" onclick={() => duplicate(id)}><Copy size={15} /></button>
            <button class="btn icon sm ghost" title="Löschen" onclick={() => remove(id)}><Trash size={15} /></button>
          </div>
        </article>
      {/each}
    </div>
  {:else}
    <div class="empty">
      <strong>Noch keine Szenen</strong>Starte mit einer Vorlage, z. B. Uhr oder Wetter.
      <button class="btn primary" onclick={openCreate}><Plus size={16} /> Neue Szene</button>
    </div>
  {/if}
</div>

<Modal bind:open={creating} title="Neue Szene" width="52rem">
  <label class="namefield">
    <span class="label">Name</span>
    <!-- svelte-ignore a11y_autofocus -->
    <input class="input" bind:value={newName} placeholder="z. B. Wohnzimmer Uhr" autofocus
      onkeydown={(e) => e.key === 'Enter' && create()} />
    {#if newName}<span class="mono muted">ID: {slug(newName) || '–'}</span>{/if}
  </label>
  <span class="label">Vorlage</span>
  <div class="templates">
    <button class="tpl" class:on={chosen === ''} onclick={() => (chosen = '')}>
      <div class="blank"><Plus size={22} /></div>
      <span>Leere Szene</span>
    </button>
    {#each Object.keys(templates) as name (name)}
      <button class="tpl" class:on={chosen === name} onclick={() => { chosen = name; if (!newName) newName = templates[name].name ?? '' }}>
        <Thumb src={previews[name]} />
        <span>{templates[name].name ?? tplLabel(name)}</span>
        <small class="mono muted">{name.split('/')[0]}</small>
      </button>
    {/each}
  </div>
  {#snippet footer()}
    <button class="btn ghost" onclick={() => (creating = false)}>Abbrechen</button>
    <button class="btn primary" disabled={!ID_OK.test(slug(newName))} onclick={create}>Erstellen</button>
  {/snippet}
</Modal>

<style>
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr)); gap: 1rem; }
  .card { display: grid; overflow: hidden; transition: transform 0.15s, border-color 0.15s; }
  .card:hover { transform: translateY(-2px); border-color: var(--line-2); }
  .card.live { border-color: rgba(62, 229, 142, 0.35); }
  .shot { padding: 0.8rem 0.8rem 0; }
  .info { padding: 0.7rem 0.9rem 0.2rem; display: grid; gap: 0.3rem; }
  .name { color: var(--text); font: 600 1.02rem var(--font-display); letter-spacing: 0.03em; }
  .meta, .foot { display: flex; gap: 0.35rem; align-items: center; flex-wrap: wrap; }
  .foot { padding: 0.3rem 0.5rem 0.6rem 0.9rem; }
  .spacer { flex: 1; }
  .namefield { display: grid; gap: 0.35rem; margin-bottom: 1.1rem; }
  .templates { display: grid; grid-template-columns: repeat(auto-fill, minmax(10.5rem, 1fr)); gap: 0.7rem; margin-top: 0.5rem; }
  .tpl {
    display: grid; gap: 0.35rem; padding: 0.5rem; cursor: pointer; text-align: left;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text-2);
    font: 500 0.82rem var(--font-display);
  }
  .tpl:hover { border-color: var(--line-2); color: var(--text); }
  .tpl.on { border-color: var(--amber); color: var(--amber); box-shadow: var(--glow); }
  .blank { aspect-ratio: 2 / 1; display: grid; place-items: center; border: 1px dashed var(--line-2); border-radius: 4px; color: var(--muted); }
</style>
