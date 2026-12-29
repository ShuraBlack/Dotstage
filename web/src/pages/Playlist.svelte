<script>
  import { tick } from 'svelte'
  import { ChevronDown, ChevronUp, Clock, Download, Funnel, GripVertical, Pencil, Play, SquarePen, Plus, Timer, Trash, Upload, X } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { attempt, confirmDialog, guardLeave, notify, promptDialog, session } from '../lib/state.svelte.js'
  import { downloadJson, OPS, slug } from '../lib/util.js'
  import NumberInput from '../lib/ui/NumberInput.svelte'
  import Select from '../lib/ui/Select.svelte'
  import Thumb from '../lib/ui/Thumb.svelte'
  import TimeWindow from '../lib/ui/TimeWindow.svelte'

  let items = $state([])
  let windows = $state([]) // time windows in which this playlist plays by itself
  let name = $state('')
  let lists = $state([]) // [{ id, name, count }]
  let active = $state('')
  let editId = $state('') // the playlist shown here; the active one plays
  let importer = $state()
  let scenes = $state({})
  let dataKeys = $state([])
  let saved = $state('')
  let dragIndex = $state(null)
  let overIndex = $state(null)
  let armed = $state(null) // row whose grip is pressed: only then is it draggable, so inputs stay selectable
  const stamp = Date.now()

  async function loadLists() {
    const r = await api('/playlists')
    lists = r.playlists
    active = r.active
  }
  async function open(id) {
    const p = await api(`/playlists/${encodeURIComponent(id)}`)
    closeUndo()
    editId = id
    name = p.name || id
    items = p.items
    windows = p.windows
    saved = JSON.stringify({ items, windows })
  }
  $effect(() => {
    ;(async () => {
      scenes = await api('/scenes')
      await loadLists()
      await open(active)
      dataKeys = Object.keys(await api('/data')).sort()
    })()
  })

  async function keepChanges() { // saves what is pending; asks only if that is not possible
    if (dirty && !incomplete) await save()
    return !dirty || confirmDialog({
      title: t('Discard changes?'), text: t('Some changes to this playlist could not be saved.'), confirm: t('Discard'), danger: true,
    })
  }
  let pickKey = $state(0)
  async function choose(id) {
    if (id === editId) return
    if (await keepChanges()) await open(id)
    else pickKey++ // cancelled: show the current one again
  }
  const slugOf = (s) => slug(s).slice(0, 50) || 'playlist' // room for the "-2" of a taken id
  async function create() {
    if (!(await keepChanges())) return
    const title = await promptDialog({ title: t('New playlist'), text: t('Name'), value: '', confirm: t('Create') })
    if (!title?.trim()) return
    let id = slugOf(title)
    for (let n = 2; lists.some((l) => l.id === id); n++) id = `${slugOf(title)}-${n}`
    if (await attempt(() => api(`/playlists/${id}`, { method: 'PUT', body: { name: title.trim(), items: [] } }))) {
      await loadLists()
      await open(id)
    }
  }
  async function rename() {
    const title = await promptDialog({ title: t('Rename playlist'), text: t('Name'), value: name, confirm: t('Save') })
    if (!title?.trim()) return
    const body = { name: title.trim(), ...JSON.parse(saved) } // only the name; unsaved entries stay unsaved
    if (await attempt(() => api(`/playlists/${editId}`, { method: 'PUT', body }), t('Saved'))) {
      name = body.name
      await loadLists()
    }
  }
  async function remove() {
    if (!(await confirmDialog({ title: t('Delete playlist?'), text: t('"{name}" will be deleted. Its scenes stay.', { name }), confirm: t('Delete'), danger: true }))) return
    if (await attempt(() => api(`/playlists/${editId}`, { method: 'DELETE' }), t('Deleted'))) {
      await loadLists()
      await open(active)
    }
  }
  async function activate() {
    if (dirty && !(await save())) return notify(incomplete ? t('A condition needs a data key') : saveError, true)
    if (await attempt(() => api(`/playlists/${editId}/activate`, { method: 'POST' }), t('Now playing: {name}', { name }))) {
      await loadLists()
      session.status = await api('/status')
    }
  }
  async function exportList() {
    const data = await attempt(() => api(`/playlists/${editId}/export`))
    if (!data) return
    downloadJson(`${slugOf(name)}.dotstage-playlist.json`, data)
  }
  async function importList(file) {
    if (!file || !(await keepChanges())) return
    let data
    try {
      data = JSON.parse(await file.text())
    } catch {
      return notify(t('Not a playlist file'), true)
    }
    const r = await attempt(() => api('/playlists/import', { method: 'POST', body: data }))
    if (!r) return
    notify(t('Imported; {n} new scenes', { n: r.added_scenes.length }))
    scenes = await api('/scenes')
    await loadLists()
    await open(r.id)
  }
  const MODES = [
    { value: null, label: t('Only if') }, { value: 'once', label: t('Jump in when') }, { value: 'while', label: t('Only this while') },
  ]

  const snap = $derived(JSON.stringify({ items, windows }))
  const dirty = $derived(snap !== saved)
  const incomplete = $derived(items.some((it) => it.when && [it.when, ...(it.also ?? [])].some((c) => !c.key?.trim()))) // the server needs a key
  const MATCH = [{ value: 'all', label: t('and') }, { value: 'any', label: t('or') }]
  function addCondition(it) {
    const c = { key: '', op: 'set', value: '' }
    if (it.when) return (it.also = [...(it.also ?? []), c])
    it.when = c
    it.trigger = null
  }
  function removeCondition(it, n) { // 0 = the first one; the next moves up
    const rest = [it.when, ...(it.also ?? [])].filter((_, i) => i !== n)
    it.when = rest[0] ?? null
    it.also = rest.slice(1)
    if (!it.when) it.trigger = null
    if (!it.also.length) it.match = 'all'
  }
  $effect(() => { if (session.status?.playlist_id) active = session.status.playlist_id }) // the schedule switches too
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

  async function move(i, by) {
    const [it] = items.splice(i, 1)
    items.splice(i + by, 0, it)
    await tick() // the row is new: keep the focus on its button, at the end of the list on the other one
    const row = document.getElementById(`entry-${i + by}`)
    ;(row?.querySelector(`[data-move="${by}"]:enabled`) ?? row?.querySelector('[data-move]:enabled'))?.focus()
  }

  let undos = [] // closes the open "removed" messages: they only fit the playlist shown
  const closeUndo = () => { undos.forEach((close) => close()); undos = [] }
  function removeItem(i) {
    const [it] = items.splice(i, 1)
    undos.push(notify(t('"{name}" removed', { name: scenes[it.scene]?.name || it.scene }), false, {
      label: t('Undo'), run: () => items.splice(i, 0, it),
    }))
  }

  // every change is saved by itself, a moment after the last one
  let saveTimer
  let saving = $state(false)
  let saveError = $state('')
  async function save() {
    clearTimeout(saveTimer)
    if (incomplete) return false // also when a condition was added while the timer ran
    const id = editId
    const content = $state.snapshot({ items, windows })
    const body = { name, ...content }
    const sent = JSON.stringify(content)
    saving = true
    try {
      await api(`/playlists/${id}`, { method: 'PUT', body })
      if (id === editId) saved = sent
      saveError = ''
      loadLists() // entry counts in the picker
      return true
    } catch (e) {
      saveError = e.message
      return false
    } finally {
      saving = false
    }
  }
  $effect(() => {
    if (!editId || snap === saved || incomplete) return
    clearTimeout(saveTimer)
    saveTimer = setTimeout(save, 600)
  })
  $effect(() => () => { closeUndo(); if (dirty && !incomplete) save() }) // leaving the page: save what is still pending
  guardLeave(() => dirty && (incomplete || saveError)) // only what cannot be saved
  async function openScene(id) {
    if (!scenes[id]) return
    if (dirty && !incomplete) await save()
    location.hash = `#/scenes/${encodeURIComponent(id)}`
  }
  const isLive = (it) => editId === active && session.status?.current === it.scene
  const fmtTime = (s) => (s >= 60 ? `${Math.floor(s / 60)} min ${Math.round(s % 60)} s` : `${Math.round(s)} s`)
