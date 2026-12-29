<script>
  // State of a page that saves by itself: saved, saving, or why it could not.
  import { t } from '../i18n.js'

  /** problem: the input is not valid yet; error: the server refused it; busy: a change is on its way */
  let { problem = '', error = '', busy = false } = $props()
  const why = $derived(problem || error)
</script>

<span class={{ warn: problem, err: error && !problem }} role="status" title={why || null}>
  {#if why}{t('Not saved')}: {why}{:else if busy}{t('Saving…')}{:else}✓ {t('Saved')}{/if}
</span>

<style>
  span {
    min-width: 7rem; max-width: 16rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    color: var(--muted); font-size: 0.82rem; text-align: right;
  }
  .warn { color: var(--amber); }
  .err { color: var(--red); }
</style>
