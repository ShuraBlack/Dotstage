<script>
  import { ExternalLink, Package, ShieldAlert, Trash } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import { attempt, confirmDialog, session } from '../lib/state.svelte.js'
  import Dropzone from '../lib/ui/Dropzone.svelte'
  import Toggle from '../lib/ui/Toggle.svelte'

  let mods = $state([])

  async function load() {
    mods = await api('/mods')
    session.status = await api('/status')
  }
  $effect(() => { load() })

  async function upload(files) {
    for (const file of files) {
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
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Mods</h1>
      <p>{t('Extensions add new elements, data sources and templates. Guide: docs/mods.md')}</p>
    </div>
  </div>

  <div class="stagger">
    <div class="warn panel">
      <ShieldAlert size={18} />
      <span>{t('Mods are Python code and run on the Pi. Only install mods from trusted sources.')}</span>
    </div>

    <Dropzone accept=".zip" multiple={false} onfiles={upload} text={t('Drop a mod ZIP here or click')}
      hint={t('mod.json in the root folder of the ZIP or in exactly one subfolder')} />

    <div class="grid">
      {#each mods as m (m.name)}
        {@const [led, text] = modState(m)}
        <article class="panel mod">
          <div class="panel-head">
            <span class="ico"><Package size={17} /></span>
            <div class="title">
              <strong>{m.name}</strong>
              <span class="mono muted">v{m.version}{#if !m.removable} · {t('built-in')}{/if}</span>
            </div>
            <span class="spacer"></span>
            <Toggle checked={m.enabled} onchange={(on) => toggle(m, on)} label={t('Active')} />
          </div>
          <div class="panel-body">
            {#if m.description}<p>{m.description}</p>{/if}
            {#if m.error}<p class="err mono">{m.error}</p>{/if}
          </div>
          <div class="foot">
            <span class="led-dot {led}"></span><span class="label">{text}</span>
            <span class="spacer"></span>
            {#if m.page && m.enabled}<a class="btn sm" href={m.page}><ExternalLink size={14} /> {t('Open')}</a>{/if}
            {#if m.removable}<button class="btn icon sm ghost" title={t('Delete')} onclick={() => remove(m)}><Trash size={15} /></button>{/if}
          </div>
        </article>
      {/each}
    </div>
  </div>
</div>

<style>
  .stagger { display: grid; gap: 1.2rem; }
  .warn { display: flex; gap: 0.7rem; align-items: center; padding: 0.8rem 1rem; color: var(--text-2); font-size: 0.9rem; }
  .warn :global(svg) { color: var(--amber); flex: none; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(19rem, 1fr)); gap: 1rem; align-items: start; }
  .mod { display: flex; flex-direction: column; }
  .ico { display: grid; place-items: center; width: 2rem; height: 2rem; flex: none; border-radius: 6px; background: var(--amber-dim); color: var(--amber); }
  .title { display: grid; line-height: 1.25; }
  .title strong { font: 600 1rem var(--font-display); letter-spacing: 0.03em; }
  .title .mono { font-size: 0.68rem; }
  .spacer { flex: 1; }
  .panel-body p { margin: 0; color: var(--text-2); font-size: 0.9rem; }
  p.err { color: var(--red) !important; margin-top: 0.5rem !important; }
  .foot { display: flex; align-items: center; gap: 0.5rem; padding: 0.4rem 0.6rem 0.5rem 1rem; border-top: 1px solid var(--line); }
</style>
