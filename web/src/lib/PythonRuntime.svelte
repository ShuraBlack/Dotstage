<script>
  // Mods page, collapsed by default: the Python that runs Dotstage and how it behaves.
  // Only asks the server while it is open.
  import { ChevronRight, Terminal } from '@lucide/svelte'
  import { api } from './api.js'
  import { t } from './i18n.js'
  import { poll } from './poll.js'

  let open = $state(false)
  let py = $state(null)
  let cpu = $state(null) // { pct, secs }: secs = 0 for the average since the start

  $effect(() => {
    if (!open) return
    let before = null
    const sample = async () => {
      const now = await api('/system/python')
      // after a restart the counters begin again
      const from = before && before.uptime < now.uptime ? before : { uptime: 0, cpu_seconds: 0 }
      const secs = now.uptime - from.uptime
      cpu = { pct: (100 * (now.cpu_seconds - from.cpu_seconds)) / secs, secs: from.uptime ? Math.round(secs) : 0 }
      before = py = now
    }
    sample().catch(() => {}) // poll tries again
    return poll(sample, 10000)
  })

  const duration = (s) => t('{d} d {h} h {m} min', { d: Math.floor(s / 86400), h: Math.floor(s / 3600) % 24, m: Math.floor(s / 60) % 60 })
</script>

<details class="py" bind:open>
  <summary><Terminal size={17} /><span class="label">{t('Python runtime')}</span><span class="spacer"></span><span class="chev"><ChevronRight size={16} /></span></summary>
  {#if py}
    <dl>
      <div><dt>{t('Version')}</dt><dd class="mono">{py.implementation} {py.version}</dd></div>
      <div><dt>{t('Operating system')}</dt><dd class="mono">{py.platform} ({py.machine})</dd></div>
      <div><dt>{t('Interpreter')}</dt><dd class="mono">{py.executable}</dd></div>
      <div><dt>{t('Running for')}</dt><dd class="mono">{duration(py.uptime)}</dd></div>
      <div>
        <dt>{t('CPU use')}</dt>
        <dd><span class="mono">{cpu.pct.toFixed(1)} %</span> <small>{cpu.secs ? t('last {n} s', { n: cpu.secs }) : t('average since start')} · {t('100 % = one full core')}</small></dd>
      </div>
      <div><dt>{t('Threads')}</dt><dd><span class="mono">{py.threads.length}</span> <small>{py.threads.join(', ')}</small></dd></div>
      <div><dt>{t('Async tasks')}</dt><dd class="mono">{py.tasks}</dd></div>
      <div>
        <dt>{t('Event loop delay')}</dt>
        <dd><span class="mono">{py.loop_ms} ms</span> <small>{t('How long other work kept this request waiting; high values make the web interface slow')}</small></dd>
      </div>
      <div>
        <dt>{t('Garbage collector')}</dt>
        <dd>
          {#if py.gc.enabled}
            <span class="mono" title={t('Runs per generation, youngest first')}>{t('{n} runs', { n: py.gc.runs.join(' / ') })}</span>
            <small>{t('{n} objects freed', { n: py.gc.collected })} · {t('{n} not collectable', { n: py.gc.uncollectable })}</small>
          {:else}{t('off')}{/if}
        </dd>
      </div>
    </dl>
  {/if}
</details>

<style>
  .py { grid-column: 1 / -1; border-top: 1px solid var(--line); min-width: 0; }
  summary { display: flex; align-items: center; gap: 0.55rem; padding: 0.8rem 1.1rem; cursor: pointer; list-style: none; color: var(--text-2); }
  summary::-webkit-details-marker { display: none; }
  summary > :global(svg) { color: var(--amber); }
  .spacer { flex: 1; }
  .chev { display: grid; transition: transform 0.15s; }
  .py[open] .chev { transform: rotate(90deg); }
  dl { margin: 0; padding: 0 1.1rem 1rem; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr)); gap: 0.7rem 1.5rem; font-size: 0.84rem; }
  dl div { min-width: 0; }
  dt { color: var(--muted); font-size: 0.76rem; }
  dd { margin: 0; color: var(--text-2); overflow-wrap: anywhere; }
  small { color: var(--muted); }
</style>
