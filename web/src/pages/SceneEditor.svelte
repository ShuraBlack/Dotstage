<script>
  import {
    ArrowLeft, ChevronDown, ChevronUp, Code, Copy, Download, Eye, EyeOff, Funnel, Grid3x3, MonitorPlay, Plus, Radio, Redo2, Save,
    ListIndentDecrease, ListIndentIncrease, SquareDashed, Trash, Undo2, Upload,
  } from '@lucide/svelte'
  import { neededServices, typeForId } from '../lib/needs.js'
  import SchemaForm from '../lib/SchemaForm.svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { NODE_CATEGORIES, fieldsFor, nodeMeta } from '../lib/meta.js'
  import { defaultsFor } from '../lib/schema.js'
  import { attempt, catalog, confirmDialog, notify, session } from '../lib/state.svelte.js'
  import Matrix from '../lib/ui/Matrix.svelte'
  import Modal from '../lib/ui/Modal.svelte'

  let { id } = $props()
  let scene = $state(null)
  let saved = $state('')
  let selected = $state([]) // index path into children; [] = the scene itself
  let bounds = $state([])
  let size = $state({ w: 64, h: 32 })
  let led = $state(true)
  let boxes = $state(true)
  let jsonMode = $state(false)
  let jsonText = $state('')
  let palette = $state(false)
  let paletteQuery = $state('')
  const focus = (el) => requestAnimationFrame(() => el.focus()) // autofocus does not fire inside the modal
  let hover = $state(null)
  let undoStack = $state([])
  let redoStack = $state([])
  let lastSnap = ''

  const url = $derived(`/scenes/${encodeURIComponent(id)}`)
  let services = $state([])
  $effect(() => { api('/services').then((s) => (services = s)) })
  const needs = $derived(scene ? neededServices(scene, catalog.types.nodes) : [])
  const svcById = $derived(Object.fromEntries(services.map((s) => [s.id, s])))

  async function addService(sid) {
    if (dirty) {
      if (!(await confirmDialog({ title: t('Save the scene first?'), text: t('It is saved before you go to Services; afterwards you come back here.'), confirm: t('Save and continue') }))) return
      await save()
      if (dirty) return // saving failed
    }
    session.addService = { id: sid, type: typeForId(sid, catalog.types.services), back: `#/scenes/${encodeURIComponent(id)}` }
    location.hash = '#/services'
  }
  const snap = $derived(scene ? JSON.stringify(scene) : '')
  const dirty = $derived(scene && snap !== saved)

  $effect(() => {
    api(url).then((data) => {
      scene = data
      saved = lastSnap = JSON.stringify(data)
    }).catch((e) => attempt(async () => { throw e }))
  })

  // live edit: every change also goes onto the matrix until it is switched off or the editor is left
  let liveEdit = $state(false)
  function toggleLive() {
    liveEdit = !liveEdit
    if (!liveEdit) {
      clearTimeout(pushTimer) // a queued push must not switch it back on
      api('/editor/live', { method: 'DELETE' }).catch(() => {})
    }
  }
  $effect(() => () => { if (liveEdit) api('/editor/live', { method: 'DELETE' }).catch(() => {}) })

  // every change: render it live (editor stream) and refresh the element boxes
  let pushTimer
  $effect(() => {
    if (!snap) return
    const body = snap
    const live = liveEdit
    clearTimeout(pushTimer)
    pushTimer = setTimeout(async () => {
      try {
        bounds = (await api(`/editor/scene${live ? '?live=true' : ''}`, { method: 'PUT', body: JSON.parse(body) })).bounds
      } catch {
        /* invalid intermediate state while typing; the inspector shows the problem on save */
      }
    }, 60)
  })

  // undo history: a step per pause in editing
  let histTimer
  $effect(() => {
    if (!snap) return
    const s = snap
    clearTimeout(histTimer)
    histTimer = setTimeout(() => {
      if (s !== lastSnap) {
        undoStack.push(lastSnap)
        if (undoStack.length > 100) undoStack.shift()
        redoStack = []
        lastSnap = s
      }
    }, 350)
  })
  function undo() {
    if (!undoStack.length) return
    redoStack.push(snap)
    lastSnap = undoStack.pop()
    scene = JSON.parse(lastSnap)
    fixSelection()
  }
  function redo() {
    if (!redoStack.length) return
    undoStack.push(snap)
    lastSnap = redoStack.pop()
    scene = JSON.parse(lastSnap)
    fixSelection()
  }

  // --- tree helpers --------------------------------------------------------------------
  function nodeAt(path) {
    let node = scene
    for (const i of path) node = node?.children?.[i]
    return node
  }
  function fixSelection() {
    if (!nodeAt(selected)) selected = []
  }
  const current = $derived(scene ? nodeAt(selected) : null)
  const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i])
  const schemaOf = (type) => catalog.types.nodes[type]
  const labelOf = (n) => n.name || (typeof n.text === 'string' && n.text) || nodeMeta(n.type, schemaOf(n.type)).label

  function target() {
    const node = nodeAt(selected)
    if (node.children) return { list: node.children, path: selected, index: node.children.length }
    const parent = selected.slice(0, -1)
    return { list: nodeAt(parent).children, path: parent, index: selected.at(-1) + 1 }
  }
  function add(type) {
    const node = { ...defaultsFor(schemaOf(type)), type }
    const t = target()
    t.list.splice(t.index, 0, node)
    selected = [...t.path, t.index]
    palette = false
  }
  function siblings() {
    return { list: nodeAt(selected.slice(0, -1)).children, i: selected.at(-1) }
  }
  function move(delta) {
    const { list, i } = siblings()
    const j = i + delta
    if (j < 0 || j >= list.length) return
    ;[list[i], list[j]] = [list[j], list[i]]
    selected = [...selected.slice(0, -1), j]
  }
  // --- layer drag & drop: reorder, into a group, out of it -------------------------------------
  let dragFrom = $state(null) // path of the dragged layer
  let dropAt = $state(null) // { path, mode: 'before' | 'after' | 'into' }
  function dropMode(e, node) {
    const r = e.currentTarget.getBoundingClientRect()
    const f = (e.clientY - r.top) / r.height
    if (node.children) return f < 0.25 ? 'before' : f > 0.75 ? 'after' : 'into'
    return f < 0.5 ? 'before' : 'after'
  }
  function over(e, path, mode) {
    if (!dragFrom || (path.length >= dragFrom.length && same(path.slice(0, dragFrom.length), dragFrom))) return // not into itself
    e.preventDefault()
    dropAt = { path, mode }
  }
  // children are drawn relative to their group's x/y: the sum along a path of containers
  const offsetOf = (path) => path.reduce((o, _, k) => {
    const n = nodeAt(path.slice(0, k + 1))
    return { x: o.x + (n.x ?? 0), y: o.y + (n.y ?? 0) }
  }, { x: 0, y: 0 })
  function dropLayer() {
    const from = dragFrom
    const at = dropAt
    dragFrom = dropAt = null
    if (!from || !at) return
    if (at.mode === 'into') moveLayer(from, at.path, nodeAt(at.path).children.length)
    else moveLayer(from, at.path.slice(0, -1), at.path.at(-1) + (at.mode === 'after' ? 1 : 0))
  }
  // the same without dragging (touch, keyboard): into the group just above, or out behind its group
  const groupAbove = $derived(selected.length && selected.at(-1) > 0
    ? nodeAt([...selected.slice(0, -1), selected.at(-1) - 1])?.children : null)
  function indent() {
    const above = [...selected.slice(0, -1), selected.at(-1) - 1]
    moveLayer(selected, above, nodeAt(above).children.length)
  }
  function outdent() {
    moveLayer(selected, selected.slice(0, -2), selected.at(-2) + 1)
  }
  /** Moves the layer at `from` to `index` in the children of `parentPath` (paths before the move). */
  function moveLayer(from, parentPath, index) {
    let parent = parentPath
    const oldOff = offsetOf(from.slice(0, -1))
    const newOff = offsetOf(parent)
    const fp = from.slice(0, -1)
    const fi = from.at(-1)
    const [node] = nodeAt(fp).children.splice(fi, 1)
    // the removal shifts later siblings (and the target path through them) up by one
    if (parent.length > fp.length && same(parent.slice(0, fp.length), fp) && parent[fp.length] > fi) {
      parent = [...parent]
      parent[fp.length]--
    }
    if (same(parent, fp) && index > fi) index--
    const dx = oldOff.x - newOff.x
    const dy = oldOff.y - newOff.y
    if (node.x !== undefined && (dx || dy)) { // stays where it is on the matrix
      node.x += dx
      node.y += dy
      if (node.x2 !== undefined) {
        node.x2 += dx
        node.y2 += dy
      }
    }
    nodeAt(parent).children.splice(index, 0, node)
    selected = [...parent, index]
  }

  function duplicate() {
    if (!selected.length) return
    const { list, i } = siblings()
    list.splice(i + 1, 0, structuredClone($state.snapshot(list[i])))
    selected = [...selected.slice(0, -1), i + 1]
  }
  function remove() {
    if (!selected.length) return
    const { list, i } = siblings()
    list.splice(i, 1)
    selected = selected.slice(0, -1)
  }
  function nudge(dx, dy) {
    const n = nodeAt(selected)
    if (!selected.length || n.x === undefined) return
    n.x += dx
    n.y += dy
    if (n.type === 'line') {
      n.x2 += dx
      n.y2 += dy
    }
  }

  // --- saving ------------------------------------------------------------------------------
  async function save(show = false) {
    const body = $state.snapshot(scene)
    if (!(await attempt(() => api(url, { method: 'PUT', body }), show ? undefined : t('Saved')))) return
    saved = JSON.stringify(body)
    if (show) {
      await attempt(() => api(`${url}/pin`, { method: 'POST' }), t('Saved and shown on the matrix'))
      session.status = await api('/status')
    }
  }
  // --- export / import: the scene as a file (images and fonts it uses are not included) ---------
  let importer = $state()
  function exportScene() {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([JSON.stringify({ dotstage_scene: 1, ...$state.snapshot(scene) }, null, 2)], { type: 'application/json' }))
    a.download = `${id}.dotstage-scene.json`
    a.click()
    URL.revokeObjectURL(a.href)
  }
  async function importScene(file) {
    if (!file) return
    let data
    try {
      data = JSON.parse(await file.text())
    } catch {
      data = null
    }
    if (!data || typeof data !== 'object' || !Array.isArray(data.children)) {
      return notify(t('Not a scene file'), true)
    }
    delete data.dotstage_scene
    if (!(await attempt(() => api('/render', { method: 'POST', body: data })))) return // the server checks it
    scene = data // unsaved until you save; undo brings the old one back
    selected = []
    jsonMode = false
  }
  function toggleJson() {
    if (!jsonMode) {
      jsonText = JSON.stringify($state.snapshot(scene), null, 2)
      jsonMode = true
      return
    }
    try {
      scene = JSON.parse(jsonText)
      selected = []
      jsonMode = false
    } catch (e) {
      attempt(async () => { throw new Error(t('Invalid JSON: {error}', { error: e.message })) })
    }
  }

  // --- stage: click to select, drag to move -------------------------------------------------
  let stage = $state()
  let drag = null
  const pct = (v, total) => `${(v / total) * 100}%`

  function pointerToPixel(e) {
    const r = stage.getBoundingClientRect()
    return { x: Math.floor(((e.clientX - r.left) / r.width) * size.w), y: Math.floor(((e.clientY - r.top) / r.height) * size.h), scale: r.width / size.w }
  }
  function startDrag(e, b) {
    e.stopPropagation()
    selected = b.path
    const n = nodeAt(b.path)
    if (n.x === undefined) return
    e.currentTarget.setPointerCapture(e.pointerId)
    drag = { sx: e.clientX, sy: e.clientY, node: n, x: n.x, y: n.y, x2: n.x2, y2: n.y2, box: b, bx: b.x, by: b.y }
  }
  function onMove(e) {
    hover = pointerToPixel(e)
    if (!drag) return
    const { scale } = hover
    const dx = Math.round((e.clientX - drag.sx) / scale)
    const dy = Math.round((e.clientY - drag.sy) / scale)
    if (drag.node.x !== drag.x + dx || drag.node.y !== drag.y + dy) {
      drag.node.x = drag.x + dx
      drag.node.y = drag.y + dy
      if (drag.node.type === 'line') {
        drag.node.x2 = drag.x2 + dx
        drag.node.y2 = drag.y2 + dy
      }
      drag.box.x = drag.bx + dx // move the outline right away; the server confirms shortly after
      drag.box.y = drag.by + dy
    }
  }

  function onKey(e) {
    if (jsonMode || palette || e.target.closest?.('input, textarea, [contenteditable]')) return
    const mod = e.ctrlKey || e.metaKey
    const step = e.shiftKey ? 5 : 1
    const keys = {
      ArrowLeft: () => nudge(-step, 0), ArrowRight: () => nudge(step, 0),
      ArrowUp: () => nudge(0, -step), ArrowDown: () => nudge(0, step),
      Delete: remove, Backspace: remove, Escape: () => (selected = []),
    }
    if (mod && e.key.toLowerCase() === 'z') { e.shiftKey ? redo() : undo(); e.preventDefault() }
    else if (mod && e.key.toLowerCase() === 'y') { redo(); e.preventDefault() }
    else if (mod && e.key.toLowerCase() === 's') { save(); e.preventDefault() }
    else if (mod && e.key.toLowerCase() === 'd') { duplicate(); e.preventDefault() }
    else if (!mod && keys[e.key]) { keys[e.key](); e.preventDefault() }
  }
  $effect(() => {
    const warn = (e) => { if (dirty) e.preventDefault() }
    addEventListener('keydown', onKey)
    addEventListener('beforeunload', warn)
    return () => {
      removeEventListener('keydown', onKey)
      removeEventListener('beforeunload', warn)
    }
  })

  $effect(() => { if (palette) paletteQuery = '' })
  const paletteGroups = $derived(
    NODE_CATEGORIES.map((cat) => [
      cat,
      Object.keys(catalog.types.nodes).filter((t) => {
        const m = nodeMeta(t, schemaOf(t))
        const q = paletteQuery.trim().toLowerCase()
        return t !== 'scene' && m.cat === cat && (!q || [t, m.label, m.desc, cat].some((x) => x?.toLowerCase().includes(q)))
      }),
    ]).filter(([, list]) => list.length),
  )
  const ROOT_SKIP = ['type', 'children', 'x', 'y', 'w', 'h', 'visible', 'when', 'update_hz', 'render_hz', 'name', 'motion']
