<script>
  // Mods page: what the mods take on the SD card (bars, biggest first) and the Pi's RAM over the
  // last 15 minutes (one line; Dotstage keeps a value every 10 s) with what Dotstage itself uses.
  import { HardDrive, MemoryStick } from '@lucide/svelte'
  import { api } from './api.js'
  import { fmtBytes } from './bytes.js'
  import { t } from './i18n.js'
  import { modMeta } from './meta.js'

  const SAMPLES = 90, EVERY = 10000 // 15 minutes, as kept by the server
  let storage = $state(null)
  let ram = $state([]) // [{ at, pct }]
  let mem = $state(null)
  let hover = $state(null) // index into ram

  $effect(() => {
    api('/system/storage').then((r) => (storage = r))
    const sample = async () => {
      mem = await api('/system/memory')
      ram = mem.history.map(([at, pct]) => ({ at: new Date(at * 1000), pct })).slice(-SAMPLES)
    }
    sample()
    const id = setInterval(sample, EVERY)
    return () => clearInterval(id)
  })

  const TOP = 6
  const rows = $derived.by(() => {
    if (!storage) return []
    const top = storage.mods.slice(0, TOP).map((m) => ({ label: modMeta(m.name).label || m.name, bytes: m.bytes }))
    const rest = storage.mods.slice(TOP)
    if (rest.length) top.push({ label: t('{n} more', { n: rest.length }), bytes: rest.reduce((a, m) => a + m.bytes, 0), rest: true })
    return top
  })
  const modsTotal = $derived(storage ? storage.mods.reduce((a, m) => a + m.bytes, 0) : 0)
  const maxRow = $derived(Math.max(1, ...rows.map((r) => r.bytes)))

  // line chart geometry (viewBox units); y is fixed 0-100 % so the line never exaggerates
  const W = 320, H = 96, PAD = { l: 30, r: 6, t: 6, b: 6 }
  const x = (i) => PAD.l + (i * (W - PAD.l - PAD.r)) / (SAMPLES - 1)
  const y = (pct) => PAD.t + ((100 - pct) * (H - PAD.t - PAD.b)) / 100
  const offset = $derived(SAMPLES - ram.length) // newest sample at the right edge
  const path = $derived(ram.map((p, i) => `${i ? 'L' : 'M'}${x(i + offset).toFixed(1)},${y(p.pct).toFixed(1)}`).join(''))
  const area = $derived(ram.length > 1 ? `${path}L${x(SAMPLES - 1)},${y(0)}L${x(offset)},${y(0)}Z` : '')
  const last = $derived(ram.at(-1))
  const shown = $derived(hover != null ? ram[hover] : last)

  function track(e) {
    const r = e.currentTarget.getBoundingClientRect()
    const vx = ((e.clientX - r.left) / r.width) * W
    const i = Math.round(((vx - PAD.l) / (W - PAD.l - PAD.r)) * (SAMPLES - 1)) - offset
    hover = ram.length ? Math.max(0, Math.min(ram.length - 1, i)) : null
  }
  const time = (d) => d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
</script>

<section class="panel res">
  <div class="half">
    <div class="head">
      <HardDrive size={17} /><span class="label">{t('Storage')}</span><span class="spacer"></span>
      {#if storage}<span class="big mono">{fmtBytes(modsTotal)}</span><span class="muted">{t('on the SD card')}</span>{/if}
    </div>
    <ul class="rows">
      {#each rows as r (r.label)}
        <li title={fmtBytes(r.bytes)}>
          <span class="name" class:muted={r.rest}>{r.label}</span>
          <span class="track"><span class="fill" class:rest={r.rest} style:width={`max(2px, ${(100 * r.bytes) / maxRow}%)`}></span></span>
          <span class="mono val">{fmtBytes(r.bytes)}</span>
        </li>
      {/each}
    </ul>
  </div>

  <div class="half">
    <div class="head">
      <MemoryStick size={17} /><span class="label">{t('RAM')}</span><span class="spacer"></span>
      {#if shown}
        <span class="big mono">{Math.round(shown.pct)} %</span><span class="muted">{t('used')}{hover != null ? ` · ${time(shown.at)}` : ''}</span>
      {/if}
    </div>
    {#if mem && !mem.total}
      <p class="muted empty">{t('Only available on the Pi (Linux).')}</p>
    {:else}
      <svg viewBox={`0 0 ${W} ${H}`} class="chart" role="img" aria-label={t('RAM used over the last 15 minutes')}
        onmousemove={track} onmouseleave={() => (hover = null)}>
        {#each [0, 50, 100] as g (g)}
          <line x1={PAD.l} x2={W - PAD.r} y1={y(g)} y2={y(g)} class="grid" />
          <text x={PAD.l - 5} y={y(g) + 3} class="tick">{g}%</text>
        {/each}
        {#if area}<path d={area} class="area" />{/if}
        <path d={path} class="line" />
        {#if hover != null}
          <line x1={x(hover + offset)} x2={x(hover + offset)} y1={PAD.t} y2={H - PAD.b} class="cross" />
          <circle cx={x(hover + offset)} cy={y(ram[hover].pct)} r="4" class="dot" />
        {:else if last}
          <circle cx={x(SAMPLES - 1)} cy={y(last.pct)} r="4" class="dot" />
        {/if}
      </svg>
      {#if shown}
        <p class="foot muted">
          {t('Dotstage itself')}: <span class="mono">{fmtBytes(mem.process)}</span> · {t('free')}: <span class="mono">{fmtBytes(mem.available)}</span> {t('of {total}', { total: fmtBytes(mem.total) })}
        </p>
      {/if}
    {/if}
  </div>
</section>

<style>
  .res { display: grid; grid-template-columns: 1fr 1fr; margin-bottom: 1.2rem; }
  .half { padding: 0.9rem 1.1rem 1rem; display: grid; gap: 0.6rem; align-content: start; min-width: 0; }
  .half + .half { border-left: 1px solid var(--line); }
  .head { display: flex; align-items: baseline; gap: 0.55rem; color: var(--text-2); }
  .head :global(svg) { align-self: center; color: var(--amber); }
  .spacer { flex: 1; }
  .big { font-size: 1.05rem; color: var(--text); }
  .rows { margin: 0; padding: 0; list-style: none; display: grid; gap: 0.35rem; }
  .rows li { display: grid; grid-template-columns: minmax(5rem, 9rem) 1fr 4.2rem; align-items: center; gap: 0.6rem; font-size: 0.84rem; }
  .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-2); }
  .track { display: block; height: 8px; }
  .fill { display: block; height: 100%; border-radius: 0 4px 4px 0; background: #9085e9; }
  .fill.rest { background: #5b616b; }
  .val { text-align: right; color: var(--muted); font-size: 0.76rem; }
  .chart { width: 100%; height: auto; display: block; cursor: crosshair; }
  .grid { stroke: var(--line); stroke-width: 1; }
  .tick { fill: var(--muted); font: 8px var(--font-mono); text-anchor: end; }
  .line { fill: none; stroke: #3987e5; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; vector-effect: non-scaling-stroke; }
  .area { fill: #3987e5; opacity: 0.12; }
  .cross { stroke: var(--muted); stroke-width: 1; stroke-dasharray: 2 2; }
  .dot { fill: #3987e5; stroke: var(--panel); stroke-width: 2; }
  .foot { margin: 0; font-size: 0.8rem; }
  .empty { margin: 0.5rem 0 0; font-size: 0.85rem; }
  @media (max-width: 760px) {
    .res { grid-template-columns: 1fr; }
    .half + .half { border-left: 0; border-top: 1px solid var(--line); }
  }
</style>
