<script>
  // Data condition for an element ({ key, op, value }), like the playlist's: null = always drawn.
  import { X } from '@lucide/svelte'
  import { api } from '../api.js'
  import { t } from '../i18n.js'
  import Select from './Select.svelte'

  let { value, onchange } = $props()
  let keys = $state([])
  const id = `cond-keys-${Math.random().toString(36).slice(2)}`

  $effect(() => {
    if (value && !keys.length) api('/data').then((d) => (keys = Object.keys(d).sort()))
  })
  const OPS = [
    { value: 'set', label: t('is set') }, { value: 'unset', label: t('is not set') },
    { value: '==', label: '=' }, { value: '!=', label: '≠' }, { value: '>', label: '>' }, { value: '<', label: '<' },
  ]
  const set = (patch) => onchange?.({ ...value, ...patch })
</script>

{#if value}
  <div class="cond">
    <input class="input mono key" list={id} placeholder="spotify.is_playing" value={value.key}
      oninput={(e) => set({ key: e.target.value })} />
    <div class="op"><Select value={value.op} options={OPS} onchange={(op) => set({ op })} /></div>
    {#if !['set', 'unset'].includes(value.op)}
      <input class="input mono val" placeholder={t('Value')} value={value.value} oninput={(e) => set({ value: e.target.value })} />
    {/if}
    <button type="button" class="btn icon ghost sm" title={t('Remove condition')} onclick={() => onchange?.(null)}><X size={14} /></button>
    <datalist {id}>{#each keys as k (k)}<option value={k}></option>{/each}</datalist>
  </div>
{:else}
  <button type="button" class="btn sm ghost add" onclick={() => set({ key: '', op: 'set', value: '' })}>{t('+ Condition')}</button>
{/if}

<style>
  .cond { display: flex; flex-wrap: wrap; gap: 0.35rem; align-items: center; }
  .key { flex: 1 1 100%; min-width: 0; }
  .op { flex: 0 1 9rem; }
  .val { flex: 1 1 5rem; min-width: 0; }
  .add { justify-self: start; }
</style>
