<script>
  import { Copy, Layers, Lock, MonitorPlay, Plus, Trash } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { lang, t } from '../lib/i18n.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { byCategory, templateCat } from '../lib/meta.js'
  import { neededServices } from '../lib/needs.js'
  import { attempt, catalog, confirmDialog, promptDialog, session } from '../lib/state.svelte.js'
  import Modal from '../lib/ui/Modal.svelte'
  import Thumb from '../lib/ui/Thumb.svelte'

  let scenes = $state({})
  let stamp = $state(Date.now())
  let creating = $state(false)
  let templates = $state({})
  let previews = $state({})
  let chosen = $state('')
  let newName = $state('')
  let autoName = $state(true) // the name follows the chosen template until you type your own
  let query = $state('')
  let sceneQuery = $state('')
  let serviceIds = $state(new Set())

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
    autoName = true
    query = ''
    serviceIds = new Set((await api('/services')).map((s) => s.id))
    if (Object.keys(templates).length) return
    templates = await api(`/templates?lang=${lang}`)
    for (const [name, tpl] of Object.entries(templates)) {
      // rendered once for the gallery
      const res = await fetch('/api/render', {
        method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(tpl),
      })
      if (res.ok) previews[name] = URL.createObjectURL(await res.blob())
    }
  }

  const mayWrite = (id) => !scenes[id] || confirmDialog({
    title: t('Overwrite scene?'), text: t('"{id}" already exists.', { id }), confirm: t('Overwrite'), danger: true,
  })

  async function create() {
    const id = slug(newName)
    if (!ID_OK.test(id) || !(await mayWrite(id))) return
    const body = chosen ? { ...templates[chosen], name: newName } : { type: 'scene', name: newName, children: [] }
    if (await attempt(() => api(`/scenes/${id}`, { method: 'PUT', body }))) {
      creating = false
      location.hash = `#/scenes/${id}`
    }
  }

  function pick(name) {
    chosen = name
    if (autoName) newName = name ? templates[name].name ?? tplLabel(name) : ''
  }

  async function remove(id) {
    const ok = await confirmDialog({
      title: t('Delete scene?'), text: t('"{name}" will be permanently deleted.', { name: scenes[id].name || id }), confirm: t('Delete'), danger: true,
    })
    if (!ok) return
    await attempt(() => api(`/scenes/${id}`, { method: 'DELETE' }), t('Deleted'))
    load()
  }

  async function duplicate(id) {
    const name = await promptDialog({ title: t('Copy scene'), text: t('Name of the copy'), value: t('{name} copy', { name: scenes[id].name || id }) })
    if (!name || !slug(name) || !(await mayWrite(slug(name)))) return
    await attempt(() => api(`/scenes/${slug(name)}`, { method: 'PUT', body: { ...scenes[id], name } }), t('Copied'))
    load()
  }

  async function show(id) {
    await attempt(() => api(`/scenes/${encodeURIComponent(id)}/pin`, { method: 'POST' }), t('Now showing'))
    session.status = await api('/status')
  }

  const st = $derived(session.status)
  const tplLabel = (n) => n.split('/').pop().replace(/[-_]/g, ' ')
  const missingFor = (name) => neededServices(templates[name], catalog.types.nodes).filter((id) => !serviceIds.has(id))
  const SYSTEM = ['boot', 'notification', 'update', 'wifi-setup', 'ip-address', 'idle'] // = scenes.SCREENS
  const shownScenes = $derived(Object.entries(scenes).filter(([id, sc]) =>
    `${sc.name ?? ''} ${id}`.toLowerCase().includes(sceneQuery.trim().toLowerCase())))
  const ownScenes = $derived(shownScenes.filter(([id]) => !SYSTEM.includes(id)))
  const systemScenes = $derived(shownScenes.filter(([id]) => SYSTEM.includes(id)))
  const shownTemplates = $derived(Object.keys(templates).filter((n) =>
    `${templates[n].name ?? ''} ${n}`.toLowerCase().includes(query.trim().toLowerCase())))
</script>

