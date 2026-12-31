<script>
  // Pick an uploaded image/video by name (without extension). Upload right from the picker.
  import { Film, Image, Upload, X } from '@lucide/svelte'
  import { t } from '../i18n.js'
  import { api } from '../api.js'
  import { attempt, catalog, loadAssets } from '../state.svelte.js'
  import { stem } from '../util.js'
  import Popover from './Popover.svelte'

  let { value = $bindable(), kind = 'images', label = '', onchange } = $props()
  let open = $state(false)
  let file = $state()

  const files = $derived(catalog[kind] ?? [])
  const currentFile = $derived(files.find((f) => stem(f) === value))

  function set(v) {
    value = v
    onchange?.(v)
    open = false
  }

  async function upload(e) {
    const f = e.target.files[0]
    if (!f) return
    const form = new FormData()
    form.append('file', f)
    if (await attempt(() => api(`/assets/${kind}`, { method: 'POST', form }), t('{name} uploaded', { name: f.name }))) {
      await loadAssets(api, kind)
      set(stem(f.name))
    }
    e.target.value = ''
  }
</script>

<Popover bind:open width="19rem">
  {#snippet trigger()}
    <button type="button" class="pick input" aria-expanded={open} aria-label="{label}: {value || t('Choose file…')}" onclick={() => (open = !open)}>
      {#if currentFile && kind === 'images'}
        <img class="pixelated" src={`/api/assets/images/${encodeURIComponent(currentFile)}`} alt="" />
      {:else if kind === 'videos'}<Film size={15} />{:else}<Image size={15} />{/if}
      <span class={{ ph: !value }}>{value || t('Choose file…')}</span>
    </button>
  {/snippet}
  {#if files.length}
    <div class={['grid', { list: kind !== 'images' }]}>
      {#each files as f (f)}
        <button type="button" class={['tile', { on: stem(f) === value }]} onclick={() => set(stem(f))} title={f}>
          {#if kind === 'images'}
            <img class="pixelated" src={`/api/assets/images/${encodeURIComponent(f)}`} alt="" loading="lazy" />
          {:else}<Film size={15} />{/if}
          <span>{stem(f)}</span>
        </button>
      {/each}
    </div>
  {:else}
    <p class="muted hint">{kind === 'images' ? t('No images uploaded yet.') : t('No videos uploaded yet.')}</p>
  {/if}
  <div class="foot">
    <button type="button" class="btn sm" onclick={() => file.click()}><Upload size={14} /> {t('Upload')}</button>
    {#if value}<button type="button" class="btn sm ghost" onclick={() => set('')}><X size={14} /> {t('Clear')}</button>{/if}
  </div>
  <input bind:this={file} type="file" hidden accept={kind === 'images' ? 'image/*' : 'video/*'} onchange={upload} />
</Popover>

<style>
  .pick { display: flex; align-items: center; gap: 0.55rem; cursor: pointer; text-align: left; }
  .pick img { width: 1.5rem; height: 1.5rem; object-fit: cover; border-radius: 3px; background: #000; }
  .pick span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ph { color: var(--placeholder); }
  .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.35rem; }
  .grid.list { grid-template-columns: 1fr; }
  .tile {
    display: grid; gap: 0.25rem; justify-items: center; padding: 0.35rem; cursor: pointer;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text-2);
    font-size: 0.72rem;
  }
  .list .tile { display: flex; justify-items: start; }
  .tile.on { border-color: var(--amber); color: var(--amber); }
  .tile img { width: 100%; aspect-ratio: 2 / 1; object-fit: cover; background: #000; border-radius: 3px; }
  .tile span { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .foot { display: flex; gap: 0.3rem; margin-top: 0.4rem; }
  .hint { margin: 0.4rem; font-size: 0.85rem; }
</style>
