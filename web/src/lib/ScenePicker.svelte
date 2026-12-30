<script>
  // Choose scenes for a playlist: thumbnails, several at once, in the order they were clicked.
  import { Check } from '@lucide/svelte'
  import { t } from './i18n.js'
  import Modal from './ui/Modal.svelte'
  import Thumb from './ui/Thumb.svelte'
  import { focus, SYSTEM_SCENES } from './util.js'

  /** scenes: id -> scene; used: ids already in the playlist; onadd: gets the chosen ids */
  let { open = $bindable(false), scenes, used = [], stamp, onadd } = $props()
  let query = $state('')
  let picked = $state([])
  $effect(() => { if (open) { query = ''; picked = [] } })

  // the built-in screens show up by themselves; they stay available in the menu of an entry
  const own = $derived(Object.entries(scenes).filter(([id]) => !SYSTEM_SCENES.includes(id)))
  const shown = $derived(own.filter(([id, s]) => `${s.name ?? ''} ${id}`.toLowerCase().includes(query.trim().toLowerCase())))
  const toggle = (id) => (picked = picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id])

  function add() {
    open = false
    onadd(picked)
  }
</script>

<Modal bind:open title={t('Add scenes')} width="52rem">
  {#if own.length}
    <div class="find">
      <input class="input" type="search" bind:value={query} placeholder={t('Search…')} aria-label={t('Search…')} {@attach focus} />
    </div>
    <div class="grid">
      {#each shown as [id, scene] (id)}
        {const n = $derived(picked.indexOf(id) + 1)}
        <button type="button" class={['pick', { on: n }]} aria-pressed={n > 0} onclick={() => toggle(id)}>
          <Thumb src={`/api/scenes/${encodeURIComponent(id)}/thumb.png?v=${stamp}`} />
          <span class="name">{scene.name || id}</span>
          {#if used.includes(id)}<small><Check size={12} /> {t('in the playlist')}</small>{/if}
          {#if n}<span class="n mono">{n}</span>{/if}
        </button>
      {:else}
        <p class="muted">{t('No matches')}</p>
      {/each}
    </div>
  {:else}
    <p class="muted">{t('No scenes yet')}. <a href="#/scenes">{t('New scene')}</a></p>
  {/if}
  {#snippet footer()}
    <button class="btn ghost" onclick={() => (open = false)}>{t('Cancel')}</button>
    <button class="btn primary" disabled={!picked.length} onclick={add}>{picked.length ? t('Add {n}', { n: picked.length }) : t('Add')}</button>
  {/snippet}
</Modal>

<style>
  /* stays at the top while the scenes scroll (-1.1rem = the modal's padding) */
  .find { position: sticky; top: -1.1rem; z-index: 3; padding: 0.5rem 0; margin-bottom: 0.4rem; background: var(--panel); }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(8.5rem, 1fr)); gap: 0.7rem; }
  .pick {
    position: relative; display: grid; align-content: start; gap: 0.35rem; min-width: 0; padding: 0.5rem; cursor: pointer; text-align: left;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text-2);
    font: 500 0.86rem var(--font-display);
  }
  .pick:hover { border-color: var(--line-2); color: var(--text); }
  .pick:focus-visible { outline: 2px solid var(--amber); outline-offset: 2px; }
  .pick.on { border-color: var(--amber); color: var(--amber); box-shadow: var(--glow); }
  .name { overflow-wrap: anywhere; }
  small { display: flex; align-items: center; gap: 0.25rem; color: var(--muted); font: 400 0.75rem var(--font-body); }
  .n {
    position: absolute; top: 0.3rem; right: 0.3rem; z-index: 1; min-width: 1.5rem; padding: 0.15rem 0.3rem; border-radius: 999px;
    background: var(--amber); color: #17120a; font-size: 0.75rem; text-align: center;
  }
</style>
