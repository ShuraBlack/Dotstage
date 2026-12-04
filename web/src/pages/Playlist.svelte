<script>
  import { api } from '../lib/api.js'
  import { attempt } from '../lib/state.svelte.js'

  let items = $state([])
  let scenes = $state({})

  $effect(() => {
    ;(async () => {
      scenes = await api('/scenes')
      items = (await api('/playlist')).items
    })()
  })

  function move(i, d) {
    const j = i + d
    if (j < 0 || j >= items.length) return
    ;[items[i], items[j]] = [items[j], items[i]]
  }

  const add = () => items.push({ scene: Object.keys(scenes)[0] ?? '', duration: null })
  const save = () =>
    attempt(() => api('/playlist', { method: 'PUT', body: { items: $state.snapshot(items) } }), 'Playlist gespeichert')
</script>

<div class="toolbar">
  <h1 class="grow">Playlist</h1>
  <button class="ghost" onclick={add}>+ Eintrag</button>
  <button onclick={save}>Speichern</button>
</div>
<p class="muted">Ist die Playlist leer, laufen alle Szenen nacheinander mit ihrer eigenen Dauer.</p>
<div class="card">
  <table>
    <tbody>
      {#each items as item, i}
        <tr>
          <td class="mono muted">{i + 1}</td>
          <td>
            <select bind:value={item.scene}>
              {#each Object.keys(scenes) as id}<option value={id}>{id}</option>{/each}
            </select>
          </td>
          <td>
            <input
              type="number"
              min="1"
              step="any"
              bind:value={item.duration}
              placeholder={`Standard (${scenes[item.scene]?.duration ?? '?'}s)`}
            />
          </td>
          <td class="actions">
            <button class="ghost small" onclick={() => move(i, -1)}>▲</button>
            <button class="ghost small" onclick={() => move(i, 1)}>▼</button>
            <button class="danger small" onclick={() => items.splice(i, 1)}>✕</button>
          </td>
        </tr>
      {:else}
        <tr><td class="muted">Leer.</td></tr>
      {/each}
    </tbody>
  </table>
</div>

<style>
  .actions { text-align: right; white-space: nowrap; }
</style>
