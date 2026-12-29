<script>
  // Mods page, collapsed: what the mods take on the SD card (bars, biggest first).
  import { ChevronRight, HardDrive } from '@lucide/svelte'
  import { api } from './api.js'
  import { fmtBytes } from './bytes.js'
  import { t } from './i18n.js'
  import { modMeta } from './meta.js'

  let storage = $state(null)
  $effect(() => { api('/system/storage').then((r) => (storage = r)) })

  const TOP = 6
  const rows = $derived.by(() => {
    if (!storage) return []
    const top = storage.mods.slice(0, TOP).map((m) => ({ label: modMeta(m.name).label || m.name, bytes: m.bytes }))
    const rest = storage.mods.slice(TOP)
    if (rest.length) top.push({ label: t('{n} more', { n: rest.length }), bytes: rest.reduce((a, m) => a + m.bytes, 0), rest: true })
    return top
  })
  const modsTotal = $derived(storage ? storage.mods.reduce((a, m) => a + m.bytes, 0) : 0)
  const maxRow = $derived(Math.max(1, ...rows.map((r) => r.bytes)))
</script>

<details class="panel fold">
  <summary>
    <HardDrive size={17} /><span class="label">{t('Storage')}</span><span class="spacer"></span>
    {#if storage}<span class="mono">{fmtBytes(modsTotal)}</span><span class="muted">{t('on the SD card')}</span>{/if}
    <ChevronRight size={16} class="chev" />
  </summary>
  <ul>
    {#each rows as r (r.label)}
      <li>
        <span class={['name', { muted: r.rest }]}>{r.label}</span>
        <span class="track"><span class={['fill', { rest: r.rest }]} style:width={`max(2px, ${(100 * r.bytes) / maxRow}%)`}></span></span>
        <span class="mono val">{fmtBytes(r.bytes)}</span>
      </li>
    {/each}
  </ul>
</details>

<style>
  .panel { margin-bottom: 1rem; }
  summary .mono { white-space: nowrap; }
  ul { margin: 0; padding: 0 1.1rem 1rem; list-style: none; display: grid; gap: 0.35rem; }
  li { display: grid; grid-template-columns: minmax(5rem, 9rem) 1fr 4.2rem; align-items: center; gap: 0.6rem; font-size: 0.84rem; }
  .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-2); }
  .track { display: block; height: 8px; }
  .fill { display: block; height: 100%; border-radius: 0 4px 4px 0; background: #9085e9; }
  .fill.rest { background: #5b616b; }
  .val { text-align: right; color: var(--muted); font-size: 0.76rem; }
</style>
