<script>
  import Preview from '../lib/Preview.svelte'
  import SchemaForm from '../lib/SchemaForm.svelte'
  import { api } from '../lib/api.js'
  import { defaultsFor } from '../lib/schema.js'
  import { attempt, catalog } from '../lib/state.svelte.js'

  let { id } = $props()
  let scene = $state(null)
  let saved = $state('')
  let selected = $state([]) // index path into children; [] = the scene itself
  let addType = $state('text')
  let jsonMode = $state(false)
  let jsonText = $state('')

  const url = $derived(`/scenes/${encodeURIComponent(id)}`)
  const nodeTypes = $derived(Object.keys(catalog.types.nodes).filter((t) => t !== 'scene'))
  const dirty = $derived(scene && JSON.stringify(scene) !== saved)

  async function load() {
    const data = await attempt(() => api(url))
    if (!data) return
    scene = data
    saved = JSON.stringify(data)
  }
  $effect(() => { load() })

  function nodeAt(path) {
    let node = scene
    for (const i of path) node = node.children[i]
    return node
  }
  const current = $derived(scene ? nodeAt(selected) : null)
  const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i])

  // where new nodes go: into the selected container, else next to the selected node
  function target() {
    const node = nodeAt(selected)
    if (node.children) return { list: node.children, path: selected, index: node.children.length }
    const parentPath = selected.slice(0, -1)
    return { list: nodeAt(parentPath).children, path: parentPath, index: selected.at(-1) + 1 }
  }

  function add() {
    const node = { ...defaultsFor(catalog.types.nodes[addType]), type: addType }
    const t = target()
    t.list.splice(t.index, 0, node)
    selected = [...t.path, t.index]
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

  function duplicate() {
    const { list, i } = siblings()
    list.splice(i + 1, 0, structuredClone($state.snapshot(list[i])))
    selected = [...selected.slice(0, -1), i + 1]
  }

  function remove() {
    const { list, i } = siblings()
    list.splice(i, 1)
    selected = selected.slice(0, -1)
  }

  async function save(show = false) {
    const ok = await attempt(() => api(url, { method: 'PUT', body: $state.snapshot(scene) }), 'Gespeichert')
    if (!ok) return
    if (show) await attempt(() => api(`${url}/pin`, { method: 'POST' }))
    const keep = selected
    await load()
    selected = keep
  }

  function toggleJson() {
    if (!jsonMode) jsonText = JSON.stringify($state.snapshot(scene), null, 2)
    else {
      try {
        scene = JSON.parse(jsonText)
        selected = []
      } catch (e) {
        return attempt(async () => { throw new Error('Ungültiges JSON: ' + e.message) })
      }
    }
    jsonMode = !jsonMode
  }
</script>

{#snippet tree(nodes, path)}
  <ul>
    {#each nodes as node, i}
      {@const p = [...path, i]}
      <li>
        <button class="node" class:sel={same(p, selected)} onclick={() => (selected = p)}>
          <span class="type">{node.type}</span> {node.name || node.text || ''}
          {#if node.visible === false}<span class="muted">(aus)</span>{/if}
        </button>
        {#if node.children}{@render tree(node.children, p)}{/if}
      </li>
    {/each}
  </ul>
{/snippet}

<div class="toolbar">
  <h1 class="grow"><a href="#/scenes">Szenen</a> / {id} {#if dirty}<span class="muted">●</span>{/if}</h1>
  <button class="ghost" onclick={toggleJson}>{jsonMode ? 'Editor' : 'JSON'}</button>
  <button class="ghost" onclick={() => save(false)} disabled={!dirty}>Speichern</button>
  <button onclick={() => save(true)}>Speichern & anzeigen</button>
</div>

{#if scene}
  {#if jsonMode}
    <textarea class="json mono" bind:value={jsonText}></textarea>
  {:else}
    <div class="layout">
      <div class="card treebox">
        <button class="node" class:sel={selected.length === 0} onclick={() => (selected = [])}>
          <span class="type">scene</span> {scene.name}
        </button>
        {@render tree(scene.children, [])}
        <div class="add">
          <select bind:value={addType}>
            {#each nodeTypes as t}<option value={t}>{t}</option>{/each}
          </select>
          <button class="small" onclick={add}>+ Hinzufügen</button>
        </div>
        {#if selected.length}
          <div class="add">
            <button class="ghost small" onclick={() => move(-1)} title="nach oben (wird früher gezeichnet)">▲</button>
            <button class="ghost small" onclick={() => move(1)} title="nach unten (wird später, also darüber gezeichnet)">▼</button>
            <button class="ghost small" onclick={duplicate}>Duplizieren</button>
            <button class="danger small" onclick={remove}>Entfernen</button>
          </div>
        {/if}
      </div>
      <div>
        <div class="card">
          {#if current && catalog.types.nodes[current.type]}
            {#key selected.join('.')}
              <SchemaForm
                schema={catalog.types.nodes[current.type]}
                value={current}
                skip={selected.length ? ['type', 'children'] : ['type', 'children', 'x', 'y', 'w', 'h', 'visible', 'update_hz', 'render_hz']}
              />
            {/key}
          {:else if current}
            <p class="muted">Unbekannter Typ „{current.type}" (Mod nicht geladen?). Bearbeiten über JSON.</p>
          {/if}
        </div>
        <Preview />
        <p class="muted">Die Vorschau zeigt, was gerade auf der Matrix läuft. „Speichern & anzeigen“ hält diese Szene fest.</p>
      </div>
    </div>
  {/if}
{/if}

<style>
  .layout { display: grid; grid-template-columns: minmax(14rem, 1fr) 2fr; gap: 1rem; align-items: start; }
  @media (max-width: 800px) { .layout { grid-template-columns: 1fr; } }
  .treebox ul { list-style: none; margin: 0; padding-left: 0.9rem; border-left: 1px dashed var(--line); }
  .node { display: block; width: 100%; text-align: left; background: none; color: var(--text); font-weight: 400; padding: 0.2rem 0.4rem; overflow: hidden; text-overflow: ellipsis; }
  .node.sel { background: var(--line); outline: 1px solid var(--accent); }
  .type { color: var(--accent); font-family: var(--mono); font-size: 0.8rem; }
  .add { display: flex; gap: 0.4rem; margin-top: 0.8rem; flex-wrap: wrap; }
  .add select { flex: 1; }
  .json { width: 100%; min-height: 60vh; }
  h1 { margin: 0; }
  h1 a { color: var(--muted); text-decoration: none; }
</style>
