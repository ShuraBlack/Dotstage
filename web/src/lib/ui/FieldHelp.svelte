<script>
  // The (?) behind a field label: a tooltip with the mouse, a tap or Enter opens it as a panel.
  import { CircleHelp } from '@lucide/svelte'
  import { t } from '../i18n.js'
  import Popover from './Popover.svelte'

  let { label, text } = $props()
  let open = $state(false)
</script>

<Popover bind:open width="min(18rem, calc(100vw - 1rem))">
  {#snippet trigger()}
    <button type="button" title={text} aria-label="{t('Help')}: {label}" aria-expanded={open} onclick={() => (open = !open)}>
      <CircleHelp size={13} />
    </button>
  {/snippet}
  <p role="status">{text}</p>
</Popover>

<style>
  /* the margin takes the bigger tap area out of the layout again */
  button { display: flex; padding: 0.4rem; margin: -0.4rem; background: none; border: 0; border-radius: 50%; color: var(--muted); cursor: help; }
  button:focus-visible { outline: 1px solid var(--amber); outline-offset: -3px; box-shadow: none; } /* inside: the label is right next to it */
  button:hover, button[aria-expanded='true'] { color: var(--amber); }
  p { margin: 0; padding: 0.4rem 0.5rem; color: var(--text-2); font-size: 0.85rem; line-height: 1.45; overflow-wrap: anywhere; }
</style>
