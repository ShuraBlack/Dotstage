<script>
  // Lists live data keys (from services) to insert as {placeholder} into a text field.
  import { Braces } from '@lucide/svelte'
  import { t } from '../i18n.js'
  import { api } from '../api.js'
  import Popover from './Popover.svelte'

  let { oninsert } = $props()
  let open = $state(false)
  let data = $state({})
  let query = $state('')

  $effect(() => {
    if (open) api('/data').then((d) => (data = d))
  })

  const keys = $derived(
    Object.entries(data)
      .filter(([k]) => !k.split('.').pop().startsWith('_'))
      .filter(([k]) => !query || k.toLowerCase().includes(query.toLowerCase())),
  )
  const fmt = (v) => (typeof v === 'number' ? Math.round(v * 100) / 100 : String(v).slice(0, 24))

  function insert(k, v) {
    oninsert(typeof v === 'number' && !Number.isInteger(v) ? `{${k}:.0f}` : `{${k}}`)
    open = false
  }
</script>

<Popover bind:open width="19rem" align="right">
  {#snippet trigger()}
    <button type="button" class="btn icon sm ghost" title={t('Insert placeholder')} onclick={() => (open = !open)}>
      <Braces size={15} />
    </button>
  {/snippet}
  <div class="pop-search"><input class="input search" placeholder={t('Search data…')} bind:value={query} /></div>
  {#each keys as [k, v] (k)}
    <button type="button" class="row" onclick={() => insert(k, v)}>
      <span class="mono key">{k}</span><span class="mono val">{fmt(v)}</span>
    </button>
  {:else}
    <p class="muted empty-hint">{t('No data. Add a data source under Services.')}</p>
  {/each}
</Popover>

<style>
  .search { width: 100%; height: 2rem; }
  .row {
    display: flex; justify-content: space-between; gap: 0.6rem; width: 100%; padding: 0.4rem 0.5rem;
    background: none; border: 0; border-radius: 4px; cursor: pointer; text-align: left;
  }
  .row:hover { background: var(--panel-3); }
  .key { color: var(--amber); }
  .val { color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .empty-hint { font-size: 0.82rem; margin: 0.5rem; }
</style>
