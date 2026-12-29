<script>
  // Weekdays as toggle buttons; value: [0 = Monday, ...], empty = every day. At least one stays on.
  import { t } from '../i18n.js'

  let { value = [], onchange } = $props()
  const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
  const active = $derived(value?.length ? value : [0, 1, 2, 3, 4, 5, 6])

  function toggle(d) {
    const days = active.includes(d) ? active.filter((x) => x !== d) : [...active, d].sort((a, b) => a - b)
    if (days.length) onchange(days.length === 7 ? [] : days)
  }
</script>

<div class="days" role="group" aria-label={t('Days')}>
  {#each DAYS as d, i (d)}
    <button type="button" class={['day', { on: active.includes(i) }]} aria-pressed={active.includes(i)} onclick={() => toggle(i)}>{t(d)}</button>
  {/each}
</div>

<style>
  .days { display: flex; gap: 0.2rem; flex-wrap: wrap; }
  .day {
    min-width: 2.1rem; padding: 0.3rem 0.35rem; cursor: pointer;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm);
    color: var(--muted); font: 500 0.72rem var(--font-mono);
  }
  .day.on { color: var(--amber); border-color: rgba(255, 178, 36, 0.5); background: var(--amber-dim); }
</style>