{#snippet sceneCard(id, scene)}
  <article class="card panel" class:live={st?.current === id}>
    <a class="shot" href={`#/scenes/${encodeURIComponent(id)}`}>
      <Thumb src={`/api/scenes/${encodeURIComponent(id)}/thumb.png?v=${stamp}`} />
    </a>
    <div class="info">
      <a class="name" href={`#/scenes/${encodeURIComponent(id)}`}>{scene.name || id}</a>
      <div class="meta">
        <span class="mono muted">{id}</span>
        {#if st?.current === id}<span class="chip green">live</span>{/if}
        {#if st?.pinned === id}<span class="chip amber"><Lock size={10} /> {t('locked')}</span>{/if}
      </div>
    </div>
    <div class="foot">
      <span class="chip"><Layers size={11} /> {scene.children.length}</span>
      <span class="chip">{scene.duration}s</span>
      <span class="spacer"></span>
      <button class="btn icon sm ghost" title={t('Show on the matrix')} onclick={() => show(id)}><MonitorPlay size={15} /></button>
      <button class="btn icon sm ghost" title={t('Copy')} onclick={() => duplicate(id)}><Copy size={15} /></button>
      <button class="btn icon sm ghost" title={t('Delete')} onclick={() => remove(id)}><Trash size={15} /></button>
    </div>
  </article>
{/snippet}

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>{t('Scenes')} <HelpButton doc="using/web-interface.md#scenes-and-the-editor" /></h1>
      <p>{t('Each scene is a picture made of elements. Click one to open the editor.')}</p>
    </div>
    <button class="btn primary" onclick={openCreate}><Plus size={16} /> {t('New scene')}</button>
  </div>

  {#if Object.keys(scenes).length}
    <div class="tools sticky-tools">
      <input class="input search" type="search" bind:value={sceneQuery} placeholder={t('Search…')} aria-label={t('Search…')} />
    </div>
    <div class="grid stagger">
      {#each ownScenes as [id, scene] (id)}{@render sceneCard(id, scene)}{/each}
    </div>
    {#if systemScenes.length}
      <h4 class="cat">{t('System screens')}</h4>
      <p class="note">{t('Set up under System → Screens')}</p>
      <div class="grid">
        {#each systemScenes as [id, scene] (id)}{@render sceneCard(id, scene)}{/each}
      </div>
    {/if}
    {#if !shownScenes.length}<p class="muted">{t('No matches')}</p>{/if}
  {:else}
    <div class="empty">
      <strong>{t('No scenes yet')}</strong>{t('Start with a template, e.g. clock or weather.')}
      <button class="btn primary" onclick={openCreate}><Plus size={16} /> {t('New scene')}</button>
    </div>
  {/if}
</div>

<Modal bind:open={creating} title={t('New scene')} width="52rem">
  <label class="namefield">
    <span class="label">Name</span>
    <!-- svelte-ignore a11y_autofocus -->
    <input class="input" bind:value={newName} placeholder={t('e.g. Living room clock')} autofocus
      oninput={() => (autoName = !newName)} onkeydown={(e) => e.key === 'Enter' && create()} />
    {#if newName}<span class="mono muted">ID: {slug(newName) || '–'}</span>{/if}
  </label>
  <div class="tplhead">
    <span class="label">{t('Template')}</span>
    <input class="input search" type="search" bind:value={query} placeholder={t('Search…')} aria-label={t('Search…')} />
  </div>
  <div class="templates">
    <button class="tpl" class:on={chosen === ''} onclick={() => pick('')}>
      <div class="blank" style:aspect-ratio="{st?.display.width ?? 64} / {st?.display.height ?? 32}"><Plus size={22} /></div>
      <span>{t('Empty scene')}</span>
    </button>
  </div>
  {#each byCategory(shownTemplates, templateCat) as [cat, names] (cat)}
    <h4 class="cat">{t(cat)}</h4>
    <div class="templates">
      {#each names as name (name)}
        <button class="tpl" class:on={chosen === name} onclick={() => pick(name)}>
          <Thumb src={previews[name]} />
          <span>{templates[name].name ?? tplLabel(name)}</span>
          <small class="mono muted">{name.split('/')[0]}</small>
          {#if missingFor(name).length}
            <small class="missing" title={t('Set these services up for live data; the scene editor helps with it.')}>{t('needs')} {missingFor(name).join(', ')}</small>
          {/if}
        </button>
      {/each}
    </div>
  {/each}
  {#snippet footer()}
    <span class="what muted">{chosen ? t('From template: {name}', { name: templates[chosen]?.name ?? tplLabel(chosen) }) : t('Empty scene')}</span>
    <button class="btn ghost" onclick={() => (creating = false)}>{t('Cancel')}</button>
    <button class="btn primary" disabled={!ID_OK.test(slug(newName))} onclick={create}>{t('Create')}</button>
  {/snippet}
</Modal>

<style>
  .tools { display: flex; align-items: center; margin-bottom: 0.4rem; }
  .tools .search { width: 16rem; max-width: 100%; }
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
  .page > .cat { margin: 2rem 0 0.2rem; }
  .page > .note { margin: 0 0 0.8rem; color: var(--muted); font-size: 0.86rem; }
  .cat { margin: 1.2rem 0 0; color: var(--text-2); font: 600 0.8rem var(--font-display); letter-spacing: 0.06em; text-transform: uppercase; }
  /* the template search stays at the top while the templates scroll (-1.1rem = the modal's padding) */
  .tplhead { display: flex; align-items: center; gap: 0.8rem; position: sticky; top: -1.1rem; z-index: 1; padding: 0.5rem 0; background: var(--panel); }
  .tplhead .search { margin-left: auto; width: 14rem; }
  .tpl {
    display: grid; align-content: start; gap: 0.35rem; padding: 0.5rem; cursor: pointer; text-align: left;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text-2);
    font: 500 0.82rem var(--font-display);
  }
  .tpl:hover { border-color: var(--line-2); color: var(--text); }
  .tpl.on { border-color: var(--amber); color: var(--amber); box-shadow: var(--glow); }
  .what { margin-right: auto; font-size: 0.82rem; }
  .missing { color: var(--amber); font: 500 0.72rem var(--font-body); }
  .blank { display: grid; place-items: center; border: 1px dashed var(--line-2); border-radius: 4px; color: var(--muted); }
</style>
