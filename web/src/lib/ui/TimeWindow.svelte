<script>
  // Daily time window { start, end, days }; days: 0 = Monday, empty = every day. End before start = over midnight.
  import { t } from '../i18n.js'
  import DayPicker from './DayPicker.svelte'

  let { value = $bindable() } = $props()
</script>

<div class="tw">
  <input class="input mono" type="time" required bind:value={value.start} aria-label={t('From')} />
  <span class="dim">–</span>
  <input class="input mono" type="time" required bind:value={value.end} aria-label={t('To')} />
  <DayPicker value={value.days} onchange={(days) => (value.days = days)} />
</div>

<style>
  .tw { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
  .tw input { width: 7.2rem; }
</style>
