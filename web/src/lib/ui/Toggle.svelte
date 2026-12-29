<script>
  let { checked = $bindable(false), onchange, disabled = false, label = '' } = $props()
</script>

<button
  type="button" role="switch" aria-checked={checked} aria-label={label} class={['toggle', { on: checked }]} {disabled}
  onclick={() => { checked = !checked; onchange?.(checked) }}
>
  <span class="knob"></span>
</button>

<style>
  .toggle {
    position: relative; width: 2.6rem; height: 1.4rem; flex: none; padding: 0; cursor: pointer;
    background: var(--inset); border: 1px solid var(--line-2); border-radius: 999px;
    box-shadow: inset 0 2px 5px rgba(0, 0, 0, 0.5); transition: background 0.2s, border-color 0.2s;
  }
  .toggle:focus-visible { outline: none; box-shadow: var(--glow); }
  .knob {
    position: absolute; top: 2px; left: 2px; width: calc(1.4rem - 6px); height: calc(1.4rem - 6px);
    border-radius: 50%; background: #5a6069;
    transition: transform 0.2s cubic-bezier(0.3, 1.4, 0.5, 1), background 0.2s;
  }
  .on { background: rgba(255, 178, 36, 0.18); border-color: rgba(255, 178, 36, 0.55); }
  .on .knob { transform: translateX(1.2rem); background: var(--amber); box-shadow: 0 0 10px var(--amber); }
  .toggle:disabled { opacity: 0.4; cursor: default; }
</style>