</script>

<svelte:window onpointerup={() => (armed = null)} />

{#snippet condition(item, c, n)}
  <input class={['input mono key', { missing: !c.key?.trim() }]} list="data-keys" placeholder="spotify.is_playing" bind:value={c.key} />
  <div class="op"><Select bind:value={c.op} options={OPS} /></div>
  {#if !['set', 'unset'].includes(c.op)}
    <input class="input mono val" placeholder={t('Value')} bind:value={c.value} />
  {/if}
  <button class="btn icon ghost sm" title={t('Remove condition')} onclick={() => removeCondition(item, n)}><X size={14} /></button>
{/snippet}

<div class="page">
  <div class="page-head">
    <div class="grow">
      <h1>Playlist <HelpButton doc="using/web-interface.md#playlist" /></h1>
      <p>{t('Order and duration of the scenes. Drag the handle to reorder.')}</p>
    </div>
    <span class="chip"><Timer size={12} /> {t('Cycle {time}', { time: fmtTime(items.length ? total : effective.reduce((s, it) => s + durationOf(it), 0)) })}</span>
    <button class="btn" onclick={() => items.push({ scene: Object.keys(scenes)[0] ?? '', duration: null })}><Plus size={15} /> {t('Scene')}</button>
    <span class={['saveinfo', { warn: incomplete, err: saveError && !incomplete }]} role="status"
      title={incomplete ? t('A condition needs a data key') : saveError || null}>
      {#if incomplete}{t('Not saved')}: {t('A condition needs a data key')}
      {:else if saveError}{t('Not saved')}: {saveError}
      {:else if dirty || saving}{t('Saving…')}
      {:else}✓ {t('Saved')}{/if}
    </span>
  </div>

  <div class="lists">
    <div class="pick">{#key pickKey}<Select value={editId} onchange={choose}
      options={lists.map((l) => ({ value: l.id, label: l.name, hint: l.id === active ? t('playing') : `${l.count}`, icon: l.timed ? Clock : undefined }))} />{/key}</div>
    {#if editId === active}
      <span class="chip green"><span class="led-dot on pulse"></span> {t('playing')}</span>
    {:else if editId}
      <button class="btn sm primary" onclick={activate}><Play size={14} /> {t('Play this one')}</button>
    {/if}
    <span class="spacer"></span>
    <button class="btn icon sm ghost" title={t('New playlist')} onclick={create}><Plus size={15} /></button>
    <button class="btn icon sm ghost" title={t('Rename')} onclick={rename}><Pencil size={15} /></button>
    <button class="btn icon sm ghost" title={t('Export (with its scenes)')} onclick={exportList}><Download size={15} /></button>
    <button class="btn icon sm ghost" title={t('Import')} onclick={() => importer.click()}><Upload size={15} /></button>
    <button class="btn icon sm ghost" title={editId === active ? t('The playing list cannot be deleted') : t('Delete')}
      disabled={editId === active} onclick={remove}><Trash size={15} /></button>
    <input bind:this={importer} type="file" accept=".json,application/json" hidden
      onchange={(e) => { importList(e.target.files[0]); e.target.value = '' }} />
  </div>

  {#if editId}
    <div class="auto panel">
      <span class="label">{t('Plays by itself')}</span>
      <div class="wins">
        {#each windows as _, i (i)}
          <div class="win">
            <TimeWindow bind:value={windows[i]}>
              <button class="btn icon ghost sm" title={t('Remove time window')} onclick={() => windows.splice(i, 1)}><X size={14} /></button>
            </TimeWindow>
          </div>
        {:else}
          <span class="muted">{t('Never. Without a time window it plays when you choose it, and whenever no other playlist has its time.')}</span>
        {/each}
        {#if windows.length && session.status?.schedule_on === false}<span class="warn">{t('The schedule is switched off (brightness menu at the top).')}</span>{/if}
      </div>
      <button class="btn sm" onclick={() => windows.push({ start: '20:00', end: '23:00', days: [] })}><Plus size={13} /> {t('Time window')}</button>
    </div>
  {/if}

  {#if !items.length}
    <div class="banner">
      <span class="grow">{t('The playlist is empty: all scenes play one after another with their own duration. Add scenes to set the order and selection.')}</span>
    </div>
  {/if}

  {#if items.length > 1 && total}
    <div class="cycle" aria-hidden="true">
      {#each items as item, i (i + item.scene)}
        <button class={['seg', { live: isLive(item), cond: item.window || item.when }]} style:flex-grow={durationOf(item)}
          title={`${String(i + 1).padStart(2, '0')} · ${scenes[item.scene]?.name || item.scene} · ${durationOf(item)} s`}
          tabindex="-1" onclick={() => document.getElementById(`entry-${i}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })}
        >{String(i + 1).padStart(2, '0')}</button>
      {/each}
    </div>
  {/if}

  <div class="list stagger">
    {#each items as item, i (i + item.scene)}
      <div
        id={`entry-${i}`} class={['item panel', { live: isLive(item), over: overIndex === i, dragging: dragIndex === i }]}
        draggable={armed === i} role="listitem"
        ondragstart={() => (dragIndex = i)} ondragend={() => (dragIndex = overIndex = armed = null)}
        ondragover={(e) => { e.preventDefault(); overIndex = i }} ondrop={() => drop(i)}
      >
        <div class="order">
          <button class="btn icon sm ghost" data-move="-1" title={t('Move up')} disabled={i === 0} onclick={() => move(i, -1)}><ChevronUp size={15} /></button>
          <!-- svelte-ignore a11y_no_static_element_interactions (only arms mouse/touch dragging; the buttons do the same) -->
          <span class="grip" title={t('Drag to reorder')} onpointerdown={() => (armed = i)}><GripVertical size={18} /></span>
          <button class="btn icon sm ghost" data-move="1" title={t('Move down')} disabled={i === items.length - 1} onclick={() => move(i, 1)}><ChevronDown size={15} /></button>
        </div>
        <span class="pos mono" title={isLive(item) ? t('On the matrix now') : null}>{String(i + 1).padStart(2, '0')}</span>
        <button class="thumb" title={t('Open in the editor')} disabled={!scenes[item.scene]} onclick={() => openScene(item.scene)}>
          <Thumb src={item.scene ? `/api/scenes/${encodeURIComponent(item.scene)}/thumb.png?v=${stamp}` : ''} />
        </button>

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
              <TimeWindow bind:value={item.window}>
                <button class="btn icon ghost sm" title={t('Remove time window')} onclick={() => (item.window = null)}><X size={14} /></button>
              </TimeWindow>
            </div>
          {/if}
          {#if item.when}
            <div class="rule">
              <div class="mode" title={t('Only if: skipped otherwise. Jump in when: shown at once when it becomes true. Only this while: plays alone as long as it holds.')}>
                <Select bind:value={item.trigger} options={MODES} />
              </div>
              {@render condition(item, item.when, 0)}
            </div>
            {#each item.also ?? [] as c, n (n)}
              <div class="rule more">
                <div class="mode">
                  {#if n === 0}<Select bind:value={item.match} options={MATCH} />
                  {:else}<span class="muted">{item.match === 'any' ? t('or') : t('and')}</span>{/if}
                </div>
                {@render condition(item, c, n + 1)}
              </div>
            {/each}
          {/if}
        </div>

        <div class="actions">
          <button class="btn icon ghost" title={t('Open in the editor')} disabled={!scenes[item.scene]}
            onclick={() => openScene(item.scene)}><SquarePen size={15} /></button>
          <button class={['btn icon ghost', { on: item.window }]} title={t('Time window')} disabled={!!item.window}
            onclick={() => (item.window = { start: '06:00', end: '09:00', days: [] })}><Clock size={15} /></button>
          <button class={['btn icon ghost', { on: item.when }]} title={item.when ? t('Another condition') : t('Condition')}
            onclick={() => addCondition(item)}><Funnel size={15} /></button>
          <button class="btn icon ghost" title={t('Remove')} onclick={() => removeItem(i)}><Trash size={15} /></button>
        </div>
      </div>
    {/each}
  </div>
  <datalist id="data-keys">{#each dataKeys as k (k)}<option value={k}></option>{/each}</datalist>
</div>

<style>
  .list { display: grid; gap: 0.6rem; }
  .saveinfo {
    min-width: 7rem; max-width: 16rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    color: var(--muted); font-size: 0.82rem; text-align: right;
  }
  .key.missing { border-color: var(--amber); }
  .saveinfo.warn { color: var(--amber); }
  .saveinfo.err { color: var(--red); }
  .lists { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 1rem; }
  .lists .pick { width: 16rem; max-width: 100%; }
  .lists .chip { display: inline-flex; align-items: center; gap: 0.35rem; }
  .spacer { flex: 1; }
  .item {
    display: grid; grid-template-columns: auto auto 5rem minmax(0, 1fr) auto;
    grid-template-areas: 'grip pos thumb body actions'; align-items: center; gap: 0.8rem;
    padding: 0.45rem 0.7rem; transition: border-color 0.15s, opacity 0.15s;
  }
  .item.live { border-color: rgba(62, 229, 142, 0.35); }
  .item.live .pos { color: var(--green); }
  .thumb { padding: 0; border: 1px solid transparent; border-radius: 4px; background: none; cursor: pointer; transition: border-color 0.15s, transform 0.15s; }
  .thumb:hover:not(:disabled) { border-color: var(--amber); transform: translateY(-1px); }
  .thumb:disabled { cursor: default; }
  .cycle { display: flex; gap: 2px; height: 1.4rem; margin-bottom: 0.9rem; border-radius: var(--radius-sm); overflow: hidden; }
  .seg {
    flex: 1 1 0; min-width: 1.4rem; padding: 0 0.3rem; border: 0; cursor: pointer; overflow: hidden;
    background: var(--inset); color: var(--muted); font: 500 0.66rem var(--font-mono); text-align: left;
  }
  .seg:hover { background: var(--line-2); color: var(--text); }
  .seg.cond { background: repeating-linear-gradient(135deg, var(--inset) 0 6px, var(--panel) 6px 12px); }
  .seg.live { background: rgba(62, 229, 142, 0.25); color: var(--green); }
  .item.over { border-color: var(--amber); box-shadow: var(--glow); }
  .item.dragging { opacity: 0.4; }
  .order { grid-area: grip; display: grid; justify-items: center; }
  .grip { color: var(--muted); cursor: grab; display: grid; touch-action: none; }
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
  .rule.more { padding-top: 0; border-top: 0; }
  .auto { display: flex; align-items: flex-start; gap: 0.8rem; flex-wrap: wrap; padding: 0.7rem 0.9rem; margin-bottom: 1rem; }
  .auto > .label { line-height: 2rem; }
  .wins { flex: 1 1 20rem; min-width: 0; display: grid; gap: 0.5rem; font-size: 0.86rem; line-height: 2rem; }
  .win + .win { padding-top: 0.5rem; border-top: 1px dashed var(--line); }
  .wins .warn { color: var(--amber); }
  .rule .key { flex: 1 1 12rem; min-width: 0; }
  .rule .op { width: 9.5rem; }
  .rule .mode { width: 11.5rem; }
  .rule .val { width: 8rem; }
  .on { color: var(--amber); }
  .actions .btn:disabled { opacity: 1; cursor: default; }
  @media (max-width: 760px) {
    .item {
      grid-template-columns: auto 4.5rem minmax(0, 1fr) auto;
      grid-template-areas: 'grip thumb . actions' 'body body body body'; gap: 0.6rem;
    }
    .pos { display: none; }
    .rule > .label { min-width: 0; width: 100%; }
  }
</style>