</script>

{#snippet tree(nodes, path, depth)}
  {#each nodes as node, i}
    {@const p = [...path, i]}
    {@const meta = nodeMeta(node.type, schemaOf(node.type))}
    <div class="row" class:sel={same(p, selected)} class:off={node.visible === false} style:--depth={depth}
      class:dragging={dragFrom && same(p, dragFrom)}
      class:drop-before={dropAt && same(p, dropAt.path) && dropAt.mode === 'before'}
      class:drop-after={dropAt && same(p, dropAt.path) && dropAt.mode === 'after'}
      class:drop-into={dropAt && same(p, dropAt.path) && dropAt.mode === 'into'}
      draggable="true" role="treeitem" aria-selected={same(p, selected)} tabindex="-1"
      ondragstart={(e) => { dragFrom = p; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', '') }}
      ondragend={() => (dragFrom = dropAt = null)}
      ondragover={(e) => over(e, p, dropMode(e, node))} ondrop={(e) => { e.preventDefault(); dropLayer() }}>
      <button class="rowmain" onclick={() => (selected = p)}>
        <meta.icon size={14} />
        <span class="rlabel">{labelOf(node)}</span>
        {#if node.when}<span class="cond" title={t('Has a condition')}><Funnel size={11} /></span>{/if}
      </button>
      <button class="eye" title={node.visible === false ? t('Show') : t('Hide')}
        onclick={() => (node.visible = node.visible === false)}>
        {#if node.visible === false}<EyeOff size={13} />{:else}<Eye size={13} />{/if}
      </button>
    </div>
    {#if node.children}{@render tree(node.children, p, depth + 1)}{/if}
  {/each}
{/snippet}

<div class="editor">
  <header class="ehead">
    <a class="btn icon ghost" href="#/scenes" title={t('Back to scenes')}><ArrowLeft size={18} /></a>
    {#if scene}
      <input class="title" bind:value={scene.name} placeholder={id} aria-label={t('Scene name')} />
      <span class="chip">{id}</span>
      {#if dirty}<span class="chip amber">{t('unsaved')}</span>{/if}
    {/if}
    <span class="spacer"></span>
    <HelpButton doc="using/scenes.md" />
    <button class="btn icon ghost" title={t('Undo (Ctrl+Z)')} disabled={!undoStack.length} onclick={undo}><Undo2 size={17} /></button>
    <button class="btn icon ghost" title={t('Redo (Ctrl+Y)')} disabled={!redoStack.length} onclick={redo}><Redo2 size={17} /></button>
    <button class="btn icon ghost" title={t('Export scene')} disabled={!scene} onclick={exportScene}><Download size={17} /></button>
    <button class="btn icon ghost" title={t('Import scene (replaces this one until you save)')} disabled={!scene} onclick={() => importer.click()}><Upload size={17} /></button>
    <input bind:this={importer} type="file" accept=".json,application/json" hidden
      onchange={(e) => { importScene(e.target.files[0]); e.target.value = '' }} />
    <button class="btn ghost" class:on={jsonMode} onclick={toggleJson}><Code size={15} /> {jsonMode ? 'Editor' : 'JSON'}</button>
    <button class="btn" class:live-on={liveEdit} aria-pressed={liveEdit} onclick={toggleLive}
      title={t('Show every change on the matrix right away, until you switch it off or leave the editor')}>
      <Radio size={15} /> {t('Live edit')}
    </button>
    <button class="btn" onclick={() => save(true)} title={t('Save and keep showing on the matrix')}><MonitorPlay size={15} /> {t('Show on matrix')}</button>
    <button class="btn primary" onclick={() => save()} disabled={!dirty}><Save size={15} /> {t('Save')}</button>
  </header>

  {#if scene && needs.length}
    <div class="needs">
      <span class="label">{t('Data from')}</span>
      {#each needs as sid (sid)}
        {@const s = svcById[sid]}
        {#if s}
          <a class="need" href="#/services" title={s.enabled ? t('Service is set up') : t('Service is switched off')}>
            <span class="led-dot" class:on={s.enabled}></span><span class="mono">{sid}</span>{#if !s.enabled}<small>{t('off')}</small>{/if}
          </a>
        {:else}
          <button class="need missing" onclick={() => addService(sid)} title={t('Not set up yet: placeholders show "--". Click to create it.')}>
            <span class="led-dot warn"></span><span class="mono">{sid}</span><small><Plus size={12} /> {t('set up')}</small>
          </button>
        {/if}
      {/each}
    </div>
  {/if}

  {#if scene && jsonMode}
    <textarea class="input json mono" bind:value={jsonText} spellcheck="false"></textarea>
  {:else if scene}
    <div class="cols">
      <aside class="panel layers">
        <div class="panel-head">
          <span class="label">{t('Layers')}</span>
          <span class="spacer"></span>
          <button class="btn sm primary" onclick={() => (palette = true)}><Plus size={14} /> Element</button>
        </div>
        <div class="tree">
          <div class="row root" class:sel={selected.length === 0} class:drop-into={dropAt && !dropAt.path.length}
            role="treeitem" aria-selected={selected.length === 0} tabindex="-1"
            ondragover={(e) => over(e, [], 'into')} ondrop={(e) => { e.preventDefault(); dropLayer() }}>
            <button class="rowmain" onclick={() => (selected = [])}><Grid3x3 size={14} /><span class="rlabel">{t('Scene')}</span></button>
          </div>
          {@render tree(scene.children, [], 1)}
          {#if !scene.children.length}
            <p class="hint">{t('Still empty. Use')} <b>+ Element</b> {t('to add text, clocks, images or shapes.')}</p>
          {/if}
        </div>
        {#if selected.length}
          <div class="tools">
            <button class="btn icon sm ghost" title={t('Move back (drawn earlier)')} onclick={() => move(-1)}><ChevronUp size={15} /></button>
            <button class="btn icon sm ghost" title={t('Move forward (drawn later, i.e. on top)')} onclick={() => move(1)}><ChevronDown size={15} /></button>
            <button class="btn icon sm ghost" title={t('Into the group above')} disabled={!groupAbove} onclick={indent}><ListIndentIncrease size={15} /></button>
            <button class="btn icon sm ghost" title={t('Out of the group')} disabled={selected.length < 2} onclick={outdent}><ListIndentDecrease size={15} /></button>
            <button class="btn icon sm ghost" title={t('Duplicate (Ctrl+D)')} onclick={duplicate}><Copy size={15} /></button>
            <span class="spacer"></span>
            <button class="btn icon sm danger" title={t('Remove (Del)')} onclick={remove}><Trash size={15} /></button>
          </div>
        {/if}
      </aside>

      <section class="stagewrap">
        <div class="stagebar">
          <span class="label">{t('Canvas')}</span>
          <span class="mono muted">{size.w}×{size.h}{#if hover} · x {hover.x} y {hover.y}{/if}</span>
          <span class="spacer"></span>
          <button class="btn sm ghost" class:on={led} onclick={() => (led = !led)} title={t('LED view')}><Grid3x3 size={14} /> LED</button>
          <button class="btn sm ghost" class:on={boxes} onclick={() => (boxes = !boxes)} title={t('Outlines of all elements')}><SquareDashed size={14} /> {t('Outlines')}</button>
        </div>
        <Matrix source="editor" {led} bind:size maxHeight="62vh">
          <div class="overlay" bind:this={stage} role="presentation"
            onpointermove={onMove} onpointerleave={() => (hover = null)}
            onpointerup={() => (drag = null)} onpointerdown={() => (selected = [])}>
            {#each bounds as b (b.path.join('.'))}
              {@const isSel = same(b.path, selected)}
              {#if boxes || isSel}
                <div class="box" class:sel={isSel} class:hidden={nodeAt(b.path)?.visible === false}
                  style:left={pct(b.x, size.w)} style:top={pct(b.y, size.h)}
                  style:width={pct(b.w, size.w)} style:height={pct(b.h, size.h)}
                  onpointerdown={(e) => startDrag(e, b)} role="presentation"></div>
              {/if}
            {/each}
          </div>
        </Matrix>
        <p class="tips muted">
          {t('Click selects, drag moves. Arrow keys: 1 px (Shift: 5 px) · Del deletes · Ctrl+Z/Y · Ctrl+S saves')}
        </p>
      </section>

      <aside class="panel inspector">
        {#if current}
          {@const meta = selected.length ? nodeMeta(current.type, schemaOf(current.type)) : null}
          <div class="panel-head ihead">
            {#if meta}<meta.icon size={18} />{:else}<Grid3x3 size={18} />{/if}
            <div>
              <h3>{meta ? meta.label : t('Scene')}</h3>
              <p class="muted">{meta ? meta.desc : t('Background and display time in the playlist')}</p>
            </div>
          </div>
          <div class="panel-body">
            {#if schemaOf(current.type)}
              {#key selected.join('.')}
                <SchemaForm
                  schema={schemaOf(current.type)} value={current} fields={fieldsFor(current.type)}
                  skip={selected.length ? ['type', 'children'] : ROOT_SKIP}
                  assetKind={current.type === 'video' ? 'videos' : 'images'}
                />
              {/key}
            {:else}
              <p class="muted">{t('Unknown type "{type}". Is the mod enabled? You can still edit it as JSON.', { type: current.type })}</p>
            {/if}
          </div>
        {/if}
      </aside>
    </div>
  {/if}
</div>

<Modal bind:open={palette} title={t('Add element')} width="46rem">
  <div class="psearch">
    <input class="input search" type="search" bind:value={paletteQuery} placeholder={t('Search…')} aria-label={t('Search…')} use:focus />
  </div>
  {#each paletteGroups as [cat, types] (cat)}
    <div class="pgroup">
      <span class="label">{cat}</span>
      <div class="pgrid">
        {#each types as t (t)}
          {@const m = nodeMeta(t, schemaOf(t))}
          <button class="ptile" onclick={() => add(t)}>
            <span class="picon"><m.icon size={18} /></span>
            <span><strong>{m.label}</strong><small>{m.desc}</small></span>
          </button>
        {/each}
      </div>
    </div>
  {:else}
    <p class="muted">{t('No matches')}</p>
  {/each}
</Modal>

<style>
  .editor { display: flex; flex-direction: column; gap: 0.9rem; height: calc(100vh - 5.5rem); min-height: 34rem; }
  .ehead { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
  .needs { display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; margin-top: -0.3rem; }
  .needs .label { margin-right: 0.2rem; }
  .need {
    display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.2rem 0.6rem; font-size: 0.85rem; cursor: pointer;
    background: var(--inset); border: 1px solid var(--line); border-radius: 99px; color: var(--text-2);
  }
  .need:hover { border-color: var(--line-2); color: var(--text); }
  .need small { display: inline-flex; align-items: center; gap: 0.15rem; color: var(--muted); font-size: 0.75rem; }
  .need.missing { border-color: rgba(255, 178, 36, 0.45); color: var(--text); }
  .need.missing small { color: var(--amber); }
  .need.missing:hover { box-shadow: var(--glow); }
  .title {
    flex: 1 1 8rem; max-width: 22rem; width: 0; /* grows into free room; a small basis keeps the buttons on one line */ padding: 0.2rem 0.4rem; border: 1px solid transparent; border-radius: 6px;
    background: none; color: var(--text); font: 600 1.35rem var(--font-display); letter-spacing: 0.02em;
  }
  .title:hover { border-color: var(--line); }
  .title:focus { outline: none; border-color: var(--amber); background: var(--inset); }
  .spacer { flex: 1; }
  .btn.on { color: var(--amber); }
  .json { flex: 1; min-height: 20rem; }

  .cols { flex: 1; min-height: 0; display: grid; grid-template-columns: 15.5rem minmax(0, 1fr) 22rem; gap: 1rem; }
  .layers, .inspector { display: flex; flex-direction: column; min-height: 0; }
  .tree { flex: 1; overflow: auto; padding: 0.4rem; }
  .row { display: flex; align-items: center; border-radius: 5px; padding-left: calc(var(--depth, 0) * 0.85rem); }
  .row:hover { background: var(--panel-3); }
  .row.sel { background: var(--amber-dim); box-shadow: inset 2px 0 0 var(--amber); }
  .row.off .rowmain { opacity: 0.45; }
  .row.dragging { opacity: 0.4; }
  .row.drop-before { box-shadow: inset 0 2px 0 var(--amber); }
  .row.drop-after { box-shadow: inset 0 -2px 0 var(--amber); }
  .row.drop-into { background: var(--amber-dim); outline: 1px dashed var(--amber); outline-offset: -1px; }
  .rowmain {
    flex: 1; min-width: 0; display: flex; align-items: center; gap: 0.5rem; padding: 0.42rem 0.5rem;
    background: none; border: 0; color: var(--text-2); cursor: pointer; font: inherit; font-size: 0.86rem; text-align: left;
  }
  .row.sel .rowmain { color: var(--amber); }
  .rlabel { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .cond { display: inline-flex; margin-left: auto; color: var(--amber); }
  .live-on { border-color: var(--green); color: var(--green); box-shadow: 0 0 10px rgba(62, 229, 142, 0.25); }
  .eye { opacity: 0; background: none; border: 0; color: var(--muted); cursor: pointer; padding: 0.3rem; display: grid; }
  .row:hover .eye, .row.off .eye { opacity: 1; }
  .hint { color: var(--muted); font-size: 0.85rem; padding: 0.5rem; }
  .tools { display: flex; gap: 0.2rem; padding: 0.4rem; border-top: 1px solid var(--line); }

  .stagewrap { min-width: 0; display: flex; flex-direction: column; gap: 0.6rem; }
  .stagebar { display: flex; align-items: center; gap: 0.7rem; }
  .overlay { position: absolute; inset: 0; cursor: crosshair; touch-action: none; }
  .box { position: absolute; border: 1px dashed rgba(255, 255, 255, 0.28); cursor: move; }
  .box:hover { border-color: rgba(255, 178, 36, 0.8); background: rgba(255, 178, 36, 0.06); }
  .box.sel { border: 1.5px solid var(--amber); background: rgba(255, 178, 36, 0.08); box-shadow: 0 0 14px rgba(255, 178, 36, 0.5); }
  .box.hidden { border-style: dotted; opacity: 0.5; }
  .tips { font-size: 0.78rem; margin: 0; text-align: center; }

  .ihead { align-items: flex-start; color: var(--amber); }
  .ihead h3 { color: var(--text); font-size: 1rem; }
  .ihead p { margin: 0.1rem 0 0; font-size: 0.8rem; }
  .inspector .panel-body { flex: 1; overflow: auto; }

  .pgroup { margin-bottom: 1.1rem; }
  .pgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(13rem, 1fr)); gap: 0.5rem; margin-top: 0.5rem; }
  /* stays at the top while the elements scroll (-1.1rem = the modal's padding) */
  .psearch { position: sticky; top: -1.1rem; z-index: 1; padding: 0.5rem 0; margin-bottom: 0.4rem; background: var(--panel); }
  .psearch .search { width: 100%; }
  .ptile {
    display: flex; gap: 0.7rem; align-items: flex-start; padding: 0.65rem; cursor: pointer; text-align: left;
    background: var(--inset); border: 1px solid var(--line); border-radius: var(--radius-sm); color: var(--text);
  }
  .ptile:hover { border-color: var(--amber); box-shadow: var(--glow); }
  .picon { display: grid; place-items: center; width: 2.1rem; height: 2.1rem; flex: none; border-radius: 6px; background: var(--amber-dim); color: var(--amber); }
  .ptile strong { display: block; font: 600 0.9rem var(--font-display); letter-spacing: 0.03em; }
  .ptile small { color: var(--muted); font-size: 0.78rem; line-height: 1.35; }

  @media (max-width: 1150px) {
    .editor { height: auto; }
    .cols { grid-template-columns: 1fr; }
    .stagewrap { order: -1; }
    .tree { max-height: 18rem; }
  }
</style>
