<script>
  // System → Data & backup: the whole setup as one file, and the automatic backups.
  import { untrack } from 'svelte'
  import { ChevronRight, Download, Save, Upload } from '@lucide/svelte'
  import { api } from './api.js'
  import { fmtBytes } from './bytes.js'
  import { t } from './i18n.js'
  import { attempt, confirmDialog, loadCatalog, notify } from './state.svelte.js'
  import NumberInput from './ui/NumberInput.svelte'
  import Segmented from './ui/Segmented.svelte'
  import Toggle from './ui/Toggle.svelte'

  let { settings, dirty, onimport } = $props()

  // whole setup as one file (api /export, /import)
  let exportKeys = $state(false)
  let exportExtras = $state(false)
  // extra parts (transfer.EXTRAS): only in exports/backups with extras, only restored when chosen
  const EXTRAS = { location: t('Location'), logins: t('Account logins'), hardware: t('Hardware & server'), mods: t('Installed mods') }
  // key -> restore it; every key set: bind:checked on undefined throws (Toggle has a default)
  let importExtras = $state(Object.fromEntries(Object.keys(EXTRAS).map((k) => [k, false])))
  const extraNames = (list) => list.map((e) => EXTRAS[e] ?? e).join(', ')
  let imported = $state(null)
  let picker = $state()
  let file = $state.raw(null) // chosen for the import; its options show below
  function pickFile(e) {
    if (!e.target.files[0]) return
    file = e.target.files[0]
    e.target.value = '' // the same file can be picked again
    imported = null
  }
  async function importFile() {
    if (dirty) return notify(t('Save or undo your changes first: the import replaces the settings'), true)
    const chosen = Object.keys(EXTRAS).filter((k) => importExtras[k])
    const mods = chosen.includes('mods')
    if (mods && !(await confirmDialog({ title: t('Import this setup?'), confirm: t('Import'), danger: true, text: t('The mods in the file are Python code and run on the Pi after a restart. Only restore them from your own backups or sources you trust.') }))) return
    const form = new FormData()
    form.append('file', file)
    const r = await attempt(() => api(`/import?extras=${chosen.join(',')}`, { method: 'POST', form }), t('Imported'))
    if (!r) return
    imported = r
    if (!r.extras_not_chosen.length) file = null // else they can be switched on for another go
    onimport()
    attempt(() => loadCatalog(api))
  }
  // automatic backups (settings.backup*, api /backups)
  let backups = $state(null)
  let serverOpen = $state(untrack(() => !!settings.backup_url)) // only at the start: not while typing the address
  const loadBackups = async () => { backups = await api('/backups') }
  $effect(() => { attempt(loadBackups) })
  async function backupNow() {
    const r = await attempt(() => api('/backups', { method: 'POST' }))
    if (r) notify(r.error || t('Backup written'), !!r.error)
    loadBackups()
  }
</script>

