<script>
  import { ArrowLeft } from '@lucide/svelte'
  import { contents, exists, load, render } from '../lib/docs.js'
  import { lang, t } from '../lib/i18n.js'

  let { path = '' } = $props() // "using/playlist.md#anchor", empty for the contents
  const doc = $derived(path.split('#')[0] || 'README.md')
  const anchor = $derived(decodeURIComponent(path.split('#')[1] ?? ''))

  let html = $state('')
  let groups = $state([])
  load('README.md').then((md) => (groups = contents(md)))

  $effect(() => {
    const d = doc
    if (!exists(d)) return void (html = '')
    load(d).then((md) => d === doc && (html = render(md, d)))
  })

  $effect(() => {
    if (!html) return
    const el = anchor && document.getElementById(anchor)
    if (el) el.scrollIntoView()
    else scrollTo(0, 0)
  })
</script>

<div class="help">
  <aside class="toc">
    <a href="#/help" class={{ active: doc === 'README.md' }}>{t('Contents')}</a>
    {#each groups as g (g.title)}
      <div class="label">{g.title}</div>
      {#each g.docs as d (d.path)}
        <a href="#/help/{d.path}" class={{ active: doc === d.path }}>{d.title}</a>
      {/each}
    {/each}
  </aside>

  <div>
    {#if doc !== 'README.md'}<a class="back" href="#/help"><ArrowLeft size={14} /> {t('Contents')}</a>{/if}
    {#if lang !== 'en'}<p class="note">{t('The help is only available in English.')}</p>{/if}
    {#if exists(doc)}
      <article class="doc">{@html html}</article>
    {:else}
      <p class="note">{t('This help page does not exist.')}</p>
    {/if}
  </div>
</div>

<style>
  .help { display: grid; grid-template-columns: 15rem minmax(0, 1fr); gap: 2rem; align-items: start; }
  .toc {
    /* the paddings of main (App.svelte) and the 1px line of the bar: it sticks where it starts and ends */
    position: sticky; top: calc(var(--bar-h) + 1px + 1.8rem); display: grid; gap: 0.1rem;
    max-height: calc(100vh - var(--bar-h) - 1px - 5.8rem); overflow: auto; overscroll-behavior: contain; font-size: 0.88rem;
  }
  .toc .label { padding: 0.9rem 0.6rem 0.3rem; }
  .toc a { padding: 0.3rem 0.6rem; border-radius: var(--radius-sm); color: var(--text-2); }
  .toc a:hover { background: var(--panel-2); color: var(--text); }
  .toc a.active { background: var(--amber-dim); color: var(--amber); }
  .back { display: none; align-items: center; gap: 0.35rem; margin-bottom: 0.8rem; color: var(--amber); font-size: 0.88rem; }
  .note { margin: 0 0 1rem; color: var(--muted); font-size: 0.85rem; }
  @media (max-width: 860px) {
    .help { grid-template-columns: minmax(0, 1fr); }
    .toc { display: none; }
    .back { display: inline-flex; }
  }
</style>
