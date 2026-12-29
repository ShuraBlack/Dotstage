<script>
  import { Film, Image, Lock, Trash, Type } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { attempt, catalog, confirmDialog, loadAssets } from '../lib/state.svelte.js'
  import SdCard from '../lib/SdCard.svelte'
  import Dropzone from '../lib/ui/Dropzone.svelte'
  import Segmented from '../lib/ui/Segmented.svelte'

  let tab = $state('images')
  let uploading = $state(0)
  let changed = $state(0) // reloads the SD card figures
  let query = $state('')

  const KINDS = {
    images: { label: t('Images'), drop: t('Drop images here or click'), icon: Image, accept: '.png,.jpg,.jpeg,.gif,.bmp,.webp', hint: t('PNG, JPG, GIF (animated too), WebP, max. 10 MB') },
    videos: { label: 'Videos', drop: t('Drop videos here or click'), icon: Film, accept: '.mp4,.webm,.mkv,.mov,.avi', hint: t('MP4, WebM, MKV, MOV, max. 300 MB. On a Pi 3, ≤ 480p works best.') },
    fonts: { label: t('Fonts'), drop: t('Drop fonts here or click'), icon: Type, accept: '.bdf,.ttf,.otf', hint: t('BDF bitmap fonts look sharpest on LEDs; TTF/OTF are drawn without anti-aliasing.') },
  }

  const tabs = $derived(Object.entries(KINDS).map(([k, v]) => ({ value: k, label: `${v.label} ${catalog[k]?.length ?? 0}`, icon: v.icon })))
  const match = (f) => f.toLowerCase().includes(query.trim().toLowerCase())
  const builtinFonts = $derived(catalog.fontNames.filter((f) => !catalog.fonts.includes(f) && match(f)))

  async function upload(files) {
    const kind = tab // the tab can change while files upload
    for (const file of files) {
      uploading++
      const form = new FormData()
      form.append('file', file)
      await attempt(() => api(`/assets/${kind}`, { method: 'POST', form }), t('{name} uploaded', { name: file.name }))
      uploading--
    }
    changed++
    loadAssets(api, kind)
  }

  async function remove(name) {
    if (!(await confirmDialog({ title: t('Delete file?'), text: t('{name} will be deleted. Scenes that use it will no longer show it.', { name }), confirm: t('Delete'), danger: true }))) return
    await attempt(() => api(`/assets/${tab}/${encodeURIComponent(name)}`, { method: 'DELETE' }))
    changed++
    loadAssets(api, tab)
  }
  const stem = (f) => f.replace(/\.\w+$/, '')
  const files = $derived((catalog[tab] ?? []).filter(match))
  const ext = (f) => f.split('.').pop().toUpperCase()
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Assets <HelpButton doc="using/web-interface.md#assets" /></h1>
      <p>{t('Files for scenes. In the editor you pick them by name without the extension.')}</p>
    </div>
    <Segmented bind:value={tab} options={tabs} />
  </div>

  <SdCard refresh={changed} />

  <div class="stagger">
    <Dropzone accept={KINDS[tab].accept} onfiles={upload}
      text={uploading ? t('Uploading… ({n})', { n: uploading }) : KINDS[tab].drop} hint={KINDS[tab].hint} />

    <div class="tools sticky-tools">
      <input class="input search" type="search" bind:value={query} placeholder={t('Search…')} aria-label={t('Search…')} />
    </div>

    {#if tab === 'images'}
      <div class="grid">
        {#each files as f (f)}
          <figure class="tile panel">
            <div class="img"><img class="pixelated" src={`/api/assets/images/${encodeURIComponent(f)}`} alt={f} loading="lazy" /></div>
            <figcaption>
              <span class="name">{stem(f)}</span><span class="chip">{ext(f)}</span>
              <button class="btn icon sm ghost" title={t('Delete')} onclick={() => remove(f)}><Trash size={14} /></button>
            </figcaption>
          </figure>
        {:else}
          {#if query.trim()}<p class="muted">{t('No matches')}</p>{/if}
        {/each}
      </div>
    {:else}
      <div class="rows panel">
        {#each files as f (f)}
          <div class="row">
            {#if tab === 'videos'}<Film size={16} />{:else}<Type size={16} />{/if}
            <span class="name">{stem(f)}</span><span class="chip">{ext(f)}</span>
            <span class="spacer"></span>
            <button class="btn icon sm ghost" title={t('Delete')} onclick={() => remove(f)}><Trash size={14} /></button>
          </div>
        {/each}
        {#if tab === 'fonts'}
          {#each builtinFonts as f (f)}
            <div class="row builtin">
              <Lock size={14} /><span class="name">{stem(f)}</span><span class="chip">{ext(f)}</span>
              <span class="muted small">{t('bundled')}</span>
            </div>
          {/each}
        {/if}
        {#if !files.length && !(tab === 'fonts' && builtinFonts.length)}
          <div class="row muted">{query.trim() ? t('No matches') : t('No files yet.')}</div>
        {/if}
      </div>
    {/if}
  </div>
</div>

<style>
  .stagger { display: grid; gap: 1.2rem; }
  .tools { display: flex; align-items: center; margin-bottom: -0.6rem; }
  .tools .search { width: 16rem; max-width: 100%; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(11rem, 1fr)); gap: 0.8rem; }
  .tile { margin: 0; overflow: hidden; }
  .img { aspect-ratio: 2 / 1; background: #000; display: grid; place-items: center; }
  .img img { max-width: 100%; max-height: 100%; }
  figcaption { display: flex; align-items: center; gap: 0.4rem; padding: 0.4rem 0.4rem 0.4rem 0.7rem; }
  .name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 0.88rem; }
  .rows { display: grid; }
  .row { display: flex; align-items: center; gap: 0.6rem; padding: 0.55rem 0.9rem; border-bottom: 1px solid var(--line); color: var(--text-2); }
  .row:last-child { border-bottom: 0; }
  .row .name { flex: none; color: var(--text); font-family: var(--font-mono); font-size: 0.8rem; }
  .builtin { color: var(--muted); }
  .spacer { flex: 1; }
  .small { font-size: 0.78rem; }
</style>
