<script>
  // System → Log: the server's recent log (RAM, last 1000 lines).
  import { Copy } from '@lucide/svelte'
  import { api } from './api.js'
  import { t } from './i18n.js'
  import { poll } from './poll.js'
  import { copyText } from './state.svelte.js'
  import { atEnd } from './util.js'
  import Segmented from './ui/Segmented.svelte'

  // only new lines every 3 s while this page is open
  let logLines = $state([])
  let logLevel = $state('INFO')
  let logLast = 0 // plain, not $state: the effect below must not rerun on every poll
  let logPinned = true // scrolled to the bottom: follow new lines
  const RANK = { DEBUG: 0, INFO: 1, WARNING: 2, ERROR: 3, CRITICAL: 4 }
  const shownLog = $derived(logLines.filter((l) => (RANK[l.level] ?? 1) >= RANK[logLevel]))
  const logText = (l) => `${new Date(l.time * 1000).toLocaleString()} ${l.level} ${l.name}: ${l.text}`
  async function pollLogs() {
    const fresh = await api(`/system/logs?after=${logLast}`)
    if (!fresh.length) return
    logLines = fresh[0].n <= logLast ? fresh : [...logLines, ...fresh].slice(-1000) // restarted: start over
    logLast = fresh.at(-1).n
  }
  $effect(() => {
    pollLogs().catch(() => {})
    return poll(pollLogs, 3000)
  })
</script>

<section class="panel" id="logs">
  <div class="panel-head">
    <span class="label">{t('Log')}</span><span class="spacer"></span>
    <Segmented size="sm" bind:value={logLevel}
      options={[{ value: 'INFO', label: t('All') }, { value: 'WARNING', label: t('Warnings') }, { value: 'ERROR', label: t('Errors') }]} />
    <button class="btn sm" disabled={!shownLog.length} onclick={() => copyText(shownLog.map(logText).join('\n'), t('Log'))}><Copy size={14} /> {t('Copy')}</button>
  </div>
  <div class="panel-body grid">
    <div class="log" {@attach (el) => { shownLog; if (logPinned) el.scrollTop = el.scrollHeight }}
      onscroll={(e) => { logPinned = atEnd(e.currentTarget) }}>
      {#each shownLog as l (l.n)}
        <div class={l.level.toLowerCase()} title={logText(l)}><span class="when">{new Date(l.time * 1000).toLocaleTimeString()}</span> <span class="who">{l.name}</span> {l.text}</div>
      {:else}
        <div class="when">{t('No entries since the last start.')}</div>
      {/each}
    </div>
    <p class="note">{t('The last 1000 lines since Dotstage started. Older ones and crashes: journalctl -u dotstage on the Pi.')}</p>
  </div>
</section>

<style>
  section { scroll-margin-top: 4.5rem; }
  .note { margin: 0 0 0.8rem; color: var(--muted); font-size: 0.86rem; }
  .grid { display: grid; gap: 0.8rem; }
  .grid .note { margin: 0; }
  .log { height: 20rem; overflow: auto; padding: 0.6rem 0.8rem; background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); font: 0.72rem/1.5 var(--font-mono); color: var(--text-2); }
  .log div { white-space: pre-wrap; overflow-wrap: anywhere; }
  .log .when, .log .who { color: var(--muted); }
  .log .warning { color: var(--amber); }
  .log .error, .log .critical { color: var(--red); }
  @media (max-width: 860px) { .panel-head { flex-wrap: wrap; height: auto; } }
</style>
