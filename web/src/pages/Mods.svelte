<script>
  import SdCard from '../lib/SdCard.svelte'
  import { ChevronRight, ExternalLink, Globe, Trash } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { byCategory, modMeta } from '../lib/meta.js'
  import { attempt, catalog, confirmDialog, session } from '../lib/state.svelte.js'
  import Dropzone from '../lib/ui/Dropzone.svelte'
  import Segmented from '../lib/ui/Segmented.svelte'
  import Toggle from '../lib/ui/Toggle.svelte'

  let mods = $state([])
  let query = $state('')
  let show = $state('all')
  let uploading = $state(0)
  let changed = $state(0) // counts installs and deletes, to refresh the SD card bar

  async function load() {
    mods = await api('/mods')
    catalog.mods = mods // the Apps menu follows
    session.status = await api('/status')
  }
  $effect(() => { load() })

  async function upload(files) {
    for (const file of files) await install(file) // one after another: each asks first
  }
  async function install(file) {
    if (!(await confirmDialog({ title: t('Install mod?'), text: t('"{name}" is Python code. It runs on the Pi with the same rights as Dotstage: your settings, API keys, files and network. Only install it if you trust where it comes from.', { name: file.name }), confirm: t('Install'), danger: true }))) return
    const form = new FormData()
    form.append('file', file)
    uploading++
    await attempt(() => api('/mods', { method: 'POST', form }), t('{name} installed', { name: file.name }))
    uploading--
    changed++
    load()
  }

  async function toggle(mod, on) {
    await attempt(() => api(`/mods/${mod.name}/${on ? 'enable' : 'disable'}`, { method: 'POST' }))
    load()
  }

  async function remove(mod) {
    if (!(await confirmDialog({ title: t('Delete mod?'), text: t('"{name}" will be removed. Scenes using its elements can no longer be loaded afterwards.', { name: mod.name }), confirm: t('Delete'), danger: true }))) return
    await attempt(() => api(`/mods/${mod.name}`, { method: 'DELETE' }), t('Deleted'))
    changed++
    load()
  }

  function modState(m) {
    if (m.error) return ['err', t('Error')]
    if (m.loaded && m.enabled) return ['on', t('active')]
    if (m.loaded && !m.enabled) return ['warn', t('off after restart')]
    if (!m.loaded && m.enabled) return ['warn', t('on after restart')]
    return ['', t('off')]
  }

  const byName = $derived(Object.fromEntries(mods.map((m) => [m.name, m])))
  const shown = $derived(mods.filter((m) => {
    if (show === 'on' ? !m.enabled : show === 'off' ? m.enabled : false) return false
    const q = query.trim().toLowerCase()
    return !q || [m.name, modMeta(m.name).label, t(m.description), m.author, ...m.tags].some((s) => s?.toLowerCase().includes(q))
  }).map((m) => m.name))
  const cats = $derived(byCategory(shown, (n) => modMeta(n).cat))
  // folded categories, remembered in this browser; at first all are open, on phones all are folded
  const CLOSED = 'dotstage.mods.closed'
  let closed = $state(JSON.parse(localStorage.getItem(CLOSED) ?? 'null'))
  const narrow = matchMedia('(max-width: 860px)').matches
  const filtering = $derived(show !== 'all' || !!query.trim()) // what was searched for is never hidden
  const isOpen = (cat) => filtering || (closed ? !closed.includes(cat) : !narrow)
  function fold(cat) {
    const now = closed ?? (narrow ? cats.map(([c]) => c) : [])
    closed = now.includes(cat) ? now.filter((c) => c !== cat) : [...now, cat]
    localStorage.setItem(CLOSED, JSON.stringify(closed))
  }
  const active = $derived(mods.filter((m) => m.enabled).length)
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Mods <HelpButton doc="using/web-interface.md#mods" /></h1>
    </div>
  </div>

  <SdCard refresh={changed} />
  <div class="install">
    <Dropzone accept=".zip" onfiles={upload} text={uploading ? t('Uploading… ({n})', { n: uploading }) : t('Drop a mod here or click')}
      hint={t('ZIP file, max. 10 MB. Runs after a restart.')} />
  </div>

  <div class="tools sticky-tools">
    <input class="input search" type="search" bind:value={query} placeholder={t('Search…')} aria-label={t('Search…')} />
    <Segmented size="sm" bind:value={show}
      options={[{ value: 'all', label: `${t('All')} ${mods.length}` }, { value: 'on', label: `${t('Active')} ${active}` }, { value: 'off', label: `${t('Off')} ${mods.length - active}` }]} />
  </div>

  {#each cats as [cat, names] (cat)}
    <h4 class="cat">
      <button type="button" aria-expanded={isOpen(cat)} disabled={filtering} onclick={() => fold(cat)}>
        <ChevronRight size={14} class={isOpen(cat) ? 'open' : ''} /> {t(cat)} <span class="count">{names.length}</span>
        {#if names.some((n) => byName[n].error)}<span class="led-dot err" title={t('Error')}></span>{/if}
      </button>
    </h4>
    {#if isOpen(cat)}<div class="grid">
      {#each names as name (name)}
        {const m = $derived(byName[name])}
        {const meta = $derived(modMeta(name))}
        {const [led, text] = $derived(modState(m))}
        <article class={['panel card', { off: !m.enabled }]}>
          {#if m.preview}<img class="shot pixelated" src={`/api/mods/${name}/preview`} alt="" loading="lazy" />{/if}
          <div class="head">
            <span class="ico"><meta.icon size={17} /></span>
            <div class="title">
              <strong>{meta.label}</strong>
              <span class="mono muted">{m.name} · v{m.version}</span>
            </div>
            <Toggle checked={m.enabled} onchange={(on) => toggle(m, on)} label={t('Active')} />
          </div>
          {#if m.description}<p class="desc" title={t(m.description)}>{t(m.description)}</p>{/if}
          {#if m.error}<p class="err mono">{m.error}</p>{/if}
          {#if m.tags.length || m.sizes.length}
            <div class="chips">
              {#each m.tags as tag (tag)}<button class="chip" title={t('Show mods tagged {tag}', { tag })} onclick={() => (query = tag)}>{tag}</button>{/each}
              {#each m.sizes as size (size)}<span class="chip mono size">{size}</span>{/each}
            </div>
          {/if}
          <div class="foot">
            <span class="state"><span class="led-dot {led}"></span><span class="label">{text}</span></span>
            <span class="by muted">{[m.author, m.license, !m.removable && t('built-in')].filter(Boolean).join(' · ')}</span>
            {#if m.homepage}<a class="btn icon sm ghost" href={m.homepage} target="_blank" rel="noopener noreferrer" title={m.homepage}><Globe size={15} /></a>{/if}
            {#if m.page && m.enabled}<a class="btn sm" href={m.page}><ExternalLink size={14} /> {t('Open')}</a>{/if}
            {#if m.removable}<button class="btn icon sm ghost" title={t('Delete')} onclick={() => remove(m)}><Trash size={15} /></button>{/if}
          </div>
        </article>
      {/each}
    </div>{/if}
  {:else}
    {#if mods.length}<p class="quiet">{t('No mods match.')}</p>{/if}
  {/each}
</div>

<style>
  .install { margin-bottom: 0.6rem; }
  .tools { display: flex; flex-wrap: wrap; gap: 0.7rem; align-items: center; margin-bottom: 0.4rem; }
  .search { width: 16rem; max-width: 100%; }
  .cat button { display: flex; align-items: center; gap: 0.5rem; width: 100%; padding: 0.35rem 0; background: none; border: 0; color: inherit; font: inherit; letter-spacing: inherit; text-transform: inherit; cursor: pointer; }
  .cat button:disabled { cursor: default; }
  .cat button :global(svg) { transition: transform 0.15s; }
  .cat button :global(.open) { transform: rotate(90deg); }
  .count { color: var(--muted); font-weight: 400; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(19rem, 1fr)); gap: 0.8rem; }
  .card { display: flex; flex-direction: column; gap: 0.55rem; padding: 0.85rem 1rem 0.7rem; min-width: 0; overflow: hidden; }
  .shot { margin: -0.85rem -1rem 0.1rem; width: calc(100% + 2rem); aspect-ratio: 2 / 1; object-fit: cover; background: #000; border-bottom: 1px solid var(--line); }
  .card.off .ico, .card.off .title, .card.off .desc, .card.off .shot { opacity: 0.55; }
  .head { display: flex; align-items: center; gap: 0.7rem; }
  .ico { display: grid; place-items: center; width: 2.2rem; height: 2.2rem; flex: none; border-radius: 6px; background: var(--amber-dim); color: var(--amber); }
  .title { flex: 1; min-width: 0; display: grid; }
  .title strong { font: 600 0.98rem var(--font-display); letter-spacing: 0.03em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .title .mono { font-size: 0.68rem; }
  .desc { margin: 0; color: var(--text-2); font-size: 0.86rem; line-height: 1.35; display: -webkit-box; -webkit-line-clamp: 4; line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
  p.err { margin: 0; font-size: 0.8rem; color: var(--red); }
  .chips { display: flex; flex-wrap: wrap; gap: 0.3rem; }
  .chip { padding: 0.05rem 0.45rem; border: 1px solid var(--line); border-radius: 999px; background: none; color: var(--text-2); font: 400 0.72rem var(--font-body); letter-spacing: 0; text-transform: none; cursor: pointer; }
  .chip:hover { border-color: var(--amber); color: var(--amber); }
  .chip.size { cursor: default; color: var(--muted); border-style: dashed; }
  .chip.size:hover { border-color: var(--line); color: var(--muted); }
  .foot { margin-top: auto; padding-top: 0.5rem; border-top: 1px solid var(--line); display: flex; align-items: center; gap: 0.5rem; min-height: 2.1rem; }
  .state { display: flex; align-items: center; gap: 0.4rem; flex: none; }
  .by { flex: 1; min-width: 0; text-align: right; font-size: 0.74rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .quiet { color: var(--muted); }
</style>
