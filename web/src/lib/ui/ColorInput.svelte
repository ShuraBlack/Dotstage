<script>
  // Color swatch + hex field; popover with an LED-friendly palette. Optional colors can be "none".
  import { Ban, Pipette } from '@lucide/svelte'
  import { t } from '../i18n.js'
  import { catalog } from '../state.svelte.js'
  import Popover from './Popover.svelte'

  let { value = $bindable(), nullable = false, label = null, onchange } = $props()
  let open = $state(false)
  let picker = $state()

  // saturated colors look best on LEDs; dark greys are nearly invisible there
  const PALETTE = [
    '#ffffff', '#ffd9a8', '#ffb224', '#ff7a1a', '#ff3b30', '#ff2d78', '#c64dff', '#7a5cff',
    '#2f6bff', '#00a2ff', '#00e5ff', '#00e0a4', '#3ee58e', '#9dff3b', '#ffe94d', '#000000',
  ]

  function set(v) {
    value = v
    onchange?.(v)
  }
  const isHex = (v) => /^#[0-9a-f]{6}$/i.test(v || '')
  const hex6 = (v) =>
    isHex(v) ? v : /^#[0-9a-f]{3}$/i.test(v || '') ? '#' + [...v.slice(1)].map((c) => c + c).join('') : '#000000'
  const isPlaceholder = $derived(typeof value === 'string' && value.includes('{'))
  // global colors ({global.name}) to pick; a picked one shows its color on the swatch
  const globalColors = $derived(Object.entries(catalog.globals ?? {}).filter(([, v]) => /^#[0-9a-f]{3,8}$/i.test(String(v))))
  const shown = $derived(isPlaceholder ? (catalog.globals ?? {})[/^\{global\.([\w-]+)\}$/.exec(value)?.[1]] : value)
</script>

<div class="color">
  <Popover bind:open width="15.5rem">
    {#snippet trigger()}
      <button
        type="button" class={['swatch', { none: !value, ph: isPlaceholder && !shown }]}
        style:--c={shown || 'transparent'}
        onclick={() => (open = !open)} aria-label={[label, t('Choose color')].filter(Boolean).join(': ')}
      ></button>
    {/snippet}
    <div class="grid">
      {#each PALETTE as c}
        <button type="button" class={['cell', { on: value?.toLowerCase() === c }]} style:--c={c} aria-label={c}
          onclick={() => { set(c); open = false }}></button>
      {/each}
    </div>
    {#if globalColors.length}
      <span class="label glabel">{t('Global colors')}</span>
      <div class="grid">
        {#each globalColors as [name, c] (name)}
          <button type="button" class={['cell', { on: value === `{global.${name}}` }]} style:--c={c} title={`{global.${name}}`}
            aria-label={name} onclick={() => { set(`{global.${name}}`); open = false }}></button>
        {/each}
      </div>
    {/if}
    <div class="row">
      <button type="button" class="btn sm ghost" onclick={() => picker.click()}><Pipette size={14} /> {t('Custom')}</button>
      {#if nullable}
        <button type="button" class="btn sm ghost" onclick={() => { set(null); open = false }}><Ban size={14} /> {t('None')}</button>
      {/if}
    </div>
    <input bind:this={picker} type="color" class="hidden" value={hex6(value)} oninput={(e) => set(e.target.value)} />
  </Popover>
  <input
    class="input mono" aria-label={label} value={value ?? ''} placeholder={nullable ? t('none') : '#ffffff'}
    onchange={(e) => set(e.target.value.trim() === '' && nullable ? null : e.target.value.trim())}
  />
</div>

<style>
  .color { display: flex; gap: 0.45rem; width: 100%; }
  .swatch {
    width: 2.25rem; height: 2.25rem; flex: none; cursor: pointer; border-radius: var(--radius-sm);
    border: 1px solid var(--line-2); background: var(--c);
    box-shadow: inset 0 0 0 2px var(--inset), 0 0 12px color-mix(in srgb, var(--c) 40%, transparent);
  }
  .swatch.none, .swatch.ph {
    background: repeating-linear-gradient(45deg, #2a2e35 0 4px, var(--inset) 4px 8px);
  }
  .grid { display: grid; grid-template-columns: repeat(8, 1fr); gap: 0.3rem; padding: 0.2rem; }
  .cell {
    aspect-ratio: 1; border-radius: 50%; cursor: pointer; background: var(--c);
    border: 1px solid rgba(0, 0, 0, 0.6); box-shadow: 0 0 8px color-mix(in srgb, var(--c) 55%, transparent);
  }
  .cell.on { outline: 2px solid var(--text); outline-offset: 1px; }
  .row { display: flex; gap: 0.3rem; margin-top: 0.35rem; }
  .glabel { display: block; margin: 0.5rem 0.2rem 0.25rem; }
  .hidden { position: absolute; width: 0; height: 0; opacity: 0; pointer-events: none; }
</style>
