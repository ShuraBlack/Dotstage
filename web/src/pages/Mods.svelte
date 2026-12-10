<script>
  import ModResources from '../lib/ModResources.svelte'
  import { ExternalLink, ShieldAlert, Trash } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import { byCategory, modMeta } from '../lib/meta.js'
  import { attempt, catalog, confirmDialog, session } from '../lib/state.svelte.js'
  import Dropzone from '../lib/ui/Dropzone.svelte'
  import Segmented from '../lib/ui/Segmented.svelte'
  import Toggle from '../lib/ui/Toggle.svelte'

  let mods = $state([])
  let query = $state('')
  let show = $state('all')

  async function load() {
    mods = await api('/mods')
    catalog.mods = mods // the Apps menu follows
    session.status = await api('/status')
  }
  $effect(() => { load() })

  async function upload(files) {
    for (const file of files) {
      if (!(await confirmDialog({ title: t('Install mod?'), text: t('"{name}" is Python code. It runs on the Pi with the same rights as Dotstage: your settings, API keys, files and network. Only install it if you trust where it comes from.', { name: file.name }), confirm: t('Install'), danger: true }))) continue
      const form = new FormData()
      form.append('file', file)
      await attempt(() => api('/mods', { method: 'POST', form }), t('{name} installed', { name: file.name }))
    }
    load()
  }

  async function toggle(mod, on) {
    await attempt(() => api(`/mods/${mod.name}/${on ? 'enable' : 'disable'}`, { method: 'POST' }))
    load()
  }

  async function remove(mod) {
    if (!(await confirmDialog({ title: t('Delete mod?'), text: t('"{name}" will be removed. Scenes using its elements can no longer be loaded afterwards.', { name: mod.name }), confirm: t('Delete'), danger: true }))) return
    await attempt(() => api(`/mods/${mod.name}`, { method: 'DELETE' }), t('Deleted'))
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
    return !q || [m.name, modMeta(m.name).label, m.description].some((s) => s?.toLowerCase().includes(q))
  }).map((m) => m.name))
  const active = $derived(mods.filter((m) => m.enabled).length)
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Mods</h1>
      <p>{t('Extensions add new elements, data sources and templates. Guide: docs/extending/mods.md')}</p>
    </div>
  </div>

  <ModResources />

  <div class="install">
    <div class="warn panel">
      <ShieldAlert size={18} />
      <span>{t('Mods are Python code and run on the Pi. Only install mods from trusted sources.')}</span>
    </div>
    <Dropzone accept=".zip" multiple={false} onfiles={upload} text={t('Drop a mod ZIP here or click')}
      hint={t('mod.json in the root folder of the ZIP or in exactly one subfolder')} />
  </div>

  <div class="tools sticky-tools">
    <input class="input search" type="search" bind:value={query} placeholder={t('Search…')} aria-label={t('Search…')} />
    <Segmented size="sm" bind:value={show}
      options={[{ value: 'all', label: `${t('All')} ${mods.length}` }, { value: 'on', label: `${t('Active')} ${active}` }, { value: 'off', label: `${t('Off')} ${mods.length - active}` }]} />
  </div>

  {#each byCategory(shown, (n) => modMeta(n).cat) as [cat, names] (cat)}
    <h4 class="cat">{t(cat)}</h4>
    <div class="panel list">
      {#each names as name (name)}
        {@const m = byName[name]}
        {@const meta = modMeta(name)}
        {@const [led, text] = modState(m)}
        <div class="mod" class:off={!m.enabled}>
          <span class="ico"><meta.icon size={17} /></span>
          <div class="info">
            <div class="title">
              <strong>{meta.label}</strong>
              <span class="mono muted">{m.name} · v{m.version}{#if !m.removable} · {t('built-in')}{/if}</span>
            </div>
            {#if m.description}<p>{m.description}</p>{/if}
            {#if m.error}<p class="err mono">{m.error}</p>{/if}
          </div>
          <div class="ctrl">
            <span class="state"><span class="led-dot {led}"></span><span class="label">{text}</span></span>
            {#if m.page && m.enabled}<a class="btn sm" href={m.page}><ExternalLink size={14} /> {t('Open')}</a>{/if}
            {#if m.removable}<button class="btn icon sm ghost" title={t('Delete')} onclick={() => remove(m)}><Trash size={15} /></button>{/if}
            <Toggle checked={m.enabled} onchange={(on) => toggle(m, on)} label={t('Active')} />
          </div>
        </div>
      {/each}
    </div>
  {:else}
    {#if mods.length}<p class="quiet">{t('No mods match.')}</p>{/if}
  {/each}
</div>

<style>
  .tools { display: flex; flex-wrap: wrap; gap: 0.7rem; align-items: center; margin-bottom: 0.4rem; }
  .search { width: 16rem; max-width: 100%; }
  .cat { margin: 1.4rem 0 0.5rem; color: var(--text-2); font: 600 0.8rem var(--font-display); letter-spacing: 0.06em; text-transform: uppercase; }
  .list { padding: 0; overflow: hidden; }
  .mod { display: flex; align-items: center; gap: 0.9rem; padding: 0.75rem 1rem; }
  .mod + .mod { border-top: 1px solid var(--line); }
  .mod.off .ico, .mod.off .info { opacity: 0.55; }
  .ico { display: grid; place-items: center; width: 2.2rem; height: 2.2rem; flex: none; border-radius: 6px; background: var(--amber-dim); color: var(--amber); }
  .info { flex: 1; min-width: 0; display: grid; gap: 0.15rem; }
  .title { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.2rem 0.6rem; }
  .title strong { font: 600 0.98rem var(--font-display); letter-spacing: 0.03em; }
  .title .mono { font-size: 0.68rem; }
  .info p { margin: 0; color: var(--text-2); font-size: 0.86rem; line-height: 1.35; }
  p.err { color: var(--red) !important; }
  .ctrl { display: flex; align-items: center; gap: 0.5rem; flex: none; }
  .state { display: flex; align-items: center; gap: 0.4rem; min-width: 7.5rem; }
  .quiet { color: var(--muted); }
  .install { display: grid; gap: 0.8rem; margin-bottom: 1rem; }
  .warn { display: flex; gap: 0.7rem; align-items: center; padding: 0.8rem 1rem; color: var(--text-2); font-size: 0.9rem; }
  .warn :global(svg) { color: var(--amber); flex: none; }

  @media (max-width: 700px) {
    .mod { flex-wrap: wrap; align-items: flex-start; }
    .info { flex-basis: calc(100% - 3.2rem); }
    .ctrl { width: 100%; padding-left: 3.1rem; }
    .state { min-width: 0; margin-right: auto; }
  }
</style>
