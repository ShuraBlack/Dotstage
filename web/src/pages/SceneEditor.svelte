<script>
  import {
    AlignCenterHorizontal, AlignCenterVertical, AlignEndHorizontal, AlignEndVertical, AlignStartHorizontal, AlignStartVertical,
    ArrowLeft, ChevronDown, ChevronUp, ClipboardCopy, ClipboardPaste, Code, Copy, Download, Eye, EyeOff, Funnel, Grid3x3, MonitorPlay, Plus, Radio, Redo2, Save,
    ListIndentDecrease, ListIndentIncrease, SquareDashed, Trash, Undo2, Upload,
  } from '@lucide/svelte'
  import { neededServices, typeForId } from '../lib/needs.js'
  import SchemaForm from '../lib/SchemaForm.svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import { layerOpen } from '../lib/layers.js'
  import HelpButton from '../lib/ui/HelpButton.svelte'
  import { NODE_CATEGORIES, fieldsFor, nodeMeta } from '../lib/meta.js'
  import { defaultsFor } from '../lib/schema.js'
  import { around, snap as snapTo, touching } from '../lib/snap.js'
  import { attempt, catalog, confirmDialog, guardLeave, notify, session } from '../lib/state.svelte.js'
  import Matrix from '../lib/ui/Matrix.svelte'
  import Modal from '../lib/ui/Modal.svelte'

  let { id } = $props()
  let scene = $state(null)
  let saved = $state('')
  let picks = $state([]) // index paths into children, the last picked one at the end
  const selected = $derived(picks.at(-1) ?? []) // [] = the scene itself
  let bounds = $state([])
  let size = $state({ w: 64, h: 32 })
  let led = $state(true)
  let boxes = $state(true)
  let jsonMode = $state(false)
  let jsonText = $state('')
  let jsonStart = $state('') // the text as it was opened or last applied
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
  const dirty = $derived(scene && (snap !== saved || (jsonMode && jsonText !== jsonStart)))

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
  let previewError = $state('')
  $effect(() => {
    if (!snap) return
    const body = snap
    const live = liveEdit
    clearTimeout(pushTimer)
    pushTimer = setTimeout(async () => {
      try {
        bounds = (await api(`/editor/scene${live ? '?live=true' : ''}`, { method: 'PUT', body: JSON.parse(body) })).bounds
        previewError = ''
      } catch (e) {
        previewError = e.message // also an invalid intermediate state while typing
      }
    }, 60)
  })

  // undo history: a step per pause in editing
  let histTimer
  $effect(() => {
    if (!snap) return
    const s = snap
    clearTimeout(histTimer)
    histTimer = setTimeout(() => addStep(s), 350)
  })
  function addStep(s) {
    clearTimeout(histTimer)
    if (s === lastSnap) return
    undoStack.push(lastSnap)
    if (undoStack.length > 100) undoStack.shift()
    redoStack = []
    lastSnap = s
  }
  function undo() {
    addStep(snap) // an edit just before is a step of its own
    if (!undoStack.length) return
    redoStack.push(snap)
    lastSnap = undoStack.pop()
    scene = JSON.parse(lastSnap)
    fixSelection()
  }
  function redo() {
    addStep(snap)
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
    picks = picks.filter(nodeAt)
  }
  const current = $derived(scene ? nodeAt(selected) : null)
  const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i])
  const pick = (path) => (picks = path.length ? [path] : [])
  const isPicked = (path) => picks.some((p) => same(p, path))
  const togglePick = (path) => (picks = isPicked(path) ? picks.filter((p) => !same(p, path)) : [...picks, path])
  const pickRow = (e, path) => (e.ctrlKey || e.metaKey || e.shiftKey ? togglePick(path) : pick(path))
  // the picked elements in drawing order, without those inside a picked group: they go along with it
  const chosen = $derived(picks
    .filter((p) => !picks.some((q) => q.length < p.length && same(q, p.slice(0, q.length))))
    .sort((a, b) => {
      const k = a.findIndex((v, i) => v !== b[i])
      return a[k] - b[k]
    }))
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
    pick([...t.path, t.index])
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
    pick([...selected.slice(0, -1), j])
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
    shift(node, dx, dy) // stays where it is on the matrix
    nodeAt(parent).children.splice(index, 0, node)
    pick([...parent, index])
  }

  // --- the picked elements: duplicate, copy, delete, move ----------------------------------------
  function duplicate() {
    const from = chosen
    for (const p of [...from].reverse()) { // from the back: earlier paths stay valid
      const list = nodeAt(p.slice(0, -1)).children
      list.splice(p.at(-1) + 1, 0, structuredClone($state.snapshot(list[p.at(-1)])))
    }
    // each copy sits behind its original; copies made before it in the same lists push it further
    picks = from.map((p) => p.map((v, k) => v + (k === p.length - 1 ? 1 : 0)
      + from.filter((q) => q.length === k + 1 && q[k] < v && same(q.slice(0, k), p.slice(0, k))).length))
  }
  // localStorage, not the system clipboard: that one needs https. Works across scenes and tabs.
  const CLIP = 'dotstage.editor.clipboard'
  let hasClip = $state(!!localStorage.getItem(CLIP))
  function copy() {
    if (!chosen.length) return
    const nodes = chosen.map((p) => {
      const n = $state.snapshot(nodeAt(p))
      const o = offsetOf(p.slice(0, -1))
      shift(n, o.x, o.y) // places on the matrix, not in the group
      return n
    })
    localStorage.setItem(CLIP, JSON.stringify(nodes))
    hasClip = true
    notify(t('Copied. Paste it here or in another scene (Ctrl+V).'))
  }
  function paste() { // beside the selected element, else on top of everything
    const nodes = JSON.parse(localStorage.getItem(CLIP) ?? '[]')
    if (!nodes.length) return
    const parent = selected.slice(0, -1)
    const list = nodeAt(parent).children
    const index = selected.length ? selected.at(-1) + 1 : list.length
    const o = offsetOf(parent)
    for (const n of nodes) shift(n, -o.x, -o.y)
    list.splice(index, 0, ...nodes)
    picks = nodes.map((_, k) => [...parent, index + k])
  }
  function remove() {
    if (!chosen.length) return
    const next = picks.length === 1 ? selected.slice(0, -1) : []
    for (const p of [...chosen].reverse()) nodeAt(p.slice(0, -1)).children.splice(p.at(-1), 1)
    pick(next)
  }
  function shift(n, dx, dy) {
    if (n.x === undefined) return
    n.x += dx
    n.y += dy
    if (n.x2 !== undefined) { // a line's other end
      n.x2 += dx
      n.y2 += dy
    }
  }
  function nudge(dx, dy) {
    for (const p of chosen) shift(nodeAt(p), dx, dy)
  }
  /** at: 0 = left/top, 0.5 = middle, 1 = right/bottom; one element on the canvas, several within the box around them. */
  function align(axis, at) {
    const len = axis === 'x' ? 'w' : 'h'
    const own = chosen.map(boxOf).filter(Boolean)
    if (!own.length) return
    const ref = own.length > 1 ? around(own) : { x: 0, y: 0, ...size }
    for (const b of own) {
      const d = Math.floor(ref[axis] + (ref[len] - b[len]) * at) - b[axis]
      shift(nodeAt(b.path), axis === 'x' ? d : 0, axis === 'y' ? d : 0)
      b[axis] += d
    }
  }

  // --- saving ------------------------------------------------------------------------------
  async function save(show = false) {
    if (jsonMode && !applyJson()) return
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
    if (jsonMode && !applyJson()) return
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([JSON.stringify({ dotstage_scene: 1, ...$state.snapshot(scene) }, null, 2)], { type: 'application/json' }))
    a.download = `${id}.dotstage-scene.json`
    a.click()
    URL.revokeObjectURL(a.href)
  }
  const isNode = (n) => typeof n?.type === 'string' && (n.children === undefined || isScene(n))
  const isScene = (s) => Array.isArray(s?.children) && s.children.every(isNode)
  async function importScene(file) {
    if (!file) return
    let data
    try {
      data = JSON.parse(await file.text())
    } catch {
      data = null
    }
    if (!isScene(data)) {
      return notify(t('Not a scene file'), true)
    }
    delete data.dotstage_scene
    if (!(await attempt(() => api('/render', { method: 'POST', body: data })))) return // the server checks it
    scene = data // unsaved until you save; undo brings the old one back
    picks = []
    jsonMode = false
  }
  function toggleJson() {
    if (!jsonMode) {
      jsonText = jsonStart = JSON.stringify($state.snapshot(scene), null, 2)
      jsonMode = true
    } else if (applyJson()) jsonMode = false
  }
  function applyJson() {
    if (jsonText === jsonStart) return true
    let data
    try {
      data = JSON.parse(jsonText)
    } catch (e) {
      notify(t('Invalid JSON: {error}', { error: e.message }), true)
      return false
    }
    if (!isScene(data)) {
      notify(t('Not a scene: it needs a list "children" of elements with a "type"'), true)
      return false
    }
    scene = data
    picks = []
    jsonStart = jsonText
    return true
  }

  // --- stage: click to select, drag to move, handles to resize --------------------------------
  let stage = $state()
  let drag = null
  let guides = $state({ x: [], y: [] }) // lines the dragged elements are aligned with
  const pct = (v, total) => `${(v / total) * 100}%`
  const boxOf = (path) => bounds.find((b) => same(b.path, path))
  const inside = (path, group) => path.length >= group.length && same(path.slice(0, group.length), group)

  function pointerToPixel(e) {
    const r = stage.getBoundingClientRect()
    return { x: Math.floor(((e.clientX - r.left) / r.width) * size.w), y: Math.floor(((e.clientY - r.top) / r.height) * size.h), scale: r.width / size.w }
  }
  // where the selected element can be resized: right/bottom edge and corner, or a line's two ends
  const handles = $derived.by(() => {
    const b = picks.length === 1 && boxOf(selected)
    const p = b && schemaOf(current?.type)?.properties
    if (!p) return []
    if (p.x2) {
      const o = offsetOf(selected.slice(0, -1))
      return [{ mode: 'from', x: o.x + current.x + 0.5, y: o.y + current.y + 0.5 }, { mode: 'to', x: o.x + current.x2 + 0.5, y: o.y + current.y2 + 0.5 }]
    }
    if (current.fit === 'none') return [] // drawn in its own size
    const both = (p.w && p.h) || p.size || p.r
    return [
      p.w && { mode: 'e', x: b.x + b.w, y: b.y + b.h / 2 },
      p.h && { mode: 's', x: b.x + b.w / 2, y: b.y + b.h },
      both && { mode: 'se', x: b.x + b.w, y: b.y + b.h },
    ].filter(Boolean)
  })
  function startDrag(e, path, mode = 'move') {
    e.stopPropagation()
    if (mode === 'move' && (e.ctrlKey || e.metaKey || e.shiftKey)) return togglePick(path)
    const grouped = picks.length > 1 && chosen.some((p) => inside(path, p)) // drags all of them; a mere click picks this one
    if (!grouped) pick(path)
    const boxes = chosen.map(boxOf).filter(Boolean)
    if (!boxes.length) return
    e.currentTarget.setPointerCapture(e.pointerId)
    const others = bounds.filter((b) => !chosen.some((p) => inside(b.path, p)) && nodeAt(b.path) && nodeAt(b.path).visible !== false)
    drag = {
      mode, sx: e.clientX, sy: e.clientY, dx: 0, dy: 0, box: around(boxes), click: grouped ? path : null,
      nodes: chosen.map((p) => ({ node: nodeAt(p), was: $state.snapshot(nodeAt(p)) })),
      starts: bounds.filter((b) => chosen.some((p) => inside(b.path, p))).map((b) => ({ path: b.path, x: b.x, y: b.y })),
      lines: {
        x: { edges: [0, size.w, ...others.flatMap((b) => [b.x, b.x + b.w])], mids: [size.w / 2, ...others.map((b) => b.x + b.w / 2)] },
        y: { edges: [0, size.h, ...others.flatMap((b) => [b.y, b.y + b.h])], mids: [size.h / 2, ...others.map((b) => b.y + b.h / 2)] },
      },
    }
  }
  function onMove(e) {
    hover = pointerToPixel(e)
    if (!drag) return
    const { scale } = hover
    const { mode, box, lines } = drag
    const reach = e.altKey ? 0 : Math.max(0.8, 4 / scale) // below 1 pixel, the place right beside a line stays reachable
    const own = mode === 'move'
      ? { x: { edges: [box.x, box.x + box.w], mids: [box.x + box.w / 2] }, y: { edges: [box.y, box.y + box.h], mids: [box.y + box.h / 2] } }
      : { x: { edges: mode === 'e' || mode === 'se' ? [box.x + box.w] : [], mids: [] }, y: { edges: mode === 's' || mode === 'se' ? [box.y + box.h] : [], mids: [] } }
    const dx = snapTo(own.x, lines.x, (e.clientX - drag.sx) / scale, reach)
    const dy = snapTo(own.y, lines.y, (e.clientY - drag.sy) / scale, reach)
    if (dx === drag.dx && dy === drag.dy) return
    Object.assign(drag, { dx, dy, click: null })
    if (mode !== 'move') resize(dx, dy)
    else {
      for (const { node, was } of drag.nodes) shift(node, was.x + dx - node.x, was.y + dy - node.y)
      for (const s of drag.starts) { // move the outlines right away; the server confirms shortly after
        const b = boxOf(s.path)
        if (b) Object.assign(b, { x: s.x + dx, y: s.y + dy })
      }
    }
    guides = e.altKey ? { x: [], y: [] } : { x: touching(own.x, lines.x, dx), y: touching(own.y, lines.y, dy) }
  }
  function resize(dx, dy) {
    const { mode, box } = drag
    const { node, was } = drag.nodes[0]
    const p = schemaOf(node.type).properties
    const set = (key, v) => (node[key] = Math.min(p[key].maximum ?? 4096, Math.max(p[key].minimum || 1, v))) // 0 would mean "as large as the parent"
    if (mode === 'from') Object.assign(node, { x: was.x + dx, y: was.y + dy })
    else if (mode === 'to') Object.assign(node, { x2: was.x2 + dx, y2: was.y2 + dy })
    else if (p.r) set('r', was.r + Math.max(dx, dy))
    else if (p.size && !p.w) set('size', (was.size || box.w) + Math.max(dx, dy))
    else {
      const b = boxOf(selected)
      if (mode !== 's') { set('w', box.w + dx); if (b) b.w = node.w }
      if (mode !== 'e') { set('h', box.h + dy); if (b) b.h = node.h }
    }
  }
  function endDrag() {
    if (drag?.click) pick(drag.click)
    drag = null
    guides = { x: [], y: [] }
  }

  function onKey(e) {
    const mod = e.ctrlKey || e.metaKey
    if (mod && e.key.toLowerCase() === 's') {
      e.preventDefault()
      if (!scene || layerOpen()) return
      const field = document.activeElement
      field?.blur() // numbers and lists take over their text on leaving the field
      field?.focus()
      return save()
    }
    // the key belongs to a control, or to a menu or dialog in front
    if (e.defaultPrevented || layerOpen() || jsonMode || !scene || e.target.closest?.('input, textarea, [contenteditable]')) return
    const step = e.shiftKey ? 5 : 1
    const keys = {
      ArrowLeft: () => nudge(-step, 0), ArrowRight: () => nudge(step, 0),
      ArrowUp: () => nudge(0, -step), ArrowDown: () => nudge(0, step),
      Delete: remove, Backspace: remove, Escape: () => (picks = []),
    }
    if (mod && e.key.toLowerCase() === 'z') { e.shiftKey ? redo() : undo(); e.preventDefault() }
    else if (mod && e.key.toLowerCase() === 'y') { redo(); e.preventDefault() }
    else if (mod && e.key.toLowerCase() === 'd') { duplicate(); e.preventDefault() }
    else if (mod && e.key.toLowerCase() === 'c' && chosen.length && !getSelection().toString()) { copy(); e.preventDefault() }
    else if (mod && e.key.toLowerCase() === 'v') { paste(); e.preventDefault() }
    else if (!mod && keys[e.key]) { keys[e.key](); e.preventDefault() }
  }
  $effect(() => {
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  })
  guardLeave(() => dirty)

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
  const ALIGN = [
    ['x', 0, AlignStartVertical, t('Align left')], ['x', 0.5, AlignCenterVertical, t('Center horizontally')], ['x', 1, AlignEndVertical, t('Align right')],
    ['y', 0, AlignStartHorizontal, t('Align top')], ['y', 0.5, AlignCenterHorizontal, t('Center vertically')], ['y', 1, AlignEndHorizontal, t('Align bottom')],
  ]
  const ROOT_SKIP = ['type', 'children', 'x', 'y', 'w', 'h', 'visible', 'when', 'update_hz', 'render_hz', 'name', 'motion']
