<script>
  // Editor for an element's "motion": [{ type, amount, speed, edge }], combined.
  // Defaults and ranges mirror dotstage/nodes/motion.py.
  import { Plus, X } from '@lucide/svelte'
  import { t } from '../i18n.js'
  import NumberInput from './NumberInput.svelte'
  import Select from './Select.svelte'

  let { value = [], onchange } = $props()

  // amount: [default, min, max, step, unit]
  const TYPES = {
    wiggle: { label: t('Wiggle'), amount: [1, 1, 8, 1, 'px'] },
    bob: { label: t('Bob'), amount: [2, 1, 16, 1, 'px'], hint: t('Floats up and down') },
    sway: { label: t('Sway'), amount: [2, 1, 16, 1, 'px'], hint: t('Moves left and right') },
    bounce: { label: t('Bounce'), amount: [3, 1, 16, 1, 'px'], hint: t('Hops up like a ball') },
    pulse: { label: t('Pulse'), amount: [70, 10, 100, 10, '%'], hint: t('Fades out and back in') },
    blink: { label: t('Blink') },
    ring: { label: t('Ring'), amount: [1, 1, 8, 1, 'px'], hint: t('Shakes briefly like a ringing bell, then pauses') },
    slide_in: { label: t('Slide in'), hint: t('Comes in from an edge when the scene appears') },
    fade_in: { label: t('Fade in'), hint: t('Fades in when the scene appears') },
  }
  const INTRO = new Set(['slide_in', 'fade_in']) // speed = 1 / seconds, shown as seconds
  const options = Object.entries(TYPES).map(([v, d]) => ({ value: v, label: d.label, hint: d.hint }))
  const edges = [
    { value: 'left', label: t('from the left') }, { value: 'right', label: t('from the right') },
    { value: 'top', label: t('from above') }, { value: 'bottom', label: t('from below') },
  ]
  const fresh = (type) => ({ type, amount: TYPES[type].amount?.[0] ?? null, speed: 1, edge: 'left' })

  const list = $derived(value ?? [])
  const replace = (i, m) => onchange(list.map((x, j) => (j === i ? m : x)))
</script>

<div class="motions">
  {#each list as m, i (i)}
    {const d = $derived(TYPES[m.type] ?? {})}
    <div class="mrow">
      <div class="mtype"><Select value={m.type} {options} label={t('Animation')} onchange={(v) => replace(i, fresh(v))} /></div>
      {#if d.amount}
        <div class="mnum" title={t('Strength')}>
          <NumberInput value={m.amount ?? d.amount[0]} min={d.amount[1]} max={d.amount[2]} step={d.amount[3]} label={t('Strength')}
            onchange={(v) => replace(i, { ...m, amount: v })} />
        </div>
        <span class="unit">{d.amount[4]}</span>
      {/if}
      {#if INTRO.has(m.type)}
        <div class="mnum" title={t('How long')}>
          <NumberInput value={Math.round(100 / (m.speed || 1)) / 100} min={0.1} max={10} step={0.1} label={t('How long')}
            onchange={(v) => replace(i, { ...m, speed: Math.round(100 / Math.max(0.1, v)) / 100 })} />
        </div>
        <span class="unit">s</span>
      {:else}
        <div class="mnum" title={t('Speed')}>
          <NumberInput value={m.speed ?? 1} min={0.1} max={10} step={0.1} label={t('Speed')} onchange={(v) => replace(i, { ...m, speed: v })} />
        </div>
        <span class="unit">×/s</span>
      {/if}
      {#if m.type === 'slide_in'}
        <div class="medge"><Select value={m.edge} options={edges} label={t('Direction')} onchange={(v) => replace(i, { ...m, edge: v })} /></div>
      {/if}
      <span class="spacer"></span>
      <button type="button" class="btn icon sm ghost" title={t('Remove')} onclick={() => onchange(list.filter((_, j) => j !== i))}><X size={13} /></button>
    </div>
  {/each}
  <button type="button" class="btn sm ghost add" onclick={() => onchange([...list, fresh('bob')])}><Plus size={13} /> {t('Animation')}</button>
</div>

<style>
  .motions { display: grid; gap: 0.35rem; width: 100%; }
  .mrow { display: flex; align-items: center; gap: 0.35rem; flex-wrap: wrap; }
  .mtype { flex: 1 1 7rem; min-width: 0; }
  .mnum { width: 6rem; }
  .medge { flex: 1 1 7rem; min-width: 0; }
  .unit { color: var(--muted); font-size: 0.75rem; min-width: 1.2rem; }
  .spacer { flex: 1; }
  .add { justify-self: start; }
</style>
