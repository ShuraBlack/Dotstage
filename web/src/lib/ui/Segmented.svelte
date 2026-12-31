<script>
  // options: [{ value, label?, icon?, title? }]
  let { value = $bindable(), options = [], onchange, size = 'md', label = null } = $props()
</script>

<div class="seg {size}" role="radiogroup" aria-label={label}>
  {#each options as o (String(o.value))}
    <button
      type="button" role="radio" aria-checked={o.value === value} class={{ on: o.value === value }} title={o.title ?? ''}
      onclick={() => { value = o.value; onchange?.(o.value) }}
    >
      {#if o.icon}<o.icon size={14} />{/if}{#if o.label}<span>{o.label}</span>{/if}
    </button>
  {/each}
</div>

<style>
  .seg {
    display: inline-flex; padding: 2px; gap: 2px; max-width: 100%; overflow-x: auto;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm);
    box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.35);
  }
  button {
    display: inline-flex; align-items: center; gap: 0.35rem; height: calc(2.25rem - 6px); padding: 0 0.7rem;
    font: 600 0.72rem var(--font-display); letter-spacing: 0.06em; text-transform: uppercase;
    color: var(--muted); background: transparent; border: 0; border-radius: 4px; cursor: pointer; white-space: nowrap;
  }
  button:hover { color: var(--text); }
  button.on {
    background: var(--panel-3); color: var(--amber);
    box-shadow: 0 1px 0 rgba(255, 255, 255, 0.05) inset, 0 2px 6px rgba(0, 0, 0, 0.4);
  }
  .sm button { height: 1.55rem; padding: 0 0.5rem; }
</style>
