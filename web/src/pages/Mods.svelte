<script>
  import { api } from '../lib/api.js'
  import { attempt } from '../lib/state.svelte.js'

  let mods = $state([])
  let restartRequired = $state(false)

  async function load() {
    mods = await api('/mods')
    restartRequired = (await api('/settings')).restart_required
  }
  $effect(() => { load() })

  async function upload(e) {
    const form = new FormData()
    form.append('file', e.target.files[0])
    e.target.value = ''
    await attempt(() => api('/mods', { method: 'POST', form }), 'Mod installiert')
    load()
  }

  async function toggle(mod) {
    await attempt(() => api(`/mods/${mod.name}/${mod.enabled ? 'disable' : 'enable'}`, { method: 'POST' }))
    load()
  }

  async function remove(mod) {
    if (!confirm(`Mod "${mod.name}" löschen?`)) return
    await attempt(() => api(`/mods/${mod.name}`, { method: 'DELETE' }), 'Gelöscht')
    load()
  }
</script>

<div class="toolbar">
  <h1 class="grow">Mods</h1>
  <label class="upload">
    Mod installieren (.zip)
    <input type="file" accept=".zip" onchange={upload} hidden />
  </label>
</div>
<p class="muted">
  Mods fügen Elemente, Services und Szenen-Vorlagen hinzu. Sie führen Python-Code aus: nur aus vertrauenswürdigen Quellen
  installieren. Änderungen gelten nach einem Neustart (Einstellungen → Neu starten).
</p>
{#if restartRequired}<div class="banner">Neustart nötig, damit die Änderungen wirksam werden.</div>{/if}

{#each mods as mod (mod.name)}
  <div class="card">
    <div class="toolbar">
      <strong class="grow">
        {mod.name} <span class="muted mono">v{mod.version}</span>
        {#if mod.loaded}<span class="ok">● geladen</span>{:else if mod.error}<span class="err">● Fehler</span>{:else}<span class="muted">● aus</span>{/if}
      </strong>
      <button class="ghost small" onclick={() => toggle(mod)}>{mod.enabled ? 'Deaktivieren' : 'Aktivieren'}</button>
      {#if mod.removable}<button class="danger small" onclick={() => remove(mod)}>Löschen</button>{/if}
    </div>
    {#if mod.description}<p>{mod.description}</p>{/if}
    {#if mod.error}<p class="err mono">{mod.error}</p>{/if}
  </div>
{:else}
  <p class="muted">Keine Mods installiert.</p>
{/each}

<style>
  .upload { background: var(--accent); color: #111; padding: 0.4rem 0.9rem; border-radius: 6px; cursor: pointer; font-weight: 600; }
  .ok { color: var(--ok); font-size: 0.85rem; font-weight: 400; }
  .err { color: var(--danger); font-size: 0.85rem; font-weight: 400; }
  p { margin: 0.3rem 0 0; }
</style>
