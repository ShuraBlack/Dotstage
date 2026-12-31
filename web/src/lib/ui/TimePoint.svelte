<script>
  // One end of a time window: "HH:MM", or "sunrise" / "sunset" with minutes before or after ("sunset-30").
  import { t } from '../i18n.js'
  import { session } from '../state.svelte.js'
  import NumberInput from './NumberInput.svelte'
  import Select from './Select.svelte'

  let { value, onchange, label = t('Time') } = $props()
  const KINDS = [
    { value: 'time', label: t('Clock time') }, { value: 'sunrise', label: t('Sunrise') }, { value: 'sunset', label: t('Sunset') },
  ]
  const kind = $derived(/^sun(rise|set)/.exec(value ?? '')?.[0] ?? 'time')
  const offset = $derived(kind === 'time' ? 0 : Number(value.slice(kind.length)) || 0)
  const point = (k, min) => (min ? `${k}${min > 0 ? '+' : ''}${min}` : k)
  // today's time at the place from the settings (the server keeps it within the day too)
  const today = $derived.by(() => {
    const [h, m] = (session.status?.sun?.[kind] ?? '').split(':').map(Number)
    if (m === undefined) return ''
    const min = Math.max(0, Math.min(1439, h * 60 + m + offset))
    return `${String(Math.floor(min / 60)).padStart(2, '0')}:${String(min % 60).padStart(2, '0')}`
  })
  const pick = (k) => k !== kind && onchange?.(k === 'time' ? today || '20:00' : k)
</script>

<span class="tp" role="group" aria-label={label}>
  <span class="kind"><Select value={kind} options={KINDS} {label} onchange={pick} /></span>
  {#if kind === 'time'}
    <input class="input mono" type="time" required {value} aria-label={label} onchange={(e) => e.target.value && onchange?.(e.target.value)} />
  {:else}
    <span class="off" title={t('Minutes before (−) or after (+)')}>
      <NumberInput value={offset} min={-600} max={600} step={5} label={t('Minutes before (−) or after (+)')} onchange={(v) => onchange?.(point(kind, Math.round(v)))} />
    </span>
    <span class="dim min">min</span>
    {#if today}<span class="mono muted" title={t('Today, at the location from System → Display & server')}>= {today}</span>{/if}
  {/if}
</span>

<style>
  .tp { display: inline-flex; align-items: center; gap: 0.3rem; min-width: 0; max-width: 100%; }
  .kind { width: 10.8rem; min-width: 0; }
  .off { flex: none; width: 6.5rem; }
  input { flex: none; width: 7.2rem; }
  .muted { font-size: 0.8rem; white-space: nowrap; }
  @media (max-width: 480px) { .min { display: none; } } /* room for the word "Sonnenuntergang" */
</style>
