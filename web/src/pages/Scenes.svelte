<script>
  import { api } from '../lib/api.js'
  import { attempt } from '../lib/state.svelte.js'

  let scenes = $state({})
  let newId = $state('')
  let templates = $state({})
  let template = $state('')
  const load = async () => (scenes = await api('/scenes'))
  $effect(() => {
    load()
    api('/templates').then((t) => (templates = t))
  })

  async function create(e) {
    e.preventDefault()
    const ok = await attempt(() => api(`/scenes/${encodeURIComponent(newId)}`, {
      method: 'PUT',
      body: template ? { ...templates[template], name: newId } : { type: 'scene', name: newId, children: [] },
    }))
    if (ok) location.hash = `#/scenes/${encodeURIComponent(newId)}`
  }

  async function remove(id) {
    if (!confirm(`Szene "${id}" löschen?`)) return
    await attempt(() => api(`/scenes/${id}`, { method: 'DELETE' }), 'Gelöscht')
    load()
  }

  async function duplicate(id) {
    const copy = prompt('Name der Kopie', `${id}-kopie`)
    if (!copy) return
    await attempt(() => api(`/scenes/${encodeURIComponent(copy)}`, { method: 'PUT', body: scenes[id] }), 'Kopiert')
    load()
  }
</script>

<h1>Szenen</h1>
<form class="toolbar" onsubmit={create}>
  <input class="grow" placeholder="neue-szene (a-z, 0-9, - und _)" bind:value={newId} pattern="[A-Za-z0-9_\-]+" />
  <select bind:value={template} style="width:auto">
    <option value="">Leer</option>
    {#each Object.keys(templates) as t}<option value={t}>Vorlage: {t}</option>{/each}
  </select>
  <button disabled={!newId}>Neue Szene</button>
</form>
<div class="card">
  <table>
    <tbody>
      {#each Object.entries(scenes) as [id, scene] (id)}
        <tr>
          <td><a href={`#/scenes/${encodeURIComponent(id)}`}>{id}</a></td>
          <td class="muted">{scene.name}</td>
          <td class="muted">{scene.children.length} Elemente · {scene.duration}s</td>
          <td class="actions">
            <button class="ghost small" onclick={() => duplicate(id)}>Kopieren</button>
            <button class="danger small" onclick={() => remove(id)}>Löschen</button>
          </td>
        </tr>
      {:else}
        <tr><td class="muted">Noch keine Szenen.</td></tr>
      {/each}
    </tbody>
  </table>
</div>

<style>
  .actions { text-align: right; white-space: nowrap; }
</style>
