<script>
  import SchemaForm from '../lib/SchemaForm.svelte'
  import { api } from '../lib/api.js'
  import { attempt, notify } from '../lib/state.svelte.js'

  let settings = $state(null)
  let schema = $state(null)
  let restartRequired = $state(false)
  let restarting = $state(false)
  let pw = $state({ old: '', new: '', repeat: '' })
  let update = $state(null)

  async function loadUpdate() {
    update = await api('/update')
  }
  $effect(() => {
    loadUpdate()
    const t = setInterval(loadUpdate, 4000)
    return () => clearInterval(t)
  })

  async function updateAction(action, text) {
    if (action !== 'check' && !confirm(text)) return
    await attempt(() => api(`/update/${action}`, { method: 'POST' }), 'Angefordert')
    loadUpdate()
  }

  async function load() {
    const r = await api('/settings')
    settings = r.settings
    schema = r.schema
    restartRequired = r.restart_required
  }
  $effect(() => { load() })

  async function save() {
    const r = await attempt(() => api('/settings', { method: 'PUT', body: $state.snapshot(settings) }), 'Gespeichert')
    if (r) restartRequired = r.restart_required
  }

  async function restart() {
    if (!confirm('Pyxel jetzt neu starten?')) return
    restarting = true
    await attempt(() => api('/restart', { method: 'POST' }))
    // systemd brings the service back; reload once it answers again
    await new Promise((r) => setTimeout(r, 3000))
    for (let i = 0; i < 60; i++) {
      try {
        if ((await fetch('/api/status')).ok) return location.reload()
      } catch {
        /* still down */
      }
      await new Promise((r) => setTimeout(r, 2000))
    }
    restarting = false
    notify('Pyxel ist nicht zurückgekommen. Läuft der systemd-Service?', true)
  }

  async function changePassword(e) {
    e.preventDefault()
    if (pw.new !== pw.repeat) return notify('Passwörter stimmen nicht überein', true)
    const ok = await attempt(
      () => api('/password', { method: 'POST', body: { old: pw.old, new: pw.new } }),
      'Passwort geändert',
    )
    if (ok) pw = { old: '', new: '', repeat: '' }
  }
</script>

<div class="toolbar">
  <h1 class="grow">Einstellungen</h1>
  <button class="ghost" onclick={restart} disabled={restarting}>{restarting ? 'Startet neu…' : 'Neu starten'}</button>
  <button onclick={save}>Speichern</button>
</div>

{#if restartRequired}
  <div class="banner">
    Hardware- oder Server-Einstellungen geändert. Sie gelten erst nach einem Neustart.
    <button onclick={restart}>Jetzt neu starten</button>
  </div>
{/if}

{#if settings && schema}
  <div class="card">
    <SchemaForm {schema} value={settings} skip={["password_hash"]} />
  </div>
{/if}

<div class="card">
  <h2>Updates</h2>
  {#if update}
    <p class="mono">
      Läuft: v{update.running_version}{#if update.latest} · Neueste: v{update.latest}{/if}
      {#if update.repo} · {update.repo}{/if}
    </p>
    {#if !update.installed}
      <p class="muted">Der Updater ist nicht eingerichtet (nur bei Installation per install.sh mit systemd-Service).</p>
    {:else}
      {#if update.pending || update.state === 'checking' || update.state === 'installing'}
        <p>⏳ {update.state === 'installing' ? 'Installiere…' : 'Arbeite…'} {update.message ?? ''}</p>
      {:else if update.state === 'error'}
        <p class="err">⚠ {update.message}</p>
      {:else if update.message}
        <p class="muted">{update.message}</p>
      {/if}
      {#if update.available}<p>Neue Version verfügbar.</p>{/if}
      <div class="toolbar">
        <button class="ghost" onclick={() => updateAction('check')}>Nach Updates suchen</button>
        {#if update.available}
          <button onclick={() => updateAction('apply', `Auf v${update.latest} aktualisieren? Pyxel startet danach neu.`)}>
            Update installieren
          </button>
        {/if}
        {#if update.previous}
          <button class="danger" onclick={() => updateAction('rollback', `Zurück auf ${update.previous}?`)}>
            Zurück auf {update.previous}
          </button>
        {/if}
      </div>
      {#if update.notes && update.available}<pre class="notes">{update.notes}</pre>{/if}
    {/if}
  {/if}
</div>

<form class="card pw" onsubmit={changePassword}>
  <h2>Passwort ändern</h2>
  <input type="password" placeholder="Aktuelles Passwort" bind:value={pw.old} autocomplete="current-password" />
  <input type="password" placeholder="Neues Passwort (min. 6 Zeichen)" bind:value={pw.new} autocomplete="new-password" />
  <input type="password" placeholder="Wiederholen" bind:value={pw.repeat} autocomplete="new-password" />
  <button disabled={!pw.old || pw.new.length < 6}>Ändern</button>
</form>

<style>
  .pw { display: grid; gap: 0.5rem; max-width: 26rem; }
  .err { color: var(--danger); }
  .notes { white-space: pre-wrap; background: var(--bg); padding: 0.6rem; border-radius: 6px; max-height: 15rem; overflow: auto; }
  h2 { margin-top: 0; }
</style>