<section class="panel">
  <div class="panel-head"><span class="label">{t('Export')}</span></div>
  <div class="panel-body grid">
    <p class="note">{t('Your whole setup as one file to give to someone: scenes, playlists, services, global values, uploaded files and display settings. Panel hardware, server settings, location, account logins (e.g. Spotify) and installed mods only with extra data; never the password, webhook token or Wi-Fi networks.')}</p>
    <label class="opt"><Toggle bind:checked={exportKeys} label={t('Include the API keys of the services')} /> {t('Include the API keys of the services')}</label>
    {#if exportKeys}<p class="note warn">{t('Only give this file to people you trust: anyone with it can use your API keys.')}</p>{/if}
    <label class="opt"><Toggle bind:checked={exportExtras} label={t('Include extra data')} /> {t('Include extra data: location, account logins, hardware & server settings, installed mods')}</label>
    {#if exportExtras}<p class="note warn">{t('For your own backups and moving to a new Pi: the file holds your account logins (e.g. Spotify), so keep it private.')}</p>{/if}
    <div class="actions">
      <a class="btn" href={`/api/export?keys=${exportKeys}&extras=${exportExtras}`} download><Download size={14} /> {t('Export')}</a>
    </div>
  </div>
</section>

<section class="panel">
  <div class="panel-head"><span class="label">{t('Import')}</span></div>
  <div class="panel-body grid">
    <p class="note">{t('Scenes, services and playlists with the same ID are replaced; everything else stays.')}</p>
    <div class="actions">
      <button class="btn" onclick={() => picker.click()}><Upload size={14} /> {t('Choose file…')}</button>
      <input bind:this={picker} type="file" accept=".zip,application/zip" hidden onchange={pickFile} />
      {#if file}<span class="mono dim">{file.name}</span>{/if}
    </div>
    {#if file}
      <div class="extras">
        <span class="note">{t('Also restore (if the file has it):')}</span>
        {#each Object.entries(EXTRAS) as [key, label] (key)}
          <label class="opt"><Toggle bind:checked={importExtras[key]} {label} /> {label}</label>
        {/each}
      </div>
      <div class="actions">
        <button class="btn primary" onclick={importFile}>{t('Import')}</button>
        <button class="btn ghost" onclick={() => (file = null)}>{t('Cancel')}</button>
      </div>
    {/if}
    {#if imported}
      <div class="report">
        <p>{t('Imported: {s} scenes, {p} playlists, {v} services, {a} files.', { s: imported.scenes.length, p: imported.playlists.length, v: imported.services.length, a: imported.assets.length })}</p>
        {#if imported.extras.length}<p>{t('Also restored: {parts}', { parts: extraNames(imported.extras) })}</p>{/if}
        {#if imported.extras_not_chosen.length}<p class="warn">{t('Also in the file, not restored: {parts}. Switch them on above and import again.', { parts: extraNames(imported.extras_not_chosen) })}</p>{/if}
        {#if imported.needed_mods.length && imported.extras.includes('mods')}<p class="warn">{t('Restart Dotstage to load the restored mods, then import the file again to get the skipped parts.')}</p>
        {:else if imported.needed_mods.length}<p class="warn">{t('Install these mods to get the skipped parts: {mods}', { mods: imported.needed_mods.join(', ') })}</p>{/if}
        {#if Object.keys(imported.skipped).length}
          <p class="warn">{t('Skipped:')}</p>
          <ul>{#each Object.entries(imported.skipped) as [what, why] (what)}<li><span class="mono">{what}</span>: {why}</li>{/each}</ul>
        {/if}
        {#if imported.missing_assets.length}<p class="warn">{t('Missing files (upload them under Assets): {names}', { names: imported.missing_assets.join(', ') })}</p>{/if}
        {#if imported.restart_required}<p class="note">{t('Some settings take effect after a restart.')}</p>{/if}
      </div>
    {/if}
  </div>
</section>

<section class="panel">
  <div class="panel-head"><span class="label">{t('Automatic backups')}</span></div>
  <div class="panel-body grid">
    <p class="note">{t('The same file as Export, made regularly and kept on the Pi. To restore one, download it and use Import.')}</p>
    <Segmented size="sm" bind:value={settings.backup}
      options={[{ value: 'off', label: t('Off') }, { value: 'daily', label: t('Daily') }, { value: 'weekly', label: t('Weekly') }]} />
    {#if settings.backup !== 'off'}
      <div class="rule">{t('Keep the newest')} <div class="bright"><NumberInput bind:value={settings.backup_keep} min={1} max={100} /></div></div>
    {/if}
    <label class="opt"><Toggle bind:checked={settings.backup_keys} label={t('Include the API keys of the services')} /> {t('Include the API keys of the services')}</label>
    <label class="opt"><Toggle bind:checked={settings.backup_extras} label={t('Include extra data')} /> {t('Include extra data: location, account logins, hardware & server settings, installed mods')}</label>
    <details class="fold server" bind:open={serverOpen}>
      <summary><span class="label">{t('Backup server (WebDAV, optional)')}</span><span class="spacer"></span><ChevronRight size={16} class="chev" /></summary>
      <div class="grid">
        <p class="note">{t('Each backup is also uploaded to this folder, e.g. Nextcloud, Synology or a Hetzner Storage Box. Use https: with http the password goes over the network unencrypted.')}</p>
        <input class="input mono" placeholder="https://cloud.example.com/remote.php/dav/files/me/dotstage" bind:value={settings.backup_url} />
        <div class="row">
          <input class="input" placeholder={t('User')} bind:value={settings.backup_user} autocomplete="off" />
          <input class="input" type="password" placeholder={t('Password (empty = unchanged)')} bind:value={settings.backup_password} autocomplete="new-password" />
        </div>
      </div>
    </details>
    {#if dirty}<p class="note warn">{t('Save to apply the backup settings.')}</p>{/if}
    {#if backups?.error}<p class="err">{backups.error}</p>{/if}
    {#if backups?.files.length}
      <ul class="files">{#each backups.files as f (f.name)}<li><a href={`/api/backups/${f.name}`} download><Download size={13} /> {new Date(f.time * 1000).toLocaleString()}</a> <span class="dim">{fmtBytes(f.bytes)}</span></li>{/each}</ul>
    {/if}
    <div class="actions"><button class="btn" disabled={dirty} onclick={backupNow}><Save size={14} /> {t('Back up now')}</button></div>
  </div>
</section>

<style>
  .note { margin: 0 0 0.8rem; color: var(--muted); font-size: 0.86rem; }
  .warn { color: var(--amber); }
  .actions { display: flex; gap: 0.6rem; flex-wrap: wrap; }
  .server { border-block: 1px solid var(--line); }
  .server > summary { padding: 0.7rem 0; }
  .server > .grid { padding-bottom: 1rem; }
  .files { margin: 0; padding: 0; list-style: none; display: grid; gap: 0.3rem; font-size: 0.88rem; }
  .files li { display: flex; gap: 0.8rem; align-items: center; }
  .files a { display: inline-flex; gap: 0.35rem; align-items: center; }
  .extras { display: flex; flex-wrap: wrap; align-items: center; column-gap: 1.2rem; }
  .extras .note { flex-basis: 100%; margin-bottom: 0.4rem; }
  .extras .opt { margin: 0; }
  .opt { display: flex; align-items: center; gap: 0.6rem; margin-bottom: 0.6rem; cursor: pointer; }
  .report { font-size: 0.88rem; }
  .report p { margin: 0.3rem 0; }
  .report ul { margin: 0.2rem 0 0.4rem; padding-left: 1.2rem; color: var(--text-2); }
  .grid { display: grid; gap: 0.8rem; }
  .grid .note { margin: 0; }
  .rule { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
  .bright { width: 9rem; }
  .row { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .err { color: var(--red); margin: 0; overflow-wrap: anywhere; }
  .dim { margin: 0; display: flex; align-items: center; gap: 0.5rem; overflow-wrap: anywhere; }
</style>