</script>

{#snippet tree(nodes, path, depth)}
  {#each nodes as node, i}
    {@const p = [...path, i]}
    {@const meta = nodeMeta(node.type, schemaOf(node.type))}
    <div class="row" class:sel={isPicked(p)} class:off={node.visible === false} style:--depth={depth}
      class:dragging={dragFrom && same(p, dragFrom)}
      class:drop-before={dropAt && same(p, dropAt.path) && dropAt.mode === 'before'}
      class:drop-after={dropAt && same(p, dropAt.path) && dropAt.mode === 'after'}
      class:drop-into={dropAt && same(p, dropAt.path) && dropAt.mode === 'into'}
      draggable="true" role="treeitem" aria-selected={isPicked(p)} tabindex="-1"
      ondragstart={(e) => { dragFrom = p; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', '') }}
      ondragend={() => (dragFrom = dropAt = null)}
      ondragover={(e) => over(e, p, dropMode(e, node))} ondrop={(e) => { e.preventDefault(); dropLayer() }}>
      <button class="rowmain" onclick={(e) => pickRow(e, p)}>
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
      <input class="title" bind:value={scene.name} disabled={jsonMode} placeholder={id} aria-label={t('Scene name')} />
      <span class="chip">{id}</span>
      {#if dirty}<span class="chip amber">{t('unsaved')}</span>{/if}
    {/if}
    <span class="spacer"></span>
    <HelpButton doc="using/scenes.md" />
    <button class="btn icon ghost" title={t('Undo (Ctrl+Z)')} disabled={jsonMode || !undoStack.length} onclick={undo}><Undo2 size={17} /></button>
    <button class="btn icon ghost" title={t('Redo (Ctrl+Y)')} disabled={jsonMode || !redoStack.length} onclick={redo}><Redo2 size={17} /></button>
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
            <button class="rowmain" onclick={() => (picks = [])}><Grid3x3 size={14} /><span class="rlabel">{t('Scene')}</span></button>
          </div>
          {@render tree(scene.children, [], 1)}
          {#if !scene.children.length}
            <p class="hint">{t('Still empty. Use')} <b>+ Element</b> {t('to add text, clocks, images or shapes.')}</p>
          {/if}
        </div>
        {#if selected.length || hasClip}
          {@const single = picks.length === 1}
          <div class="tools">
            <button class="btn icon sm ghost" title={t('Move back (drawn earlier)')} disabled={!single} onclick={() => move(-1)}><ChevronUp size={15} /></button>
            <button class="btn icon sm ghost" title={t('Move forward (drawn later, i.e. on top)')} disabled={!single} onclick={() => move(1)}><ChevronDown size={15} /></button>
            <button class="btn icon sm ghost" title={t('Into the group above')} disabled={!single || !groupAbove} onclick={indent}><ListIndentIncrease size={15} /></button>
            <button class="btn icon sm ghost" title={t('Out of the group')} disabled={!single || selected.length < 2} onclick={outdent}><ListIndentDecrease size={15} /></button>
            <button class="btn icon sm ghost" title={t('Duplicate (Ctrl+D)')} disabled={!selected.length} onclick={duplicate}><Copy size={15} /></button>
            <button class="btn icon sm ghost" title={t('Copy, also for other scenes (Ctrl+C)')} disabled={!selected.length} onclick={copy}><ClipboardCopy size={15} /></button>
            <button class="btn icon sm ghost" title={t('Paste (Ctrl+V)')} disabled={!hasClip} onclick={paste}><ClipboardPaste size={15} /></button>
            <span class="spacer"></span>
            <button class="btn icon sm danger" title={t('Remove (Del)')} disabled={!selected.length} onclick={remove}><Trash size={15} /></button>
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
        <Matrix source="editor" keep={liveEdit} {led} bind:size maxHeight="62vh">
          <div class="overlay" bind:this={stage} role="presentation"
            onpointermove={onMove} onpointerleave={() => (hover = null)}
            onpointerup={endDrag} onpointercancel={endDrag} onpointerdown={() => (picks = [])}>
            {#each bounds as b (b.path.join('.'))}
              {@const isSel = isPicked(b.path)}
              {#if boxes || isSel}
                <div class="box" class:sel={isSel} class:hidden={nodeAt(b.path)?.visible === false}
                  style:left={pct(b.x, size.w)} style:top={pct(b.y, size.h)}
                  style:width={pct(b.w, size.w)} style:height={pct(b.h, size.h)}
                  onpointerdown={(e) => startDrag(e, b.path)} role="presentation"></div>
              {/if}
            {/each}
            {#each guides.x as x (x)}<div class="guide v" style:left={pct(x, size.w)}></div>{/each}
            {#each guides.y as y (y)}<div class="guide h" style:top={pct(y, size.h)}></div>{/each}
            {#each handles as h (h.mode)}
              <div class="handle {h.mode}" style:--x={pct(h.x, size.w)} style:--y={pct(h.y, size.h)}
                onpointerdown={(e) => startDrag(e, selected, h.mode)} role="presentation"></div>
            {/each}
          </div>
        </Matrix>
        <div class="aligns" role="group" aria-label={t('Align')}>
          {#each ALIGN as [axis, at, Icon, title] (title)}
            <button class="btn icon sm ghost" {title} disabled={!selected.length} onclick={() => align(axis, at)}><Icon size={15} /></button>
          {/each}
        </div>
        {#if previewError}<p class="tips nopreview" role="status">{t('Preview not updated: {error}', { error: previewError })}</p>{/if}
        <p class="tips muted">
          {t('Click selects (Ctrl: several), drag moves and snaps (Alt: freely), the handles resize. Arrow keys: 1 px (Shift: 5 px) · Del deletes · Ctrl+C/V · Ctrl+Z/Y · Ctrl+S saves')}
        </p>
      </section>

      <aside class="panel inspector">
        {#if picks.length > 1}
          <div class="panel-body">
            <h3>{t('{n} elements selected', { n: picks.length })}</h3>
            <p class="muted">{t('Move, align, copy, duplicate or delete them together. Click one to edit its properties.')}</p>
          </div>
        {:else if current}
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
  .nopreview { color: var(--amber); }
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

  .layers, .stagewrap { user-select: none; } /* Shift+click picks elements, not text */
  .stagewrap { min-width: 0; display: flex; flex-direction: column; gap: 0.6rem; }
  .stagebar { display: flex; align-items: center; gap: 0.7rem; }
  .overlay { position: absolute; inset: 0; cursor: crosshair; touch-action: none; }
  .box { position: absolute; border: 1px dashed rgba(255, 255, 255, 0.28); cursor: move; }
  .box:hover { border-color: rgba(255, 178, 36, 0.8); background: rgba(255, 178, 36, 0.06); }
  .box.sel { border: 1.5px solid var(--amber); background: rgba(255, 178, 36, 0.08); box-shadow: 0 0 14px rgba(255, 178, 36, 0.5); }
  .box.hidden { border-style: dotted; opacity: 0.5; }
  .guide { position: absolute; background: var(--green); pointer-events: none; }
  .guide.v { top: 0; bottom: 0; width: 1px; }
  .guide.h { left: 0; right: 0; height: 1px; }
  .handle { /* kept inside the canvas, which cuts off what sticks out */
    position: absolute; width: 12px; height: 12px; border: 2px solid var(--amber); border-radius: 3px; background: #000; touch-action: none;
    left: clamp(0px, calc(var(--x) - 6px), calc(100% - 12px)); top: clamp(0px, calc(var(--y) - 6px), calc(100% - 12px));
  }
  .handle.e { cursor: ew-resize; }
  .handle.s { cursor: ns-resize; }
  .handle.se { cursor: nwse-resize; }
  .handle.from, .handle.to { cursor: crosshair; border-radius: 50%; }
  .aligns { display: flex; justify-content: center; gap: 0.2rem; }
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
