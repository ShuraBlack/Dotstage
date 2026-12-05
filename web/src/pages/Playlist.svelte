<script>
  import { Clock, Funnel, GripVertical, Plus, Save, Timer, Trash, X } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import { attempt } from '../lib/state.svelte.js'
  import NumberInput from '../lib/ui/NumberInput.svelte'
  import Select from '../lib/ui/Select.svelte'
  import Thumb from '../lib/ui/Thumb.svelte'
  import TimeWindow from '../lib/ui/TimeWindow.svelte'

  let items = $state([])
  let scenes = $state({})
  let dataKeys = $state([])
  let saved = $state('')
  let dragIndex = $state(null)
  let overIndex = $state(null)
  let armed = $state(null) // row whose grip is pressed: only then is it draggable, so inputs stay selectable
  const stamp = Date.now()

  $effect(() => {
    ;(async () => {
      scenes = await api('/scenes')
      items = (await api('/playlist')).items
      saved = JSON.stringify(items)
      dataKeys = Object.keys(await api('/data')).sort()
    })()
  })
  const MODES = [
    { value: null, label: t('Only if') }, { value: 'once', label: t('Jump in when') }, { value: 'while', label: t('Only this while') },
  ]
  const OPS = [
    { value: 'set', label: t('is set') }, { value: 'unset', label: t('is not set') },
    { value: '==', label: '=' }, { value: '!=', label: '≠' }, { value: '>', label: '>' }, { value: '<', label: '<' },
  ]

  const dirty = $derived(JSON.stringify(items) !== saved)
  const sceneOptions = $derived(Object.entries(scenes).map(([id, s]) => ({ value: id, label: s.name || id, hint: id })))
  const durationOf = (it) => it.duration ?? scenes[it.scene]?.duration ?? 0
  const total = $derived(items.reduce((sum, it) => sum + durationOf(it), 0))
  const effective = $derived(items.length ? items : Object.keys(scenes).map((id) => ({ scene: id, duration: null })))

  function drop(i) {
    if (dragIndex === null || dragIndex === i) return
    const [it] = items.splice(dragIndex, 1)
    items.splice(i, 0, it)
    dragIndex = overIndex = null
  }

  async function save() {
    if (await attempt(() => api('/playlist', { method: 'PUT', body: { items: $state.snapshot(items) } }), t('Playlist saved'))) {
      saved = JSON.stringify(items)
    }
  }
  const fmtTime = (s) => (s >= 60 ? `${Math.floor(s / 60)} min ${Math.round(s % 60)} s` : `${Math.round(s)} s`)
</script>

