<script>
  // Daily time window { start, end, days }; days: 0 = Monday, empty = every day. End before start = over midnight.
  import { t } from '../i18n.js'

  let { value = $bindable() } = $props()
  const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
  const active = $derived(value.days?.length ? value.days : [0, 1, 2, 3, 4, 5, 6])

  function toggle(d) {
    const days = active.includes(d) ? active.filter((x) => x !== d) : [...active, d].sort((a, b) => a - b)
    if (days.length) value.days = days.length === 7 ? [] : days // at least one day; all = []
  }
</script>

<div class="tw">
  <input class="input mono" type="time" required bind:value={value.start} aria-label={t('From')} />
  <span class="dim">–</span>
  <input class="input mono" type="time" required bind:value={value.end} aria-label={t('To')} />
  <div class="days" role="group" aria-label={t('Days')}>
    {#each DAYS as d, i (d)}
      <button type="button" class="day" class:on={active.includes(i)} aria-pressed={active.includes(i)} onclick={() => toggle(i)}>{t(d)}</button>
    {/each}
  </div>
</div>

<style>
  .tw { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
  .tw input { width: 7.2rem; }
  .days { display: flex; gap: 0.2rem; }
  .day {
    min-width: 2.1rem; padding: 0.3rem 0.35rem; cursor: pointer;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm);
    color: var(--muted); font: 500 0.72rem var(--font-mono);
  }
  .day.on { color: var(--amber); border-color: rgba(255, 178, 36, 0.5); background: var(--amber-dim); }
</style>
