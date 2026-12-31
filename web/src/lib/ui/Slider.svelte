<script>
  let { value = $bindable(0), min = 0, max = 100, step = 1, oninput, onchange, unit = '', label = null } = $props()
  const pct = $derived(((Number(value ?? min) - min) / (max - min || 1)) * 100)
</script>

<div class="slider">
  <input
    type="range" aria-label={label} {min} {max} {step} bind:value style:--p="{pct}%"
    oninput={() => oninput?.(value)} onchange={() => onchange?.(value)}
  />
  <span class="mono out">{value ?? '–'}{unit}</span>
</div>

<style>
  .slider { display: flex; align-items: center; gap: 0.7rem; width: 100%; }
  input { flex: 1; appearance: none; height: 2rem; background: transparent; cursor: pointer; margin: 0; min-width: 0; }
  input::-webkit-slider-runnable-track {
    height: 6px; border-radius: 6px; border: 1px solid var(--line);
    background: linear-gradient(90deg, var(--amber) var(--p), var(--inset) var(--p));
    box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.5);
  }
  input::-moz-range-track { height: 6px; border-radius: 6px; background: var(--inset); border: 1px solid var(--line); }
  input::-moz-range-progress { height: 6px; border-radius: 6px; background: var(--amber); }
  input::-webkit-slider-thumb {
    appearance: none; width: 16px; height: 16px; margin-top: -6px; border-radius: 4px;
    background: linear-gradient(180deg, #f4f1ea, #b9b5ac); border: 1px solid #000;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.6);
  }
  input::-moz-range-thumb { width: 16px; height: 16px; border-radius: 4px; background: #e9e5dc; border: 1px solid #000; }
  input:focus-visible { outline: none; }
  input:focus-visible::-webkit-slider-thumb { box-shadow: var(--glow); }
  .out { min-width: 3.2rem; text-align: right; color: var(--amber); }
</style>
