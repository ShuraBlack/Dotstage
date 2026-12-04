<script>
  import { api } from '../lib/api.js'
  import { attempt, catalog, loadCatalog } from '../lib/state.svelte.js'

  const kinds = [
    {
      kind: 'fonts',
      title: 'Fonts',
      accept: '.bdf,.ttf,.otf',
      hint: 'BDF-Bitmapfonts sehen auf LEDs am besten aus. Im Editor: Dateiname ohne Endung, bei TTF mit Größe, z. B. "Roboto:12".',
    },
    {
      kind: 'images',
      title: 'Bilder',
      accept: '.png,.jpg,.jpeg,.gif,.bmp,.webp',
      hint: 'Für image-, gif- und slideshow-Elemente. Animierte GIFs werden automatisch abgespielt.',
    },
    {
      kind: 'videos',
      title: 'Videos',
      accept: '.mp4,.webm,.mkv,.mov,.avi',
      hint: 'Für das video-Element (braucht ffmpeg, max. 300 MB). Auf dem Pi 3 kleine Videos (≤ 480p) verwenden.',
    },
  ]

  async function upload(kind, e) {
    for (const file of e.target.files) {
      const form = new FormData()
      form.append('file', file)
      await attempt(() => api(`/assets/${kind}`, { method: 'POST', form }), `${file.name} hochgeladen`)
    }
    e.target.value = ''
    loadCatalog(api)
  }

  async function remove(kind, name) {
    if (!confirm(`${name} löschen?`)) return
    await attempt(() => api(`/assets/${kind}/${encodeURIComponent(name)}`, { method: 'DELETE' }))
    loadCatalog(api)
  }
</script>

<h1>Assets</h1>
{#each kinds as k (k.kind)}
  <div class="card">
    <div class="toolbar">
      <h2 class="grow">{k.title}</h2>
      <label class="upload">
        Hochladen
        <input type="file" multiple accept={k.accept} onchange={(e) => upload(k.kind, e)} hidden />
      </label>
    </div>
    <p class="muted">{k.hint}</p>
    <div class="grid">
      {#each catalog[k.kind] as name (name)}
        <div class="item">
          {#if k.kind === 'images'}<img src={`/api/assets/images/${encodeURIComponent(name)}`} alt={name} />{/if}
          <span class="mono">{name}</span>
          <button class="danger small" onclick={() => remove(k.kind, name)}>✕</button>
        </div>
      {:else}
        <span class="muted">Keine Dateien.</span>
      {/each}
    </div>
  </div>
{/each}

<style>
  h2 { margin: 0; }
  .upload { background: var(--accent); color: #111; padding: 0.4rem 0.9rem; border-radius: 6px; cursor: pointer; font-weight: 600; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(11rem, 1fr)); gap: 0.5rem; }
  .item { display: flex; align-items: center; gap: 0.5rem; background: var(--bg); border: 1px solid var(--line); border-radius: 6px; padding: 0.3rem 0.5rem; }
  .item span { flex: 1; overflow: hidden; text-overflow: ellipsis; }
  img { width: 32px; height: 32px; object-fit: contain; image-rendering: pixelated; background: #000; }
</style>
