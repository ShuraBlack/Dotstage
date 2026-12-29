<script>
  // Mods page: what the mods take on the SD card (bars, biggest first) and the Pi's RAM over the
  // last 15 minutes (one line; Dotstage keeps a value every 10 s) with what Dotstage itself uses;
  // below, the load of each CPU core and the SoC temperature over the same time.
  import { Cpu, HardDrive, MemoryStick } from '@lucide/svelte'
  import { api } from './api.js'
  import { fmtBytes } from './bytes.js'
  import { t } from './i18n.js'
  import { modMeta } from './meta.js'
  import { poll } from './poll.js'
  import PythonRuntime from './PythonRuntime.svelte'

  const SAMPLES = 90, EVERY = 10000 // 15 minutes, as kept by the server
  let storage = $state(null)
  let ram = $state([]) // [{ at, pct }]
  let mem = $state(null)
  let hover = $state(null) // index into ram
  let cpu = $state(null) // { isolated: [core], history: [[unix time, [% per core], °C]] }
  let cpuHover = $state(null) // index into cpuH

  $effect(() => {
    api('/system/storage').then((r) => (storage = r))
    const sample = async () => {
      api('/system/cpu').then((r) => (cpu = r))
      mem = await api('/system/memory')
      ram = mem.history.map(([at, pct]) => ({ at: new Date(at * 1000), pct })).slice(-SAMPLES)
    }
    sample()
    return poll(sample, EVERY)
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
  // CPU: one sparkline per core (0-100 %) and one for the temperature, sharing the hover
  const SW = 300, SH = 22
  const cpuH = $derived(cpu ? cpu.history.slice(-SAMPLES) : [])
  const cpuAt = $derived(cpuHover != null ? cpuH[cpuHover] : cpuH.at(-1))
  const cores = $derived(cpuAt ? cpuAt[1].map((_, i) => i) : [])
  const spark = (values, lo, hi) => {
    const off = SAMPLES - values.length
    return values.map((v, i) => `${i ? 'L' : 'M'}${((i + off) * SW / (SAMPLES - 1)).toFixed(1)},${(2 + (1 - (Math.min(hi, Math.max(lo, v ?? lo)) - lo) / (hi - lo)) * (SH - 4)).toFixed(1)}`).join('')
  }
  const hx = $derived(((cpuHover ?? 0) + SAMPLES - cpuH.length) * SW / (SAMPLES - 1))
  function trackCpu(e) {
    const r = e.currentTarget.querySelector('.spark').getBoundingClientRect() // all sparklines share its x range
    const i = Math.round(((e.clientX - r.left) / r.width) * (SAMPLES - 1)) - (SAMPLES - cpuH.length)
    cpuHover = cpuH.length ? Math.max(0, Math.min(cpuH.length - 1, i)) : null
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
          <span class={['name', { muted: r.rest }]}>{r.label}</span>
          <span class="track"><span class={['fill', { rest: r.rest }]} style:width={`max(2px, ${(100 * r.bytes) / maxRow}%)`}></span></span>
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

  <div class="half cpu">
    <div class="head">
      <Cpu size={17} /><span class="label">{t('CPU')}</span><span class="spacer"></span>
      {#if cpuAt}
        <span class="big mono">{Math.round(cpuAt[1].reduce((a, v) => a + v, 0) / cpuAt[1].length)} %</span>
        <span class="muted">{t('average')}{cpuAt[2] != null ? ` · ${cpuAt[2].toFixed(0)} °C` : ''}{cpuHover != null ? ` · ${time(new Date(cpuAt[0] * 1000))}` : ''}</span>
      {/if}
    </div>
    {#if cpu && !cpu.history.length}
      <p class="muted empty">{mem && !mem.total ? t('Only available on the Pi (Linux).') : t('The first values come after 10 seconds.')}</p>
    {:else if cpuAt}
      <ul class="rows" role="img" aria-label={t('CPU load per core over the last 15 minutes')}
        onmousemove={trackCpu} onmouseleave={() => (cpuHover = null)}>
        {#each cores as c (c)}
          {const reserved = $derived(cpu.isolated.includes(c))}
          <li title={reserved ? t('Reserved for the matrix refresh (isolcpus); a high load here is normal') : ''}>
            <span class="name">{t('Core {n}', { n: c })}{#if reserved}<span class="tag">{t('matrix')}</span>{/if}</span>
            <svg viewBox={`0 0 ${SW} ${SH}`} preserveAspectRatio="none" class="spark">
              <path d={spark(cpuH.map((s) => s[1][c]), 0, 100)} class={['line', { reserved }]} />
              {#if cpuHover != null}<line x1={hx} x2={hx} y1="0" y2={SH} class="cross" />{/if}
            </svg>
            <span class="mono val">{Math.round(cpuAt[1][c])} %</span>
          </li>
        {/each}
        {#if cpuAt[2] != null}
          <li>
            <span class="name">{t('Temperature')}</span>
            <svg viewBox={`0 0 ${SW} ${SH}`} preserveAspectRatio="none" class="spark">
              <path d={spark(cpuH.map((s) => s[2]), 30, 90)} class="line temp" />
              {#if cpuHover != null}<line x1={hx} x2={hx} y1="0" y2={SH} class="cross" />{/if}
            </svg>
            <span class="mono val">{cpuAt[2].toFixed(1)} °C</span>
          </li>
        {/if}
      </ul>
    {/if}
  </div>

  <PythonRuntime />
</section>

<style>
  .res { display: grid; grid-template-columns: 1fr 1fr; margin-bottom: 1.2rem; }
  .half { padding: 0.9rem 1.1rem 1rem; display: grid; gap: 0.6rem; align-content: start; min-width: 0; }
  .half + .half { border-left: 1px solid var(--line); }
  .half.cpu { grid-column: 1 / -1; border-left: 0; border-top: 1px solid var(--line); }
  .cpu .rows { cursor: crosshair; }
  .spark { width: 100%; height: 22px; display: block; }
  .line.reserved { stroke: #5b616b; }
  .line.temp { stroke: var(--amber); }
  .tag { margin-left: 0.4rem; padding: 0 0.3rem; border: 1px solid var(--line); border-radius: 3px; font-size: 0.68rem; color: var(--muted); }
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
  .cross { stroke: var(--muted); stroke-width: 1; stroke-dasharray: 2 2; vector-effect: non-scaling-stroke; }
  .dot { fill: #3987e5; stroke: var(--panel); stroke-width: 2; }
  .foot { margin: 0; font-size: 0.8rem; }
  .empty { margin: 0.5rem 0 0; font-size: 0.85rem; }
  @media (max-width: 760px) {
    .res { grid-template-columns: 1fr; }
    .half + .half { border-left: 0; border-top: 1px solid var(--line); }
  }
</style>
