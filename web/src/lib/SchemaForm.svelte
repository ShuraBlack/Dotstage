<script>
  // Generic editor for a pydantic JSON schema. Mods get a form for their types for free.
  import Self from './SchemaForm.svelte'

  let { schema, defs = schema.$defs || {}, value, skip = [] } = $props()

  const COLOR = /(color|fill|outline|background|border)$/

  const resolve = (s) => (s?.$ref ? defs[s.$ref.split('/').pop()] : s)

  function describe(key, prop) {
    let s = resolve(prop)
    let optional = false
    if (s.anyOf) {
      const inner = s.anyOf.filter((x) => x.type !== 'null')
      optional = inner.length < s.anyOf.length
      s = { ...resolve(inner[0]), title: prop.title, description: prop.description }
    }
    let kind = 'json'
    if (s.enum) kind = 'enum'
    else if (s.type === 'boolean') kind = 'bool'
    else if (s.type === 'integer' || s.type === 'number') kind = 'number'
    else if (s.type === 'string') {
      kind = COLOR.test(key) ? 'color' : key === 'font' ? 'font' : key === 'asset' ? 'asset' : 'text'
    } else if (s.type === 'object' && s.properties) kind = 'object'
    return { s, kind, optional, title: prop.title || key, hint: prop.description || '' }
  }

  const fields = $derived(
    Object.entries(schema.properties || {})
      .filter(([k]) => !skip.includes(k))
      .map(([k, p]) => ({ key: k, ...describe(k, p) })),
  )

  function setText(f, raw) {
    value[f.key] = raw === '' && f.optional ? null : raw
  }

  function setJson(f, raw) {
    try {
      value[f.key] = JSON.parse(raw)
    } catch {
      /* keep the old value until the JSON is valid */
    }
  }

  const hex = (v) => (/^#[0-9a-f]{6}$/i.test(v || '') ? v : /^#[0-9a-f]{3}$/i.test(v || '') ? '#' + [...v.slice(1)].map((c) => c + c).join('') : '#000000')
</script>

<div class="form">
  {#each fields as f (f.key)}
    {#if f.kind === 'object'}
      <fieldset>
        <legend>{f.title}</legend>
        <Self schema={f.s} {defs} value={value[f.key]} />
      </fieldset>
    {:else}
      <label title={f.hint}>
        <span>{f.title}</span>
        {#if f.kind === 'bool' && !f.optional}
          <input type="checkbox" bind:checked={value[f.key]} />
        {:else if f.kind === 'bool'}
          <select value={String(value[f.key])} onchange={(e) => (value[f.key] = e.target.value === 'null' ? null : e.target.value === 'true')}>
            <option value="null">Standard</option>
            <option value="true">ja</option>
            <option value="false">nein</option>
          </select>
        {:else if f.kind === 'enum'}
          <select bind:value={value[f.key]}>
            {#if f.optional}<option value={null}>Standard</option>{/if}
            {#each f.s.enum as opt}<option value={opt}>{opt}</option>{/each}
          </select>
        {:else if f.kind === 'number'}
          <input
            type="number"
            step={f.s.type === 'integer' ? 1 : 'any'}
            min={f.s.minimum ?? f.s.exclusiveMinimum}
            max={f.s.maximum}
            placeholder={f.optional ? 'Standard' : ''}
            bind:value={value[f.key]}
          />
        {:else if f.kind === 'color'}
          <span class="row">
            <input type="color" value={hex(value[f.key])} oninput={(e) => (value[f.key] = e.target.value)} />
            <input value={value[f.key] ?? ''} placeholder={f.optional ? 'keine' : ''} oninput={(e) => setText(f, e.target.value)} />
          </span>
        {:else if f.kind === 'text' || f.kind === 'font' || f.kind === 'asset'}
          <input
            type={f.s.format === 'password' ? 'password' : 'text'}
            value={value[f.key] ?? ''}
            list={f.kind === 'font' ? 'dl-fonts' : f.kind === 'asset' ? 'dl-images' : undefined}
            placeholder={f.kind === 'font' ? 'Standard-Font' : f.optional ? 'Standard' : ''}
            oninput={(e) => setText(f, e.target.value)}
          />
        {:else}
          <textarea rows="3" onchange={(e) => setJson(f, e.target.value)}>{JSON.stringify(value[f.key])}</textarea>
        {/if}
      </label>
    {/if}
  {/each}
</div>

<style>
  .form { display: grid; gap: 0.5rem; }
  label { display: grid; grid-template-columns: 9rem 1fr; align-items: center; gap: 0.5rem; }
  label > span { color: var(--muted); font-size: 0.85rem; }
  .row { display: flex; gap: 0.4rem; }
  .row input[type='color'] { width: 2.5rem; padding: 0; flex: none; }
  textarea { font-family: var(--mono); }
  fieldset { border: 1px solid var(--line); border-radius: 6px; padding: 0.6rem; }
  legend { color: var(--accent); padding: 0 0.3rem; }
</style>
