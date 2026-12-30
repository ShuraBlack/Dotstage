<script>
  import { X } from '@lucide/svelte'
  import { t } from '../i18n.js'
  import { layer } from '../layers.js'
  import { fade, scale } from 'svelte/transition'

  let { open = $bindable(false), title = '', width = '34rem', mayClose, onclose, children, footer } = $props() // mayClose: async, false keeps it open

  async function close() {
    if (mayClose && !(await mayClose())) return
    open = false
    onclose?.()
  }
  $effect(() => { if (open) return layer(close) })
</script>

{#if open}
  <div class="backdrop" transition:fade={{ duration: 120 }} onpointerdown={(e) => e.target === e.currentTarget && close()} role="presentation">
    <div class="modal panel" style:max-width={width} transition:scale={{ start: 0.97, duration: 160 }} role="dialog" aria-modal="true" aria-label={title}>
      <div class="panel-head">
        <span class="label">{title}</span>
        <span class="spacer"></span>
        <button type="button" class="btn icon sm ghost" onclick={close} aria-label={t('Close')}><X size={16} /></button>
      </div>
      <div class="body">{@render children()}</div>
      {#if footer}<div class="foot">{@render footer()}</div>{/if}
    </div>
  </div>
{/if}

<style>
  .backdrop {
    position: fixed; inset: 0; z-index: 50; display: grid; place-items: center; padding: 1rem;
    background: rgba(4, 5, 6, 0.72); backdrop-filter: blur(3px);
  }
  .modal { width: 100%; max-height: calc(100vh - 2rem); display: flex; flex-direction: column; }
  .body { padding: 1.1rem; overflow: auto; }
  .foot { display: flex; justify-content: flex-end; gap: 0.5rem; padding: 0.8rem 1.1rem; border-top: 1px solid var(--line); }
</style>
