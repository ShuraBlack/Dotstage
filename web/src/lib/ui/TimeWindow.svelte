<script>
  // Daily time window { start, end, days }; days: 0 = Monday, empty = every day. End before start = over midnight.
  import { t } from '../i18n.js'
  import DayPicker from './DayPicker.svelte'
  import TimePoint from './TimePoint.svelte'

  let { value = $bindable(), children } = $props() // children: controls after the days
</script>

<div class="tw">
  <div class="row">
    <span class="from"><TimePoint value={value.start} onchange={(v) => (value.start = v)} label={t('From')} /> <span class="dim">–</span></span>
    <TimePoint value={value.end} onchange={(v) => (value.end = v)} label={t('To')} />
  </div>
  <div class="row">
    <DayPicker value={value.days} onchange={(days) => (value.days = days)} />
    {@render children?.()}
  </div>
</div>

<style>
  .tw { flex: 1; min-width: 0; display: grid; gap: 0.5rem; line-height: normal; }
  .row { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; min-width: 0; }
  .from { display: inline-flex; align-items: center; gap: 0.4rem; max-width: 100%; }
</style>
