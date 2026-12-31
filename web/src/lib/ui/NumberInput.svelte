<script>
  // Number field with steppers (Shift = x10); nullable fields accept empty (= default value).
  // min is allowed itself, above is not (e.g. above 0: a speed).
  import { Minus, Plus } from '@lucide/svelte'
  import { t } from '../i18n.js'

  let { value = $bindable(), min, above, max, step = 1, nullable = false, placeholder = '', label = null, onchange } = $props()

  function clamp(v) {
    if (min !== undefined && min !== null && v < min) v = min
    if (max !== undefined && max !== null && v > max) v = max
    return Math.round(v * 1000) / 1000
  }
  function set(v) {
    value = v
    onchange?.(v)
  }
  const allowed = (v) => above === undefined || v > above
  function bump(dir, e) {
    const s = e?.shiftKey ? step * 10 : step
    const v = clamp(Number(value ?? min ?? 0) + dir * s)
    if (allowed(v)) set(v)
  }
  function typed(e) {
    const raw = e.target.value.trim().replace(',', '.')
    if (raw === '' && nullable) return set(null)
    const n = Number(raw)
    if (raw !== '' && !Number.isNaN(n) && allowed(clamp(n))) set(clamp(n))
    e.target.value = value ?? '' // also when the limit gave the same value as before
  }
  function key(e) {
    if (e.key === 'ArrowUp') { bump(1, e); e.preventDefault() }
    if (e.key === 'ArrowDown') { bump(-1, e); e.preventDefault() }
  }
</script>

<div class="num">
  <button type="button" tabindex="-1" onclick={(e) => bump(-1, e)} aria-label={t('Decrease')}><Minus size={13} /></button>
  <input
    class="mono" inputmode="decimal" aria-label={label} value={value ?? ''} placeholder={nullable ? placeholder || t('Default') : placeholder}
    onchange={typed} onkeydown={key}
  />
  <button type="button" tabindex="-1" onclick={(e) => bump(1, e)} aria-label={t('Increase')}><Plus size={13} /></button>
</div>

<style>
  .num {
    display: flex; align-items: stretch; height: 2.25rem; width: 100%; min-width: 6.5rem;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm);
    box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.35);
  }
  .num:focus-within { border-color: var(--amber); box-shadow: 0 0 0 3px var(--amber-dim); }
  input { flex: 1; min-width: 0; text-align: center; background: none; border: 0; color: var(--text); font-size: 0.78rem; }
  input:focus { outline: none; }
  input::placeholder { color: var(--placeholder); }
  button {
    width: 1.9rem; flex: none; display: grid; place-items: center;
    background: none; border: 0; color: var(--muted); cursor: pointer;
  }
  button:hover { color: var(--amber); }
</style>
