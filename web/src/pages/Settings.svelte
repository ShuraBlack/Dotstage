<script>
  import { tick } from 'svelte'
  import { Bell, Copy, Download, Hourglass, KeyRound, LogOut, Network, Pencil, Plus, Power, RotateCcw, RotateCw, Save, Send, Trash, Wifi } from '@lucide/svelte'
  import SchemaForm from '../lib/SchemaForm.svelte'
  import LogPanel from '../lib/LogPanel.svelte'
  import SystemLoad from '../lib/SystemLoad.svelte'
  import TransferPanel from '../lib/TransferPanel.svelte'
  import UpdatePanel from '../lib/UpdatePanel.svelte'
  import WifiPanel from '../lib/WifiPanel.svelte'
  import ColorInput from '../lib/ui/ColorInput.svelte'
  import NumberInput from '../lib/ui/NumberInput.svelte'
  import Segmented from '../lib/ui/Segmented.svelte'
  import TimeWindow from '../lib/ui/TimeWindow.svelte'
  import Toggle from '../lib/ui/Toggle.svelte'
  import { api } from '../lib/api.js'
  import { lang, setLang, t } from '../lib/i18n.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { SETTINGS_FIELDS } from '../lib/meta.js'
  import { rebase } from '../lib/rebase.js'
  import { attempt, confirmDialog, copyText, guardLeave, notify, restartDotstage, session, setSchedule } from '../lib/state.svelte.js'

  let { path, onlogout } = $props() // path: /settings/<tab>/<panel id>
  let settings = $state(null)
  let schema = $state(null)
  let saved = $state('')
  let update = $state(null) // filled by UpdatePanel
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

  let note = $state({ title: '', text: '', color: '#ffb224', duration: 10 })
  async function sendNote(e) {
    e.preventDefault()
    if (await attempt(() => api('/notify', { method: 'POST', body: $state.snapshot(note) }), t('Sent'))) note.title = note.text = ''
  }

  $effect(() => {
    attempt(load)
    attempt(loadScreens)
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

  async function discard() {
    if (await confirmDialog({ title: t('Discard changes?'), text: t('There are unsaved changes on this page.'), confirm: t('Discard'), danger: true })) settings = JSON.parse(saved)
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

  const tabs = [
    { value: 'display', label: t('Display') }, { value: 'network', label: t('Network') },
    { value: 'data', label: t('Data & backup') }, { value: 'maintenance', label: t('Maintenance') },
  ]
  // the tab is part of the address: reload, back and links keep it
  const [, , wantedTab, panel] = $derived(path.split('/'))
  const tab = $derived(tabs.some((x) => x.value === wantedTab) ? wantedTab : 'display')
  const loaded = $derived(!!settings)
  $effect(() => {
    const to = tab && panel // both: another tab starts at its top
    if (loaded) tick().then(() => (to ? document.getElementById(to)?.scrollIntoView() : scrollTo(0, 0)))
  })
  let os = $state(/Win/.test(navigator.userAgent) ? 'windows' : 'linux')
  const body = $derived(`{"title": "${t('Front door')}", "text": "${t('Someone rang the bell')}"}`)
  const webhook = $derived(!settings ? '' : os === 'windows'
    // UTF8 bytes: Windows PowerShell 5.1 would send a string body as Latin-1 (umlauts break)
    ? `Invoke-RestMethod -Method Post -Uri http://${location.host}/api/notify \`\n  -Headers @{ Authorization = "Bearer ${settings.notify_token}" } \`\n  -ContentType "application/json" \`\n  -Body ([Text.Encoding]::UTF8.GetBytes('${body}'))`
    : `curl -X POST http://${location.host}/api/notify \\\n  -H "Authorization: Bearer ${settings.notify_token}" \\\n  -H "Content-Type: application/json" \\\n  -d '${body}'`)
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>System <HelpButton doc="using/web-interface.md#system" /></h1>
    </div>
    <button class="btn" onclick={async () => (await confirmDialog({ title: t('Restart Dotstage?'), text: t('The display and the web interface are unavailable for a few seconds.'), confirm: t('Restart') })) && restartDotstage(api)}>
      <RotateCw size={15} /> {t('Restart')}
    </button>
    {#if update?.installed}
      <button class="btn" onclick={shutDown}><Power size={15} /> {t('Shut down')}</button>
    {/if}
  </div>

  <div class="sticky-tools tabs"><Segmented value={tab} options={tabs} onchange={(v) => (location.hash = `#/settings/${v}`)} /></div>

  {#if settings && schema}
    <!-- hidden, not removed: half-filled forms and a running update stay when the tab changes -->
    <div class="sections stagger" hidden={tab !== 'display'}>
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

      <section class="panel" id="schedule">
        <div class="panel-head">
          <span class="label">{t('Schedule')}</span>
          <Toggle checked={session.status?.schedule_on ?? true} onchange={(on) => setSchedule(api, on)} label={t('Schedule')} />
          <span class="spacer"></span>
          <button class="btn sm" onclick={() => settings.schedule.push({ start: '23:00', end: '08:00', days: [], brightness: 0 })}><Plus size={13} /> {t('Time window')}</button>
        </div>
        <div class="panel-body grid">
          <p class="note">{t('Brightness by time of day. The switch also covers playlists with time windows.')}</p>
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
            {const m = $derived(SCREENS[s.id])}
            <div class="screen">
              <m.icon size={18} />
              <div class="grow">
                <strong>{m.label}</strong> <span class={['chip', { own: s.custom }]}>{s.custom ? t('Own scene') : t('Built-in')}</span>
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
    </div>

    <div class="sections stagger" hidden={tab !== 'network'}>
      <section class="panel" id="wifi">
        <div class="panel-head"><span class="label">{t('Wi-Fi')}</span></div>
        <div class="panel-body"><WifiPanel {settings} /></div>
      </section>

      <section class="panel" id="notify">
        <div class="panel-head"><span class="label">{t('Notifications')}</span></div>
        <div class="panel-body grid">
          <form class="grid" onsubmit={sendNote}>
            <input class="input" placeholder={t('Title, e.g. Front door')} aria-label={t('Title')} bind:value={note.title} maxlength="200" />
            <input class="input" placeholder={t('Text (optional)')} aria-label="Text" bind:value={note.text} maxlength="1000" />
            <div class="row send">
              <ColorInput bind:value={note.color} />
              <Segmented size="sm" bind:value={note.duration}
                options={[{ value: 0, label: t('List only') }, { value: 5, label: '5 s' }, { value: 10, label: '10 s' }, { value: 30, label: '30 s' }]} />
              <button class="btn primary" disabled={!note.title.trim()}><Send size={14} /> {t('Send')}</button>
            </div>
          </form>
          <span class="label webhook">{t('Via webhook')}</span>
          <p class="note">{t('Other systems (e.g. Home Assistant) use this token to send messages to Dotstage.')}</p>
          <div class="token">
            <input class="input mono" readonly value={settings.notify_token} />
            <button class="btn icon" title={t('Copy token')} onclick={() => copyText(settings.notify_token, 'Token')}><Copy size={15} /></button>
          </div>
          <Segmented size="sm" bind:value={os}
            options={[{ value: 'linux', label: 'Linux / macOS (curl)' }, { value: 'windows', label: 'Windows (PowerShell)' }]} />
          <div class="code">
            <pre class="mono">{webhook}</pre>
            <button class="btn sm ghost copy" onclick={() => copyText(webhook, t('Example'))}><Copy size={13} /> {t('Copy')}</button>
          </div>
        </div>
      </section>
    </div>

    <div class="sections stagger" hidden={tab !== 'data'}>
      <TransferPanel {settings} {dirty} onimport={() => { attempt(load); attempt(loadScreens) }} />
    </div>

    <div class="sections stagger" hidden={tab !== 'maintenance'}>
      <UpdatePanel {settings} {schema} bind:update />
      {#if tab === 'maintenance'}<!-- these ask the server every few seconds -->
        <SystemLoad />
        <LogPanel />
      {/if}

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
    </div>
  {/if}

  {#if dirty}
    <div class="banner savebar" role="status">
      <span class="grow">{t('Unsaved changes')}</span>
      <button class="btn" onclick={discard}>{t('Discard')}</button>
      <button class="btn primary" onclick={save}><Save size={15} /> {t('Save')}</button>
    </div>
  {/if}
</div>

<style>
  .savebar {
    position: sticky; bottom: 1rem; z-index: 30; max-width: 52rem; margin: 1.2rem 0 0;
    background: var(--panel-2); box-shadow: 0 14px 30px -10px #000;
  }
  .tabs { margin-bottom: 0.6rem; }
  .sections { display: grid; grid-template-columns: minmax(0, 1fr); gap: 1.2rem; max-width: 52rem; }
  .sections[hidden] { display: none; }
  .spacer { flex: 1; }
  .note { margin: 0 0 0.8rem; color: var(--muted); font-size: 0.86rem; }
  .grid { display: grid; gap: 0.8rem; }
  .grid .note { margin: 0; }
  .token { display: flex; gap: 0.4rem; }
  .bright { width: 9rem; }
  .win { padding-top: 0.8rem; border-top: 1px dashed var(--line); }
  .light { display: flex; align-items: center; gap: 0.6rem; }
  .code { position: relative; }
  pre { margin: 0; padding: 0.8rem; white-space: pre-wrap; word-break: break-all; background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text-2); }
  .copy { position: absolute; top: 0.4rem; right: 0.4rem; }
  .panel { scroll-margin-top: calc(var(--bar-h, 0px) + 4rem); } /* below the sticky tabs */
  .send { align-items: center; }
  .send .btn { margin-left: auto; }
  .webhook { padding-top: 0.8rem; border-top: 1px solid var(--line); }
  .row { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  /* messages can hold URLs without spaces, which would otherwise widen the page on phones */
  .err { color: var(--red); margin: 0; overflow-wrap: anywhere; }
  .dim { margin: 0; display: flex; align-items: center; gap: 0.5rem; overflow-wrap: anywhere; }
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
    .savebar { bottom: 4.8rem; flex-wrap: wrap; } /* above the navigation */
    .savebar .grow { flex-basis: 100%; }
    .savebar .btn { flex: 1; justify-content: center; }
  }
</style>
