<script>
  // System → Updates: versions, check, install, roll back and the updater's console.
  import { Download, RefreshCw, RotateCcw, TriangleAlert } from '@lucide/svelte'
  import { api } from './api.js'
  import { t } from './i18n.js'
  import { SETTINGS_FIELDS } from './meta.js'
  import { poll } from './poll.js'
  import { attempt, confirmDialog } from './state.svelte.js'
  import { atEnd } from './util.js'
  import SchemaForm from './SchemaForm.svelte'

  let { settings, schema, update = $bindable() } = $props() // update: GET /api/update, the page needs it too
  const busy = $derived(update && (update.pending || ['checking', 'installing'].includes(update.state)))

  async function loadUpdate() {
    update = await api('/update')
  }
  $effect(() => {
    attempt(loadUpdate)
    let n = 0
    return poll(() => (busy || ++n % 5 === 0) && loadUpdate(), 2000) // every 10 s while nothing is going on
  })

  let updatePinned = true // scrolled to the bottom: follow new lines
  async function updateAction(action, text) {
    if (text && !(await confirmDialog({ title: 'Update', text, confirm: t('Continue'), danger: action === 'rollback' }))) return
    updatePinned = true
    await attempt(() => api(`/update/${action}`, { method: 'POST' }), t('Requested'))
    loadUpdate()
  }
</script>

<section class="panel" id="updates">
  <div class="panel-head"><span class="label">Updates</span></div>
  <div class="panel-body grid">
    {#if update}
      <div class="versions">
        <div><span class="label">{t('Installed')}</span><strong class="mono">v{update.running_version}</strong></div>
        <div><span class="label">{t('Latest')}</span><strong class={['mono', { new: update.available }]}>{update.latest ? `v${update.latest}` : '–'}</strong></div>
        {#if update.repo}<div><span class="label">{t('Source')}</span><span class="mono dim">{update.repo}</span></div>{/if}
      </div>
      {#if !update.installed}
        <p class="note">{t('The updater is set up by the installer (systemd). Not available in this environment.')}</p>
      {:else}
        {#if busy}<p class="dim"><span class="led-dot warn pulse"></span> {update.state === 'installing' ? t('Installing…') : t('Checking…')} {update.message ?? ''}</p>
        {:else if update.state === 'error'}<p class="err">{update.message}</p>
        {:else if update.message}<p class="dim">{update.message}</p>{/if}
        <div class="row">
          <button class="btn" disabled={busy} onclick={() => updateAction('check')}><RefreshCw size={14} /> {t('Check for updates')}</button>
          {#if update.available}
            <button class="btn primary" disabled={busy} onclick={() => updateAction('apply', t('Update to v{version}? Dotstage will restart afterwards.', { version: update.latest }))}><Download size={14} /> {t('Install')}</button>
          {/if}
          {#if update.previous}
            <button class="btn danger" disabled={busy} onclick={() => updateAction('rollback', t('Roll back to {version}?', { version: update.previous }))}><RotateCcw size={14} /> {t('Roll back to {version}', { version: update.previous })}</button>
          {/if}
        </div>
        {#if update.log && (busy || update.state !== 'idle')}
          <span class="label">{t('Console')}</span>
          <pre class="notes console" {@attach (el) => { update.log; if (updatePinned) el.scrollTop = el.scrollHeight }}
            onscroll={(e) => { updatePinned = atEnd(e.currentTarget) }}>{update.log}</pre>
        {/if}
        {#if update.available && update.notes}<pre class="notes">{update.notes}</pre>{/if}
      {/if}
      <SchemaForm {schema} value={settings} fields={SETTINGS_FIELDS} skip={Object.keys(schema.properties).filter((k) => !['auto_update', 'update_prereleases'].includes(k))} collapsed={[]} />
      {#if settings.update_prereleases}<div class="banner" role="alert"><TriangleAlert size={16} /><span>{t('Pre-releases are for testing and can break things. Turning this off again does not go back by itself: roll back, or wait for the next regular release.')}</span></div>{/if}
    {/if}
  </div>
</section>

<style>
  section { scroll-margin-top: 4.5rem; }
  .note { margin: 0 0 0.8rem; color: var(--muted); font-size: 0.86rem; }
  .grid { display: grid; gap: 0.8rem; }
  .grid .note { margin: 0; }
  pre { margin: 0; padding: 0.8rem; white-space: pre-wrap; word-break: break-all; background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text-2); }
  .versions { display: flex; gap: 2rem; flex-wrap: wrap; }
  .versions div { display: grid; gap: 0.15rem; }
  .versions strong { font-size: 1rem; }
  .new { color: var(--amber); }
  .row { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .err { color: var(--red); margin: 0; overflow-wrap: anywhere; }
  .dim { margin: 0; display: flex; align-items: center; gap: 0.5rem; overflow-wrap: anywhere; }
  .notes { max-height: 14rem; overflow: auto; }
  .console { font: 0.72rem/1.5 var(--font-mono); }
</style>
