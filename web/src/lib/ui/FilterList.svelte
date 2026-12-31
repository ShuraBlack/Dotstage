<script>
  // Editor for an element's "filters": [{ type, amount, color }], applied top to bottom.
  // Defaults and ranges mirror dotstage/nodes/filters.py.
  import { ArrowUp, Plus, X } from '@lucide/svelte'
  import { t } from '../i18n.js'
  import ColorInput from './ColorInput.svelte'
  import NumberInput from './NumberInput.svelte'
  import Select from './Select.svelte'

  let { value = [], onchange } = $props()

  // amount: [default, min, max, step, unit]; color: default color if the filter uses one
  const TYPES = {
    threshold: { label: t('Threshold'), amount: [64, 0, 255, 8, ''], hint: t('Darker pixels become transparent') },
    color_key: { label: t('Color key'), amount: [40, 0, 255, 8, ''], color: '#00ff00', hint: t('This color (± tolerance) becomes transparent') },
    outline: { label: t('Stroke'), amount: [1, 1, 4, 1, 'px'], color: '#000000' },
    glow: { label: t('Glow'), amount: [2, 0.5, 6, 0.5, 'px'] },
    opacity: { label: t('Opacity'), amount: [50, 0, 100, 5, '%'] },
    brightness: { label: t('Brightness'), amount: [150, 0, 500, 10, '%'] },
    contrast: { label: t('Contrast'), amount: [150, 0, 500, 10, '%'] },
    saturation: { label: t('Saturation'), amount: [0, 0, 500, 10, '%'], hint: t('0 % = grayscale') },
    hue: { label: t('Hue shift'), amount: [90, 0, 359, 15, '°'] },
    tint: { label: t('Tint'), amount: [100, 0, 100, 10, '%'], color: '#ffb224' },
    invert: { label: t('Invert') },
    posterize: { label: t('Posterize'), amount: [3, 1, 8, 1, 'bit'] },
    pixelate: { label: t('Pixelate'), amount: [2, 1, 16, 1, 'px'] },
    blur: { label: t('Blur'), amount: [1, 0, 6, 0.5, 'px'] },
  }
  const options = Object.entries(TYPES).map(([v, d]) => ({ value: v, label: d.label, hint: d.hint }))
  const fresh = (type) => ({ type, amount: TYPES[type].amount?.[0] ?? null, color: TYPES[type].color ?? '#000000' })

  const list = $derived(value ?? [])
  const replace = (i, f) => onchange(list.map((x, j) => (j === i ? f : x)))
  function up(i) {
    const next = [...list]
    ;[next[i - 1], next[i]] = [next[i], next[i - 1]]
    onchange(next)
  }
</script>

<div class="filters">
  {#each list as f, i (i)}
    {const d = $derived(TYPES[f.type] ?? {})}
    <div class="frow">
      <div class="ftype"><Select value={f.type} {options} label={t('Filter')} onchange={(v) => replace(i, fresh(v))} /></div>
      {#if d.amount}
        <div class="famount">
          <NumberInput value={f.amount ?? d.amount[0]} min={d.amount[1]} max={d.amount[2]} step={d.amount[3]} label={t('Strength')}
            onchange={(v) => replace(i, { ...f, amount: v })} />
        </div>
        {#if d.amount[4]}<span class="unit">{d.amount[4]}</span>{/if}
      {/if}
      {#if d.color}<ColorInput value={f.color} label={t('Color')} onchange={(v) => replace(i, { ...f, color: v })} />{/if}
      <span class="spacer"></span>
      {#if i > 0}
        <button type="button" class="btn icon sm ghost" title={t('Move up')} onclick={() => up(i)}><ArrowUp size={13} /></button>
      {/if}
      <button type="button" class="btn icon sm ghost" title={t('Remove')} onclick={() => onchange(list.filter((_, j) => j !== i))}><X size={13} /></button>
    </div>
  {/each}
  <button type="button" class="btn sm ghost add" onclick={() => onchange([...list, fresh('threshold')])}><Plus size={13} /> {t('Filter')}</button>
</div>

<style>
  .filters { display: grid; gap: 0.35rem; width: 100%; }
  .frow { display: flex; align-items: center; gap: 0.35rem; flex-wrap: wrap; }
  .ftype { flex: 1 1 8rem; min-width: 0; }
  .famount { width: 7.5rem; }
  .unit { color: var(--muted); font-size: 0.75rem; min-width: 1.2rem; }
  .spacer { flex: 1; }
  .add { justify-self: start; }
</style>
