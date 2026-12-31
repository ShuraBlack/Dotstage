<script>
  // Address search for latitude/longitude fields: OpenStreetMap Nominatim, queried from the browser
  // (not the Pi), plus an OSM map preview of the current point.
  import { MapPin, Search } from '@lucide/svelte'
  import { lang, t } from '../i18n.js'

  let { lat, lon, onpick } = $props()
  let query = $state('')
  let results = $state([])
  let busy = $state(false)
  let error = $state('')
  let last = 0

  async function search() {
    // Nominatim's usage policy: at most one request per second, no search-as-you-type
    if (!query.trim() || busy || Date.now() - last < 1000) return
    busy = true
    error = ''
    last = Date.now()
    try {
      const url = `https://nominatim.openstreetmap.org/search?format=jsonv2&limit=5&accept-language=${lang}&q=${encodeURIComponent(query.trim())}`
      const r = await fetch(url)
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      results = await r.json()
      if (!results.length) error = t('Nothing found')
    } catch (e) {
      results = []
      error = t('Search failed: {error}', { error: e.message })
    } finally {
      busy = false
    }
  }

  function pick(r) {
    onpick(Math.round(r.lat * 1e4) / 1e4, Math.round(r.lon * 1e4) / 1e4) // 4 decimals ≈ 10 m
    results = []
    query = ''
  }

  const D = 0.01 // map preview: about 2 km around the point
  const map = $derived(lat != null && lon != null
    ? `https://www.openstreetmap.org/export/embed.html?bbox=${lon - D},${lat - D},${lon + D},${lat + D}&layer=mapnik&marker=${lat},${lon}`
    : '')
</script>

<div class="loc">
  <form class="bar" onsubmit={(e) => { e.preventDefault(); search() }}>
    <input class="input" placeholder={t('Search address or place')} aria-label={t('Search address or place')} bind:value={query} />
    <button type="submit" class="btn sm" disabled={busy || !query.trim()}><Search size={14} /> {t('Search')}</button>
  </form>
  {#if results.length}
    <ul class="hits">
      {#each results as r}
        <li><button type="button" class="hit" onclick={() => pick(r)}><MapPin size={13} /> {r.display_name}</button></li>
      {/each}
    </ul>
  {/if}
  {#if error}<p class="err">{error}</p>{/if}
  {#if map}
    <iframe class="map" title={t('Map')} src={map} loading="lazy"></iframe>
  {/if}
  <p class="note">{t('Search and map by')} <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap</a></p>
</div>

<style>
  .loc { display: grid; gap: 0.4rem; width: 100%; }
  .bar { display: flex; gap: 0.35rem; }
  .bar .input { flex: 1; min-width: 0; }
  .hits { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.15rem; }
  .hit {
    display: flex; gap: 0.35rem; align-items: flex-start; width: 100%; text-align: left; padding: 0.35rem 0.45rem;
    background: none; border: 1px solid var(--line); border-radius: 6px; color: var(--text-2); cursor: pointer; font-size: 0.8rem;
  }
  .hit:hover { color: var(--text); border-color: var(--muted); }
  .hit :global(svg) { flex: none; margin-top: 0.1rem; }
  .err { margin: 0; font-size: 0.8rem; color: var(--red); }
  .map { width: 100%; height: 180px; border: 1px solid var(--line); border-radius: 6px; }
  .note { margin: 0; font-size: 0.72rem; color: var(--muted); }
  .note a { color: inherit; }
</style>
