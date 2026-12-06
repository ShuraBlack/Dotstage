<script module>
  let names = null // loaded once: { pixel: [...], lucide: [...] }
</script>

<script>
  // Pick an icon for the icon node: the small pixel icons or any Lucide icon ("lucide:<name>"), with search.
  import { Search } from '@lucide/svelte'
  import { api } from '../api.js'
  import { t } from '../i18n.js'
  import Popover from './Popover.svelte'

  let { value, onchange } = $props()
  let open = $state(false)
  let query = $state('')
  let list = $state(names)

  const LIMIT = 120 // tiles at once; typing narrows the rest down
  $effect(() => {
    if (open && !list) api('/icons').then((r) => (list = names = r))
  })
  const words = $derived(query.toLowerCase().trim().split(/[\s-]+/).filter(Boolean))
  const match = (n) => words.every((w) => n.includes(w))
  const pixel = $derived(list ? list.pixel.filter(match) : [])
  const lucide = $derived(list ? list.lucide.filter(match) : [])
  const src = (name) => `/api/icons/${encodeURIComponent(name)}.png?size=24`
  const label = (name) => name?.replace(/^lucide:/, '')

  const focus = (el) => requestAnimationFrame(() => el.focus()) // after the popover moved into <body>

  function set(v) {
    onchange?.(v)
    open = false
  }
</script>

<Popover bind:open width="22rem">
  {#snippet trigger()}
    <button type="button" class="pick input" onclick={() => (open = !open)}>
      {#if value}<img class="pixelated" src={src(value)} alt="" />{/if}
      <span>{label(value) || t('Choose icon…')}</span>
    </button>
  {/snippet}
  <label class="search">
    <Search size={14} />
    <input class="input" bind:value={query} placeholder={t('Search icons (English), e.g. heart, car')} use:focus />
  </label>
  {#if !list}
    <p class="muted hint">{t('Loading…')}</p>
  {:else}
    <div class="scroll">
      {#if pixel.length}
        <p class="sub">{t('Pixel icons')}</p>
        <div class="grid">
          {#each pixel as n (n)}
            <button type="button" class="tile" class:on={n === value} title={n} onclick={() => set(n)}>
              <img class="pixelated" src={src(n)} alt={n} />
            </button>
          {/each}
        </div>
      {/if}
      {#if lucide.length}
        <p class="sub">Lucide <span class="muted">{lucide.length}</span></p>
        <div class="grid">
          {#each lucide.slice(0, LIMIT) as n (n)}
            <button type="button" class="tile" class:on={`lucide:${n}` === value} title={n} onclick={() => set(`lucide:${n}`)}>
              <img src={src(`lucide:${n}`)} alt={n} loading="lazy" />
            </button>
          {/each}
        </div>
        {#if lucide.length > LIMIT}
          <p class="muted hint">{t('{n} more: search to narrow down', { n: lucide.length - LIMIT })}</p>
        {/if}
      {/if}
      {#if !pixel.length && !lucide.length}
        <p class="muted hint">{t('No icon found.')}</p>
      {/if}
    </div>
  {/if}
</Popover>

<style>
  .pick { display: flex; align-items: center; gap: 0.55rem; cursor: pointer; text-align: left; }
  .pick img { width: 1.25rem; height: 1.25rem; object-fit: contain; }
  .pick span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .search { display: flex; align-items: center; gap: 0.4rem; color: var(--muted); margin-bottom: 0.4rem; }
  .search .input { flex: 1; }
  .scroll { max-height: 18rem; overflow-y: auto; }
  .sub { margin: 0.3rem 0 0.25rem; font-size: 0.75rem; color: var(--text-2); }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(2.4rem, 1fr)); gap: 0.25rem; }
  .tile {
    display: grid; place-items: center; aspect-ratio: 1; padding: 0.3rem; cursor: pointer;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm);
  }
  .tile:hover { border-color: var(--line-2); }
  .tile.on { border-color: var(--amber); }
  .tile img { width: 24px; height: 24px; object-fit: contain; }
  .hint { margin: 0.4rem; font-size: 0.82rem; }
</style>
