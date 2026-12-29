<script>
  import { Bell, Copy, Download, Hourglass, KeyRound, LogOut, Network, Pencil, Plus, Power, RefreshCw, RotateCcw, RotateCw, Save, Send, Trash, TriangleAlert, Upload, Wifi } from '@lucide/svelte'
  import SchemaForm from '../lib/SchemaForm.svelte'
  import WifiPanel from '../lib/WifiPanel.svelte'
  import NumberInput from '../lib/ui/NumberInput.svelte'
  import Segmented from '../lib/ui/Segmented.svelte'
  import TimeWindow from '../lib/ui/TimeWindow.svelte'
  import Toggle from '../lib/ui/Toggle.svelte'
  import { api } from '../lib/api.js'
  import { fmtBytes } from '../lib/bytes.js'
  import { lang, setLang, t } from '../lib/i18n.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { SETTINGS_FIELDS } from '../lib/meta.js'
  import { rebase } from '../lib/rebase.js'
  import { attempt, confirmDialog, copyText, guardLeave, loadCatalog, notify, restartDotstage, session, setSchedule } from '../lib/state.svelte.js'

  let { onlogout } = $props()
  let settings = $state(null)
  let schema = $state(null)
  let saved = $state('')
  let update = $state(null)
  let pw = $state({ old: '', new: '', repeat: '' })
  let https = $state(null) // { port, error, own_ca } of the running process

  async function load() {
    const r = await api('/settings')
    settings = r.settings
    schema = r.schema
    https = r.https
    saved = JSON.stringify(r.settings)
  }
  // built-in screens you can redesign as scenes
  let screens = $state([])
  const loadScreens = async () => { screens = await api('/screens') }
  const SCREENS = {
    boot: { icon: Power, label: t('Boot'), text: t('While Dotstage starts, instead of the Dotstage logo.') },
    notification: { icon: Bell, label: t('Notification'), text: t('Shown over everything when a notification comes in.') },
    update: { icon: Download, label: t('Update'), text: t('While an update installs.') },
    'wifi-setup': { icon: Wifi, label: t('Wi-Fi setup'), text: t('QR code and password while the setup hotspot is open.') },
    'ip-address': { icon: Network, label: t('IP address'), text: t('The new address after connecting to a network.') },
    idle: { icon: Hourglass, label: t('Idle'), text: t('While no scene can play, e.g. no scenes yet or nothing in its time window.') },
  }
  async function editScreen(id) {
    if (await attempt(() => api(`/screens/${id}`, { method: 'POST' }))) location.hash = `#/scenes/${id}`
  }
  async function resetScreen(id) {
    if (!(await confirmDialog({ title: t('Reset to the built-in look?'), text: t('Your scene "{id}" will be deleted.', { id }), confirm: t('Reset'), danger: true }))) return
    if (await attempt(() => api(`/scenes/${id}`, { method: 'DELETE' }), t('Reset'))) loadScreens()
  }
  const testNotification = () => attempt(() => api('/notify', { method: 'POST', body: { title: t('Front door'), text: t('Someone rang the bell') } }), t('Sent'))

  async function loadUpdate() {
    update = await api('/update')
  }
  $effect(() => {
    attempt(load)
    attempt(loadScreens)
    attempt(loadUpdate)
    attempt(loadBackups)
    const t = setInterval(() => loadUpdate().catch(() => {}), 2000) // fails while Dotstage restarts
    return () => clearInterval(t)
  })

  // the server's recent log (RAM, last 1000 lines): only new lines every 3 s while this page is open
  let logLines = $state([])
  let logLevel = $state('INFO')
  let logLast = 0 // plain, not $state: the effect below must not rerun on every poll
  const atEnd = (el) => el.scrollTop + el.clientHeight >= el.scrollHeight - 8
  let logPinned = true // scrolled to the bottom: follow new lines
  const RANK = { DEBUG: 0, INFO: 1, WARNING: 2, ERROR: 3, CRITICAL: 4 }
  const shownLog = $derived(logLines.filter((l) => (RANK[l.level] ?? 1) >= RANK[logLevel]))
  const logText = (l) => `${new Date(l.time * 1000).toLocaleString()} ${l.level} ${l.name}: ${l.text}`
  async function pollLogs() {
    if (document.hidden) return
    const fresh = await api(`/system/logs?after=${logLast}`)
    if (!fresh.length) return
    logLines = fresh[0].n <= logLast ? fresh : [...logLines, ...fresh].slice(-1000) // restarted: start over
    logLast = fresh.at(-1).n
  }
  $effect(() => {
    pollLogs().catch(() => {})
    const timer = setInterval(() => pollLogs().catch(() => {}), 3000) // fails while Dotstage restarts
    return () => clearInterval(timer)
  })

  const dirty = $derived(settings && JSON.stringify(settings) !== saved)
  guardLeave(() => dirty)
  const matrixSchema = $derived(schema?.$defs?.MatrixConfig)

  async function save() {
    const mine = $state.snapshot(settings)
    // only what was edited here: brightness, schedule and more can change elsewhere meanwhile
    const body = await attempt(async () => {
      const next = rebase(JSON.parse(saved), mine, (await api('/settings')).settings)
      await api('/settings', { method: 'PUT', body: next })
      return next
    }, t('Saved'))
    if (!body) return
    settings = rebase(mine, $state.snapshot(settings), body) // plus what was typed while saving
    saved = JSON.stringify(body)
    session.status = await api('/status')
  }

  let updatePinned = true // like logPinned, for the update console
  async function updateAction(action, text) {
    if (text && !(await confirmDialog({ title: 'Update', text, confirm: t('Continue'), danger: action === 'rollback' }))) return
    updatePinned = true
    await attempt(() => api(`/update/${action}`, { method: 'POST' }), t('Requested'))
    loadUpdate()
  }

  async function shutDown() {
    if (!(await confirmDialog({ title: t('Shut down the Pi?'), text: t('Dotstage stops and the Pi powers off. To start it again, unplug the power and plug it back in.'), confirm: t('Shut down'), danger: true }))) return
    await attempt(() => api('/poweroff', { method: 'POST' }), t('Shutting down…'))
  }

  async function changePassword(e) {
    e.preventDefault()
    if (pw.new !== pw.repeat) return notify(t('Passwords do not match'), true)
    if (await attempt(() => api('/password', { method: 'POST', body: { old: pw.old, new: pw.new } }), t('Password changed'))) {
      pw = { old: '', new: '', repeat: '' }
    }
  }

  async function copy(text, what) {
    if (await copyText(text)) notify(t('{name} copied', { name: what }))
    else notify(t('Copy failed'), true)
  }

  const sections = [
    ['matrix', t('Matrix hardware')], ['display', t('Display & server')], ['wifi', t('Wi-Fi')], ['schedule', t('Schedule')], ['screens', t('Screens')], ['notify', t('Notifications')],
    ['transfer', t('Export & import')], ['updates', 'Updates'], ['logs', t('Log')], ['security', t('Security')],
  ]
  // whole setup as one file (api /export, /import)
  let exportKeys = $state(false)
  let exportExtras = $state(false)
  // extra parts (transfer.EXTRAS): only in exports/backups with extras, only restored when chosen
  const EXTRAS = { location: t('Location'), logins: t('Account logins'), hardware: t('Hardware & server'), mods: t('Installed mods') }
  // key -> restore it; every key set: bind:checked on undefined throws (Toggle has a default)
  let importExtras = $state(Object.fromEntries(Object.keys(EXTRAS).map((k) => [k, false])))
  const extraNames = (list) => list.map((e) => EXTRAS[e] ?? e).join(', ')
  let imported = $state(null)
  async function importFile(e) {
    const file = e.target.files[0]
    e.target.value = '' // the same file can be picked again
    if (dirty) return notify(t('Save or undo your changes first: the import replaces the settings'), true)
    const chosen = Object.keys(EXTRAS).filter((k) => importExtras[k])
    const mods = chosen.includes('mods')
    let text = t('Scenes, services and playlists with the same ID are replaced; everything else stays.')
    if (mods) text += ' ' + t('The mods in the file are Python code and run on the Pi after a restart. Only restore them from your own backups or sources you trust.')
    if (!file || !(await confirmDialog({ title: t('Import this setup?'), text, confirm: t('Import'), danger: mods }))) return
    const form = new FormData()
    form.append('file', file)
    const r = await attempt(() => api(`/import?extras=${chosen.join(',')}`, { method: 'POST', form }), t('Imported'))
    if (!r) return
    imported = r
    for (const refresh of [load, loadScreens, () => loadCatalog(api)]) attempt(refresh)
  }
  // automatic backups (settings.backup*, api /backups)
  let backups = $state(null)
  const loadBackups = async () => { backups = await api('/backups') }
  async function backupNow() {
    const r = await attempt(() => api('/backups', { method: 'POST' }))
    if (r) notify(r.error || t('Backup written'), !!r.error)
    loadBackups()
  }
  let os = $state(/Win/.test(navigator.userAgent) ? 'windows' : 'linux')
  const body = $derived(`{"title": "${t('Front door')}", "text": "${t('Someone rang the bell')}"}`)
  const webhook = $derived(!settings ? '' : os === 'windows'
    // UTF8 bytes: Windows PowerShell 5.1 would send a string body as Latin-1 (umlauts break)
    ? `Invoke-RestMethod -Method Post -Uri http://${location.host}/api/notify \`\n  -Headers @{ Authorization = "Bearer ${settings.notify_token}" } \`\n  -ContentType "application/json" \`\n  -Body ([Text.Encoding]::UTF8.GetBytes('${body}'))`
    : `curl -X POST http://${location.host}/api/notify \\\n  -H "Authorization: Bearer ${settings.notify_token}" \\\n  -H "Content-Type: application/json" \\\n  -d '${body}'`)
  const busy = $derived(update && (update.pending || ['checking', 'installing'].includes(update.state)))
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>System <HelpButton doc="using/web-interface.md#system" /></h1>
      <p>{t('Hardware, server, updates and access.')}</p>
    </div>
    <button class="btn" onclick={async () => (await confirmDialog({ title: t('Restart Dotstage?'), text: t('The display and the web interface are unavailable for a few seconds.'), confirm: t('Restart') })) && restartDotstage(api)}>
      <RotateCw size={15} /> {t('Restart')}
    </button>
    {#if update?.installed}
      <button class="btn" onclick={shutDown}><Power size={15} /> {t('Shut down')}</button>
    {/if}
    <button class="btn primary" disabled={!dirty} onclick={save}><Save size={15} /> {t('Save')}</button>
  </div>

  <div class="layout">
    <nav class="toc">
      {#each sections as [id, label]}
        <a href={`#/settings`} onclick={(e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' }) }}>{label}</a>
      {/each}
    </nav>

    <div class="sections stagger">
      {#if settings && schema}
        <section class="panel" id="matrix">
          <div class="panel-head"><span class="label">{t('Matrix hardware')}</span><span class="spacer"></span><span class="chip">{t('applies after restart')}</span></div>
          <div class="panel-body">
            <p class="note">{t("Matches the library's")} <span class="mono">--led-*</span>{t(' options. Only brightness applies immediately.')}</p>
            <SchemaForm
              schema={matrixSchema} defs={schema.$defs} value={settings.matrix} fields={SETTINGS_FIELDS}
              groupOrder={['Panel', 'Image', 'Panel type', 'Timing', 'System'].map((g) => t(g))} collapsed={['Panel type', 'Timing', 'System'].map((g) => t(g))}
            />
          </div>
        </section>

        <section class="panel" id="display">
          <div class="panel-head"><span class="label">{t('Display & server')}</span></div>
          <div class="panel-body">
            <SchemaForm
              {schema} value={settings} fields={SETTINGS_FIELDS}
              skip={['matrix', 'password_hash', 'notify_token', 'auto_update', 'update_prereleases', 'schedule', 'schedule_on', 'show_ip', 'wifi_hotspot', 'backup', 'backup_keep', 'backup_keys', 'backup_extras', 'backup_url', 'backup_user', 'backup_password']}
              groupOrder={['Display', 'Location', 'Server'].map((g) => t(g))} collapsed={[]}
            />
            {#if settings.https || https?.port}
              <div class="tls">
                {#if https?.port}<p class="dim"><span class="led-dot on"></span> {t('HTTPS is active on port {port}.', { port: https.port })}</p>
                {:else if https?.error}<p class="err">{t('HTTPS is not running: {error}', { error: https.error })}</p>
                {:else}<p class="dim">{t('HTTPS starts after a restart.')}</p>{/if}
                {#if https?.own_ca && !settings.https_cert}
                  <p class="note">{t('Install it once on each device, then the browser trusts Dotstage without a warning.')}</p>
                  <div class="row"><a class="btn sm" href="/api/tls/ca.crt" download="dotstage-ca.crt"><Download size={14} /> {t('Download certificate')}</a></div>
                  <ul class="note steps">
                    <li>{t('iPhone: open the file, Settings → Profile downloaded → Install, then Settings → General → About → Certificate Trust Settings → turn on.')}</li>
                    <li>{t('Android: Settings → Security → Encryption & credentials → Install a certificate → CA certificate.')}</li>
                    <li>{t('Windows: open the file → Install certificate → Local machine → "Trusted Root Certification Authorities". macOS: open it in Keychain Access and set it to "Always trust".')}</li>
                  </ul>
                {/if}
              </div>
            {/if}
          </div>
        </section>

        <section class="panel" id="wifi">
          <div class="panel-head"><span class="label">{t('Wi-Fi')}</span></div>
          <div class="panel-body"><WifiPanel {settings} /></div>
        </section>

        <section class="panel" id="schedule">
          <div class="panel-head">
            <span class="label">{t('Schedule')}</span>
            <Toggle checked={session.status?.schedule_on ?? true} onchange={(on) => setSchedule(api, on)} label={t('Schedule')} />
            <span class="spacer"></span>
            <button class="btn sm" onclick={() => settings.schedule.push({ start: '23:00', end: '08:00', days: [], brightness: 0 })}><Plus size={13} /> {t('Time window')}</button>
          </div>
          <div class="panel-body grid">
            <p class="note">{t('Brightness by time of day, e.g. off at night (0 %). Outside the windows the brightness from the matrix settings applies.')}</p>
            <p class="note">{t('The switch also covers playlists with time windows (Playlist page) and applies at once, e.g. off while you are on holiday. It is also in the brightness menu at the top.')}</p>
            {#each settings.schedule as rule, i (i)}
              <div class="win">
                <TimeWindow bind:value={settings.schedule[i]}>
                  <span class="light">
                    <span class="bright"><NumberInput bind:value={rule.brightness} min={0} max={100} step={5} /></span>
                    <span class="label">{rule.brightness === 0 ? t('Off') : '%'}</span>
                    <button class="btn icon ghost" title={t('Remove')} onclick={() => settings.schedule.splice(i, 1)}><Trash size={15} /></button>
                  </span>
                </TimeWindow>
              </div>
            {/each}
          </div>
        </section>

        <section class="panel" id="screens">
          <div class="panel-head"><span class="label">{t('Screens')}</span></div>
          <div class="panel-body grid">
            <p class="note">{t('Design these like any scene. Edit starts from the built-in look; reset brings it back.')}</p>
            {#each screens as s (s.id)}
              {@const m = SCREENS[s.id]}
              <div class="screen">
                <m.icon size={18} />
                <div class="grow">
                  <strong>{m.label}</strong> <span class="chip" class:own={s.custom}>{s.custom ? t('Own scene') : t('Built-in')}</span>
                  <p class="note">{m.text}</p>
                </div>
                {#if s.id === 'notification'}
                  <button class="btn sm ghost" onclick={testNotification}><Send size={14} /> {t('Test')}</button>
                {/if}
                <button class="btn sm" onclick={() => editScreen(s.id)}><Pencil size={14} /> {t('Edit')}</button>
                {#if s.custom}
                  <button class="btn sm ghost" title={t('Reset to the built-in look')} onclick={() => resetScreen(s.id)}><RotateCcw size={14} /></button>
                {/if}
              </div>
            {/each}
          </div>
        </section>

        <section class="panel" id="notify">
          <div class="panel-head"><span class="label">{t('Notifications via webhook')}</span></div>
          <div class="panel-body grid">
            <p class="note">{t('Other systems (e.g. Home Assistant) use this token to send messages to Dotstage.')}</p>
            <div class="token">
              <input class="input mono" readonly value={settings.notify_token} />
              <button class="btn icon" title={t('Copy token')} onclick={() => copy(settings.notify_token, 'Token')}><Copy size={15} /></button>
            </div>
            <Segmented size="sm" bind:value={os}
              options={[{ value: 'linux', label: 'Linux / macOS (curl)' }, { value: 'windows', label: 'Windows (PowerShell)' }]} />
            <div class="code">
              <pre class="mono">{webhook}</pre>
              <button class="btn sm ghost copy" onclick={() => copy(webhook, t('Example'))}><Copy size={13} /> {t('Copy')}</button>
            </div>
          </div>
        </section>

        <section class="panel" id="transfer">
          <div class="panel-head"><span class="label">{t('Export & import')}</span></div>
          <div class="panel-body grid">
            <p class="note">{t('Your whole setup as one file to give to someone: scenes, playlists, services, global values, uploaded files and display settings. Panel hardware, server settings, location, account logins (e.g. Spotify) and installed mods only with extra data; never the password, webhook token or Wi-Fi networks.')}</p>
            <label class="opt"><Toggle bind:checked={exportKeys} label={t('Include the API keys of the services')} /> {t('Include the API keys of the services')}</label>
            {#if exportKeys}<p class="note warn">{t('Only give this file to people you trust: anyone with it can use your API keys.')}</p>{/if}
            <label class="opt"><Toggle bind:checked={exportExtras} label={t('Include extra data')} /> {t('Include extra data: location, account logins, hardware & server settings, installed mods')}</label>
            {#if exportExtras}<p class="note warn">{t('For your own backups and moving to a new Pi: the file holds your account logins (e.g. Spotify), so keep it private.')}</p>{/if}
            <div class="actions">
              <a class="btn" href={`/api/export?keys=${exportKeys}&extras=${exportExtras}`} download><Download size={14} /> {t('Export')}</a>
              <label class="btn"><Upload size={14} /> {t('Import…')}<input type="file" accept=".zip,application/zip" hidden onchange={importFile} /></label>
            </div>
            <div class="extras">
              <span class="note">{t('When importing, also restore (if the file has it):')}</span>
              {#each Object.entries(EXTRAS) as [key, label] (key)}
                <label class="opt"><Toggle bind:checked={importExtras[key]} {label} /> {label}</label>
              {/each}
            </div>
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
            <div class="backup">
              <span class="label">{t('Automatic backups')}</span>
              <p class="note">{t('The same file as Export, made regularly and kept on the Pi. To restore one, download it and use Import.')}</p>
              <Segmented size="sm" bind:value={settings.backup}
                options={[{ value: 'off', label: t('Off') }, { value: 'daily', label: t('Daily') }, { value: 'weekly', label: t('Weekly') }]} />
              {#if settings.backup !== 'off'}
                <div class="rule">{t('Keep the newest')} <div class="bright"><NumberInput bind:value={settings.backup_keep} min={1} max={100} /></div></div>
              {/if}
              <label class="opt"><Toggle bind:checked={settings.backup_keys} label={t('Include the API keys of the services')} /> {t('Include the API keys of the services')}</label>
              <label class="opt"><Toggle bind:checked={settings.backup_extras} label={t('Include extra data')} /> {t('Include extra data: location, account logins, hardware & server settings, installed mods')}</label>
              <span class="label">{t('Backup server (WebDAV, optional)')}</span>
              <p class="note">{t('Each backup is also uploaded to this folder, e.g. Nextcloud, Synology or a Hetzner Storage Box. Use https: with http the password goes over the network unencrypted.')}</p>
              <input class="input mono" placeholder="https://cloud.example.com/remote.php/dav/files/me/dotstage" bind:value={settings.backup_url} />
              <div class="row">
                <input class="input" placeholder={t('User')} bind:value={settings.backup_user} autocomplete="off" />
                <input class="input" type="password" placeholder={t('Password (empty = unchanged)')} bind:value={settings.backup_password} autocomplete="new-password" />
              </div>
              {#if dirty}<p class="note warn">{t('Save to apply the backup settings.')}</p>{/if}
              {#if backups?.error}<p class="err">{backups.error}</p>{/if}
              {#if backups?.files.length}
                <ul class="files">{#each backups.files as f (f.name)}<li><a href={`/api/backups/${f.name}`} download><Download size={13} /> {new Date(f.time * 1000).toLocaleString()}</a> <span class="dim">{fmtBytes(f.bytes)}</span></li>{/each}</ul>
              {/if}
              <div class="actions"><button class="btn" disabled={dirty} onclick={backupNow}><Save size={14} /> {t('Back up now')}</button></div>
            </div>
          </div>
        </section>

        <section class="panel" id="updates">
          <div class="panel-head"><span class="label">Updates</span></div>
          <div class="panel-body grid">
            {#if update}
              <div class="versions">
                <div><span class="label">{t('Installed')}</span><strong class="mono">v{update.running_version}</strong></div>
                <div><span class="label">{t('Latest')}</span><strong class="mono" class:new={update.available}>{update.latest ? `v${update.latest}` : '–'}</strong></div>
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

        <section class="panel" id="logs">
          <div class="panel-head">
            <span class="label">{t('Log')}</span><span class="spacer"></span>
            <Segmented size="sm" bind:value={logLevel}
              options={[{ value: 'INFO', label: t('All') }, { value: 'WARNING', label: t('Warnings') }, { value: 'ERROR', label: t('Errors') }]} />
            <button class="btn sm" disabled={!shownLog.length} onclick={() => copy(shownLog.map(logText).join('\n'), t('Log'))}><Copy size={14} /> {t('Copy')}</button>
          </div>
          <div class="panel-body grid">
            <div class="log" {@attach (el) => { shownLog; if (logPinned) el.scrollTop = el.scrollHeight }}
              onscroll={(e) => { logPinned = atEnd(e.currentTarget) }}>
              {#each shownLog as l (l.n)}
                <div class={l.level.toLowerCase()} title={logText(l)}><span class="when">{new Date(l.time * 1000).toLocaleTimeString()}</span> <span class="who">{l.name}</span> {l.text}</div>
              {:else}
                <div class="when">{t('No entries since the last start.')}</div>
              {/each}
            </div>
            <p class="note">{t('The last 1000 lines since Dotstage started. Older ones and crashes: journalctl -u dotstage on the Pi.')}</p>
          </div>
        </section>

        <section class="panel" id="security">
          <div class="panel-head"><span class="label">{t('Change password')}</span></div>
          <form class="panel-body pw" onsubmit={changePassword}>
            <input class="input" type="password" placeholder={t('Current password')} bind:value={pw.old} autocomplete="current-password" />
            <input class="input" type="password" placeholder={t('New password (min. 6 characters)')} bind:value={pw.new} autocomplete="new-password" />
            <input class="input" type="password" placeholder={t('Repeat')} bind:value={pw.repeat} autocomplete="new-password" />
            <button class="btn" disabled={!pw.old || pw.new.length < 6}><KeyRound size={14} /> {t('Change password')}</button>
            <p class="note">{t('Signs out all other browsers.')}</p>
          </form>
        </section>

        <!-- on phones the navigation has no room for these -->
        <section class="panel phone">
          <div class="panel-head"><span class="label">{t('This browser')}</span></div>
          <div class="panel-body actions">
            <Segmented size="sm" value={lang} onchange={setLang}
              options={[{ value: 'en', label: 'EN', title: 'English' }, { value: 'de', label: 'DE', title: 'Deutsch' }]} />
            <button class="btn sm" onclick={onlogout}><LogOut size={14} /> {t('Log out')}</button>
          </div>
        </section>
      {/if}
    </div>
  </div>
</div>

<style>
  .layout { display: grid; grid-template-columns: 12rem minmax(0, 1fr); gap: 1.5rem; align-items: start; }
  .toc { position: sticky; top: 4.5rem; display: grid; gap: 0.15rem; }
  .toc a { padding: 0.45rem 0.7rem; border-radius: 6px; color: var(--text-2); font: 500 0.88rem var(--font-display); letter-spacing: 0.03em; }
  .toc a:hover { background: var(--panel-2); color: var(--amber); }
  .sections { display: grid; gap: 1.2rem; max-width: 52rem; }
  section { scroll-margin-top: 4.5rem; }
  .spacer { flex: 1; }
  .note { margin: 0 0 0.8rem; color: var(--muted); font-size: 0.86rem; }
  .warn { color: var(--amber); }
  .actions { display: flex; gap: 0.6rem; flex-wrap: wrap; }
  .backup { display: grid; gap: 0.6rem; padding-top: 1rem; border-top: 1px solid var(--line); }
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
  .token { display: flex; gap: 0.4rem; }
  .rule { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
  .bright { width: 9rem; }
  .win { padding-top: 0.8rem; border-top: 1px dashed var(--line); }
  .light { display: flex; align-items: center; gap: 0.6rem; }
  .code { position: relative; }
  pre { margin: 0; padding: 0.8rem; white-space: pre-wrap; word-break: break-all; background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text-2); }
  .copy { position: absolute; top: 0.4rem; right: 0.4rem; }
  .versions { display: flex; gap: 2rem; flex-wrap: wrap; }
  .versions div { display: grid; gap: 0.15rem; }
  .versions strong { font-size: 1rem; }
  .new { color: var(--amber); }
  .row { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  /* messages can hold URLs without spaces, which would otherwise widen the page on phones */
  .err { color: var(--red); margin: 0; overflow-wrap: anywhere; }
  .dim { margin: 0; display: flex; align-items: center; gap: 0.5rem; overflow-wrap: anywhere; }
  .notes { max-height: 14rem; overflow: auto; }
  .console { font: 0.72rem/1.5 var(--font-mono); }
  .log { height: 20rem; overflow: auto; padding: 0.6rem 0.8rem; background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); font: 0.72rem/1.5 var(--font-mono); color: var(--text-2); }
  .log div { white-space: pre-wrap; overflow-wrap: anywhere; }
  .log .when, .log .who { color: var(--muted); }
  .log .warning { color: var(--amber); }
  .log .error, .log .critical { color: var(--red); }
  .screen { display: flex; flex-wrap: wrap; align-items: center; gap: 0.8rem; padding: 0.6rem 0; border-top: 1px solid var(--line); color: var(--text-2); }
  .screen .grow { flex: 1 1 12rem; min-width: 0; }
  .screen strong { color: var(--text); }
  .screen .note { margin: 0.15rem 0 0; }
  .screen .chip { margin-left: 0.4rem; }
  .chip.own { color: var(--amber); border-color: var(--amber); }
  .tls { display: grid; gap: 0.6rem; margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--line); }
  .tls p { margin: 0; }
  .steps { margin: 0; padding-left: 1.2rem; display: grid; gap: 0.3rem; }
  .pw { display: grid; gap: 0.5rem; max-width: 24rem; }
  .pw .btn { justify-self: start; }
  .pw .note { margin: 0; }
  .phone { display: none; }
  @media (max-width: 860px) {
    .phone { display: block; }
    .layout { grid-template-columns: minmax(0, 1fr); }
    .sections { grid-template-columns: minmax(0, 1fr); }
    #logs .panel-head { flex-wrap: wrap; height: auto; }
    .toc { display: none; }
  }
</style>
