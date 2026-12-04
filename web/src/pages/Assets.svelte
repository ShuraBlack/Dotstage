<script>
  import { Film, Image, Lock, Trash, Type } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { attempt, catalog, confirmDialog, loadCatalog } from '../lib/state.svelte.js'
  import Dropzone from '../lib/ui/Dropzone.svelte'
  import Segmented from '../lib/ui/Segmented.svelte'

  let tab = $state('images')
  let uploading = $state(0)

  const KINDS = {
    images: { label: 'Bilder', icon: Image, accept: '.png,.jpg,.jpeg,.gif,.bmp,.webp', hint: 'PNG, JPG, GIF (auch animiert), WebP, max. 10 MB' },
    videos: { label: 'Videos', icon: Film, accept: '.mp4,.webm,.mkv,.mov,.avi', hint: 'MP4, WebM, MKV, MOV, max. 300 MB. Auf dem Pi 3 am besten ≤ 480p.' },
    fonts: { label: 'Schriften', icon: Type, accept: '.bdf,.ttf,.otf', hint: 'BDF-Bitmapfonts sehen auf LEDs am schärfsten aus; TTF/OTF werden ohne Glättung gezeichnet.' },
  }

  const tabs = $derived(Object.entries(KINDS).map(([k, v]) => ({ value: k, label: `${v.label} ${catalog[k]?.length ?? 0}`, icon: v.icon })))
  const builtinFonts = $derived(catalog.fontNames.filter((f) => !catalog.fonts.includes(f)))

  async function upload(files) {
    for (const file of files) {
      uploading++
      const form = new FormData()
      form.append('file', file)
      await attempt(() => api(`/assets/${tab}`, { method: 'POST', form }), `${file.name} hochgeladen`)
      uploading--
    }
    loadCatalog(api)
  }

  async function remove(name) {
    if (!(await confirmDialog({ title: 'Datei löschen?', text: `${name} wird gelöscht. Szenen, die sie nutzen, zeigen sie dann nicht mehr.`, confirm: 'Löschen', danger: true }))) return
    await attempt(() => api(`/assets/${tab}/${encodeURIComponent(name)}`, { method: 'DELETE' }))
    loadCatalog(api)
  }
  const stem = (f) => f.replace(/\.\w+$/, '')
  const ext = (f) => f.split('.').pop().toUpperCase()
</script>

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Assets</h1>
      <p>Dateien für Szenen. Im Editor werden sie über den Namen ohne Endung gewählt.</p>
    </div>
    <Segmented bind:value={tab} options={tabs} />
  </div>

  <div class="stagger">
    <Dropzone accept={KINDS[tab].accept} onfiles={upload}
      text={uploading ? `Lade hoch… (${uploading})` : `${KINDS[tab].label} hierher ziehen oder klicken`} hint={KINDS[tab].hint} />

    {#if tab === 'images'}
      <div class="grid">
        {#each catalog.images as f (f)}
          <figure class="tile panel">
            <div class="img"><img class="pixelated" src={`/api/assets/images/${encodeURIComponent(f)}`} alt={f} loading="lazy" /></div>
            <figcaption>
              <span class="name">{stem(f)}</span><span class="chip">{ext(f)}</span>
              <button class="btn icon sm ghost" title="Löschen" onclick={() => remove(f)}><Trash size={14} /></button>
            </figcaption>
          </figure>
        {/each}
      </div>
    {:else}
      <div class="rows panel">
        {#each catalog[tab] as f (f)}
          <div class="row">
            {#if tab === 'videos'}<Film size={16} />{:else}<Type size={16} />{/if}
            <span class="name">{stem(f)}</span><span class="chip">{ext(f)}</span>
            <span class="spacer"></span>
            <button class="btn icon sm ghost" title="Löschen" onclick={() => remove(f)}><Trash size={14} /></button>
          </div>
        {/each}
        {#if tab === 'fonts'}
          {#each builtinFonts as f (f)}
            <div class="row builtin">
              <Lock size={14} /><span class="name">{stem(f)}</span><span class="chip">{ext(f)}</span>
              <span class="muted small">mitgeliefert</span>
            </div>
          {/each}
        {/if}
        {#if !catalog[tab].length && !(tab === 'fonts' && builtinFonts.length)}
          <div class="row muted">Noch keine Dateien.</div>
        {/if}
      </div>
    {/if}
  </div>
</div>

<style>
  .stagger { display: grid; gap: 1.2rem; }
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
