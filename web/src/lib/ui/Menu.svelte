<script>
  // "⋯" button with rarely used actions. items: [{ label, icon, onclick, disabled?, title? }]
  import { Ellipsis } from '@lucide/svelte'
  import { t } from '../i18n.js'
  import { focus } from '../util.js'
  import Popover from './Popover.svelte'

  let { items } = $props()
  let open = $state(false)
  let button = $state()

  function run(item) {
    open = false
    button.focus() // the menu is gone; a dialog opened by the action takes the focus from here
    item.onclick()
  }
</script>

<Popover bind:open align="right">
  {#snippet trigger()}
    <button bind:this={button} type="button" class="btn icon ghost" title={t('More actions')} aria-label={t('More actions')} aria-expanded={open}
      onclick={() => (open = !open)}><Ellipsis size={17} /></button>
  {/snippet}
  {#each items as item, i (item.label)}
    <button type="button" class="item" disabled={item.disabled} title={item.title} onclick={() => run(item)} {@attach i === 0 && focus}>
      <item.icon size={15} /> {item.label}
    </button>
  {/each}
</Popover>

<style>
  .item {
    display: flex; align-items: center; gap: 0.6rem; width: 100%; padding: 0.5rem 0.7rem; cursor: pointer; text-align: left; white-space: nowrap;
    background: none; border: 0; border-radius: 4px; color: var(--text-2); font: 500 0.88rem var(--font-body);
  }
  .item:hover:enabled, .item:focus-visible { outline: none; background: var(--panel-3); color: var(--text); }
  .item:disabled { opacity: 0.45; cursor: default; }
</style>
