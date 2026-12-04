<script>
  // Editor for dict[str, str] fields (HTTP headers, JSON field paths).
  import { Plus, X } from '@lucide/svelte'
  import { t } from '../i18n.js'

  let { value = $bindable({}), keyPlaceholder = 'Name', valuePlaceholder = t('Value'), onchange } = $props()
  let rows = $state(Object.entries(value ?? {}))

  function commit() {
    value = Object.fromEntries(rows.filter(([k]) => k.trim()))
    onchange?.(value)
  }
</script>

<div class="kv">
  {#each rows as row, i}
    <div class="row">
      <input class="input mono" placeholder={keyPlaceholder} bind:value={row[0]} onchange={commit} />
      <input class="input mono" placeholder={valuePlaceholder} bind:value={row[1]} onchange={commit} />
      <button type="button" class="btn icon sm ghost" onclick={() => { rows.splice(i, 1); commit() }} aria-label={t('Remove')}><X size={14} /></button>
    </div>
  {/each}
  <button type="button" class="btn sm ghost add" onclick={() => rows.push(['', ''])}><Plus size={14} /> {t('Entry')}</button>
</div>

<style>
  .kv { display: grid; gap: 0.35rem; width: 100%; }
  .row { display: grid; grid-template-columns: 1fr 1.4fr auto; gap: 0.35rem; align-items: center; }
  .add { justify-self: start; }
</style>