<svelte:window onpointerup={() => (armed = null)} />

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Playlist</h1>
      <p>{t('Order and duration of the scenes. Drag the handle to reorder.')}</p>
    </div>
    <span class="chip"><Timer size={12} /> {t('Cycle {time}', { time: fmtTime(items.length ? total : effective.reduce((s, it) => s + durationOf(it), 0)) })}</span>
    <button class="btn" onclick={() => items.push({ scene: Object.keys(scenes)[0] ?? '', duration: null })}><Plus size={15} /> {t('Scene')}</button>
    <button class="btn primary" disabled={!dirty} onclick={save}><Save size={15} /> {t('Save')}</button>
  </div>

  {#if !items.length}
    <div class="banner">
      <span class="grow">{t('The playlist is empty: all scenes play one after another with their own duration. Add scenes to set the order and selection.')}</span>
    </div>
  {/if}

  <div class="list stagger">
    {#each items as item, i (i + item.scene)}
      <div
        class="item panel" class:over={overIndex === i} class:dragging={dragIndex === i}
        draggable={armed === i} role="listitem"
        ondragstart={() => (dragIndex = i)} ondragend={() => (dragIndex = overIndex = armed = null)}
        ondragover={(e) => { e.preventDefault(); overIndex = i }} ondrop={() => drop(i)}
      >
        <span class="grip" title={t('Drag to reorder')} onpointerdown={() => (armed = i)}><GripVertical size={18} /></span>
        <span class="pos mono">{String(i + 1).padStart(2, '0')}</span>
        <div class="thumb"><Thumb src={item.scene ? `/api/scenes/${encodeURIComponent(item.scene)}/thumb.png?v=${stamp}` : ''} /></div>

        <div class="body">
          <div class="top">
            <div class="scene"><Select bind:value={item.scene} options={sceneOptions} /></div>
            <div class="dur" title={t('Seconds')}>
              <NumberInput bind:value={item.duration} min={1} nullable placeholder={`${scenes[item.scene]?.duration ?? '?'}`} />
              <span class="unit">s</span>
            </div>
          </div>
          {#if item.window}
            <div class="rule">
              <span class="label">{t('Time')}</span>
              <TimeWindow bind:value={item.window} />
              <button class="btn icon ghost sm" title={t('Remove time window')} onclick={() => (item.window = null)}><X size={14} /></button>
            </div>
          {/if}
          {#if item.when}
            <div class="rule">
              <div class="mode" title={t('Only if: skipped otherwise. Jump in when: shown at once when it becomes true. Only this while: plays alone as long as it holds.')}>
                <Select bind:value={item.trigger} options={MODES} />
              </div>
              <input class="input mono key" list="data-keys" placeholder="spotify.is_playing" bind:value={item.when.key} />
              <div class="op"><Select bind:value={item.when.op} options={OPS} /></div>
              {#if !['set', 'unset'].includes(item.when.op)}
                <input class="input mono val" placeholder={t('Value')} bind:value={item.when.value} />
              {/if}
              <button class="btn icon ghost sm" title={t('Remove condition')} onclick={() => { item.when = null; item.trigger = null }}><X size={14} /></button>
            </div>
          {/if}
        </div>

        <div class="actions">
          <button class="btn icon ghost" class:on={item.window} title={t('Time window')} disabled={!!item.window}
            onclick={() => (item.window = { start: '06:00', end: '09:00', days: [] })}><Clock size={15} /></button>
          <button class="btn icon ghost" class:on={item.when} title={t('Condition')} disabled={!!item.when}
            onclick={() => { item.when = { key: '', op: 'set', value: '' }; item.trigger = null }}><Funnel size={15} /></button>
          <button class="btn icon ghost" title={t('Remove')} onclick={() => items.splice(i, 1)}><Trash size={15} /></button>
        </div>
      </div>
    {/each}
  </div>
  <datalist id="data-keys">{#each dataKeys as k (k)}<option value={k}></option>{/each}</datalist>
</div>

<style>
  .list { display: grid; gap: 0.6rem; }
  .item {
    display: grid; grid-template-columns: auto auto 6.5rem minmax(0, 1fr) auto;
    grid-template-areas: 'grip pos thumb body actions'; align-items: center; gap: 0.9rem;
    padding: 0.6rem 0.8rem; transition: border-color 0.15s, opacity 0.15s;
  }
  .item.over { border-color: var(--amber); box-shadow: var(--glow); }
  .item.dragging { opacity: 0.4; }
  .grip { grid-area: grip; color: var(--muted); cursor: grab; display: grid; touch-action: none; }
  .pos { grid-area: pos; color: var(--amber); font-size: 0.85rem; }
  .thumb { grid-area: thumb; }
  .body { grid-area: body; min-width: 0; display: grid; gap: 0.5rem; }
  .actions { grid-area: actions; display: flex; gap: 0.1rem; }
  .top { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; }
  .scene { flex: 1 1 12rem; min-width: 0; }
  .dur { display: flex; align-items: center; gap: 0.35rem; width: 9.5rem; }
  .unit { color: var(--muted); font-size: 0.8rem; }
  .rule {
    display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap;
    padding-top: 0.5rem; border-top: 1px dashed var(--line);
  }
  .rule > .label { min-width: 4.5rem; }
  .rule .key { flex: 1 1 12rem; min-width: 0; }
  .rule .op { width: 9.5rem; }
  .rule .mode { width: 11.5rem; }
  .rule .val { width: 8rem; }
  .on { color: var(--amber); }
  .actions .btn:disabled { opacity: 1; cursor: default; }
  @media (max-width: 760px) {
    .item {
      grid-template-columns: auto 5rem minmax(0, 1fr) auto;
      grid-template-areas: 'grip thumb . actions' 'body body body body'; gap: 0.6rem;
    }
    .pos { display: none; }
    .rule > .label { min-width: 0; width: 100%; }
  }
</style>
