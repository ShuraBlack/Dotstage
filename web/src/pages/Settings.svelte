<script>
  import { Copy, Download, KeyRound, RefreshCw, RotateCcw, Save } from '@lucide/svelte'
  import SchemaForm from '../lib/SchemaForm.svelte'
  import { api } from '../lib/api.js'
  import { SETTINGS_FIELDS } from '../lib/meta.js'
  import { attempt, confirmDialog, notify, session } from '../lib/state.svelte.js'

  let settings = $state(null)
  let schema = $state(null)
  let saved = $state('')
  let update = $state(null)
  let pw = $state({ old: '', new: '', repeat: '' })

  async function load() {
    const r = await api('/settings')
    settings = r.settings
    schema = r.schema
    saved = JSON.stringify(r.settings)
  }
  async function loadUpdate() {
    update = await api('/update')
  }
  $effect(() => {
    load()
    loadUpdate()
    const t = setInterval(loadUpdate, 4000)
    return () => clearInterval(t)
  })

  const dirty = $derived(settings && JSON.stringify(settings) !== saved)
  const matrixSchema = $derived(schema?.$defs?.MatrixConfig)

  async function save() {
    const r = await attempt(() => api('/settings', { method: 'PUT', body: $state.snapshot(settings) }), 'Gespeichert')
    if (!r) return
    saved = JSON.stringify(settings)
    session.status = await api('/status')
  }

  async function updateAction(action, text) {
    if (text && !(await confirmDialog({ title: 'Update', text, confirm: 'Weiter', danger: action === 'rollback' }))) return
    await attempt(() => api(`/update/${action}`, { method: 'POST' }), 'Angefordert')
    loadUpdate()
  }

  async function changePassword(e) {
    e.preventDefault()
    if (pw.new !== pw.repeat) return notify('Passwörter stimmen nicht überein', true)
    if (await attempt(() => api('/password', { method: 'POST', body: { old: pw.old, new: pw.new } }), 'Passwort geändert')) {
      pw = { old: '', new: '', repeat: '' }
    }
  }

  function copy(text, what) {
    navigator.clipboard?.writeText(text)
    notify(`${what} kopiert`)
  }

  const sections = [
    ['matrix', 'Matrix-Hardware'], ['display', 'Anzeige & Server'], ['notify', 'Benachrichtigungen'],
    ['updates', 'Updates'], ['security', 'Sicherheit'],
  ]
  const webhook = $derived(settings
    ? `curl -X POST http://${location.host}/api/notify \\\n  -H "Authorization: Bearer ${settings.notify_token}" \\\n  -H "Content-Type: application/json" \\\n  -d '{"title": "Haustür", "text": "Es hat geklingelt"}'`
    : '')
  const busy = $derived(update && (update.pending || ['checking', 'installing'].includes(update.state)))
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>System</h1>
      <p>Hardware, Server, Updates und Zugang.</p>
    </div>
    <button class="btn primary" disabled={!dirty} onclick={save}><Save size={15} /> Speichern</button>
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
          <div class="panel-head"><span class="label">Matrix-Hardware</span><span class="spacer"></span><span class="chip">wirkt nach Neustart</span></div>
          <div class="panel-body">
            <p class="note">Entspricht den <span class="mono">--led-*</span>-Optionen der Bibliothek. Nur Helligkeit gilt sofort.</p>
            <SchemaForm
              schema={matrixSchema} defs={schema.$defs} value={settings.matrix} fields={SETTINGS_FIELDS}
              groupOrder={['Panel', 'Bild', 'Panel-Typ', 'Timing', 'System']} collapsed={['Panel-Typ', 'Timing', 'System']}
            />
          </div>
        </section>

        <section class="panel" id="display">
          <div class="panel-head"><span class="label">Anzeige & Server</span></div>
          <div class="panel-body">
            <SchemaForm
              {schema} value={settings} fields={SETTINGS_FIELDS}
              skip={['matrix', 'password_hash', 'notify_token', 'auto_update']}
              groupOrder={['Anzeige', 'Server']} collapsed={[]}
            />
          </div>
        </section>

        <section class="panel" id="notify">
          <div class="panel-head"><span class="label">Benachrichtigungen per Webhook</span></div>
          <div class="panel-body grid">
            <p class="note">Andere Systeme (z. B. Home Assistant) schicken mit diesem Token Nachrichten an Pyxel.</p>
            <div class="token">
              <input class="input mono" readonly value={settings.notify_token} />
              <button class="btn icon" title="Token kopieren" onclick={() => copy(settings.notify_token, 'Token')}><Copy size={15} /></button>
            </div>
            <div class="code">
              <pre class="mono">{webhook}</pre>
              <button class="btn sm ghost copy" onclick={() => copy(webhook, 'Beispiel')}><Copy size={13} /> Kopieren</button>
            </div>
          </div>
        </section>

        <section class="panel" id="updates">
          <div class="panel-head"><span class="label">Updates</span></div>
          <div class="panel-body grid">
            {#if update}
              <div class="versions">
                <div><span class="label">Installiert</span><strong class="mono">v{update.running_version}</strong></div>
                <div><span class="label">Neueste</span><strong class="mono" class:new={update.available}>{update.latest ? `v${update.latest}` : '–'}</strong></div>
                {#if update.repo}<div><span class="label">Quelle</span><span class="mono dim">{update.repo}</span></div>{/if}
              </div>
              {#if !update.installed}
                <p class="note">Der Updater wird vom Installer eingerichtet (systemd). In dieser Umgebung nicht verfügbar.</p>
              {:else}
                {#if busy}<p class="dim"><span class="led-dot warn pulse"></span> {update.state === 'installing' ? 'Installiere…' : 'Prüfe…'} {update.message ?? ''}</p>
                {:else if update.state === 'error'}<p class="err">{update.message}</p>
                {:else if update.message}<p class="dim">{update.message}</p>{/if}
                <div class="row">
                  <button class="btn" disabled={busy} onclick={() => updateAction('check')}><RefreshCw size={14} /> Nach Updates suchen</button>
                  {#if update.available}
                    <button class="btn primary" disabled={busy} onclick={() => updateAction('apply', `Auf v${update.latest} aktualisieren? Pyxel startet danach neu.`)}><Download size={14} /> Installieren</button>
                  {/if}
                  {#if update.previous}
                    <button class="btn danger" disabled={busy} onclick={() => updateAction('rollback', `Zurück auf ${update.previous}?`)}><RotateCcw size={14} /> Zurück auf {update.previous}</button>
                  {/if}
                </div>
                {#if update.available && update.notes}<pre class="notes">{update.notes}</pre>{/if}
              {/if}
              <SchemaForm {schema} value={settings} fields={SETTINGS_FIELDS} skip={Object.keys(schema.properties).filter((k) => k !== 'auto_update')} collapsed={[]} />
            {/if}
          </div>
        </section>

        <section class="panel" id="security">
          <div class="panel-head"><span class="label">Passwort ändern</span></div>
          <form class="panel-body pw" onsubmit={changePassword}>
            <input class="input" type="password" placeholder="Aktuelles Passwort" bind:value={pw.old} autocomplete="current-password" />
            <input class="input" type="password" placeholder="Neues Passwort (min. 6 Zeichen)" bind:value={pw.new} autocomplete="new-password" />
            <input class="input" type="password" placeholder="Wiederholen" bind:value={pw.repeat} autocomplete="new-password" />
            <button class="btn" disabled={!pw.old || pw.new.length < 6}><KeyRound size={14} /> Ändern</button>
            <p class="note">Meldet alle anderen Browser ab.</p>
          </form>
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
  .grid { display: grid; gap: 0.8rem; }
  .grid .note { margin: 0; }
  .token { display: flex; gap: 0.4rem; }
  .code { position: relative; }
  pre { margin: 0; padding: 0.8rem; white-space: pre-wrap; word-break: break-all; background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text-2); }
  .copy { position: absolute; top: 0.4rem; right: 0.4rem; }
  .versions { display: flex; gap: 2rem; flex-wrap: wrap; }
  .versions div { display: grid; gap: 0.15rem; }
  .versions strong { font-size: 1rem; }
  .new { color: var(--amber); }
  .row { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .err { color: var(--red); margin: 0; }
  .dim { margin: 0; display: flex; align-items: center; gap: 0.5rem; }
  .notes { max-height: 14rem; overflow: auto; }
  .pw { display: grid; gap: 0.5rem; max-width: 24rem; }
  .pw .btn { justify-self: start; }
  .pw .note { margin: 0; }
  @media (max-width: 860px) {
    .layout { grid-template-columns: 1fr; }
    .toc { display: none; }
  }
</style>
