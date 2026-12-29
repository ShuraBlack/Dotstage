<script>
  // SD card at a glance: one stacked bar (part of a whole) with a legend that doubles as the table.
  import { HardDrive } from '@lucide/svelte'
  import { api } from './api.js'
  import { fmtBytes } from './bytes.js'
  import { t } from './i18n.js'

  let { refresh = 0 } = $props() // change it to fetch again (e.g. after an upload)
  let s = $state(null)
  let hover = $state(null)
  $effect(() => { refresh; api('/system/storage').then((r) => (s = r)) })

  // categorical slots validated against the dark panel (dataviz validator, all checks pass);
  // "other" is a neutral gray and free space is the empty track
  const parts = $derived.by(() => {
    if (!s) return []
    const mods = s.mods.reduce((a, m) => a + m.bytes, 0)
    const own = s.assets.images + s.assets.videos + s.assets.fonts + mods + s.mod_data
    return [
      { key: 'images', label: t('Images'), bytes: s.assets.images, color: '#3987e5' },
      { key: 'videos', label: 'Videos', bytes: s.assets.videos, color: '#d95926' },
      { key: 'fonts', label: t('Fonts'), bytes: s.assets.fonts, color: '#199e70' },
      { key: 'mods', label: 'Mods', bytes: mods, color: '#9085e9' },
      { key: 'moddata', label: t('Games & mod data'), bytes: s.mod_data, color: '#d55181' },
      { key: 'other', label: t('System & other'), bytes: Math.max(0, s.used - own), color: '#5b616b' },
    ]
  })
  const pct = (b) => (s ? (100 * b) / s.total : 0)
  const usedPct = $derived(s ? Math.round((100 * s.used) / s.total) : 0)
</script>

<section class="panel sd">
  <div class="head">
    <HardDrive size={18} />
    <span class="label">{t('SD card')}</span>
    <span class="spacer"></span>
    {#if s}
      <span class="big mono">{fmtBytes(s.free)}</span><span class="muted">{t('free of {total}', { total: fmtBytes(s.total) })}</span>
    {/if}
  </div>
  {#if s}
    <div class="bar" role="img" aria-label={t('{pct} % used', { pct: usedPct })} onmouseleave={() => (hover = null)}>
      {#each parts.filter((p) => p.bytes > 0) as p (p.key)}
        <span class="seg" style:width={`max(3px, ${pct(p.bytes)}%)`} style:background={p.color}
          onmouseenter={() => (hover = p)} role="presentation"></span>
      {/each}
      {#if hover}
        <span class="tip"><b>{hover.label}</b> {fmtBytes(hover.bytes)} · {pct(hover.bytes).toLocaleString(undefined, { maximumFractionDigits: 1 })} %</span>
      {/if}
    </div>
    <ul class="legend">
      {#each parts as p (p.key)}
        <li class={{ dim: hover && hover !== p }}><span class="sw" style:background={p.color}></span>{p.label} <span class="mono">{fmtBytes(p.bytes)}</span></li>
      {/each}
      <li class={{ dim: !!hover }}><span class="sw free"></span>{t('Free')} <span class="mono">{fmtBytes(s.free)}</span></li>
    </ul>
  {:else}
    <div class="bar loading"></div>
  {/if}
</section>

<style>
  .sd { padding: 0.9rem 1.1rem 1rem; margin-bottom: 1.2rem; display: grid; gap: 0.7rem; }
  .head { display: flex; align-items: baseline; gap: 0.6rem; color: var(--text-2); }
  .head :global(svg) { align-self: center; color: var(--amber); }
  .spacer { flex: 1; }
  .big { font-size: 1.05rem; color: var(--text); }
  .bar { position: relative; display: flex; gap: 2px; height: 14px; border-radius: 4px; background: var(--inset); box-shadow: inset 0 0 0 1px var(--line); }
  .bar.loading { opacity: 0.5; }
  .seg { height: 100%; transition: filter 0.15s; cursor: default; }
  .seg:first-child { border-radius: 4px 0 0 4px; }
  .seg:hover { filter: brightness(1.25); }
  .tip { position: absolute; bottom: calc(100% + 6px); left: 0; padding: 0.25rem 0.55rem; border-radius: 6px; background: var(--panel-3); border: 1px solid var(--line-2); color: var(--text-2); font-size: 0.8rem; white-space: nowrap; pointer-events: none; }
  .tip b { color: var(--text); font-weight: 600; }
  .legend { display: flex; flex-wrap: wrap; gap: 0.35rem 1.2rem; margin: 0; padding: 0; list-style: none; font-size: 0.84rem; color: var(--text-2); }
  .legend li { display: flex; align-items: center; gap: 0.4rem; transition: opacity 0.15s; }
  .legend li.dim { opacity: 0.45; }
  .legend .mono { color: var(--muted); font-size: 0.78rem; }
  .sw { width: 10px; height: 10px; border-radius: 3px; }
  .sw.free { background: var(--inset); box-shadow: inset 0 0 0 1px var(--line-2); }
</style>
