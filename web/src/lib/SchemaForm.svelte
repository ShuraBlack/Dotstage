<script>
  // Form generated from a pydantic JSON schema, grouped and labeled via meta.js.
  // Mods get a usable editor for their own types without writing UI code.
  import { ChevronRight, X } from '@lucide/svelte'
  import Self from './SchemaForm.svelte'
  import { t } from './i18n.js'
  import { COLLAPSED_GROUPS, FIELDS, GROUP_ORDER } from './meta.js'
  import { catalog } from './state.svelte.js'
  import AssetInput from './ui/AssetInput.svelte'
  import ColorInput from './ui/ColorInput.svelte'
  import FilterList from './ui/FilterList.svelte'
  import MotionList from './ui/MotionList.svelte'
  import DayPicker from './ui/DayPicker.svelte'
  import FieldHelp from './ui/FieldHelp.svelte'
  import FontInput from './ui/FontInput.svelte'
  import ConditionInput from './ui/ConditionInput.svelte'
  import TimePoint from './ui/TimePoint.svelte'
  import IconInput from './ui/IconInput.svelte'
  import KeyValue from './ui/KeyValue.svelte'
  import LocationSearch from './ui/LocationSearch.svelte'
  import NumberInput from './ui/NumberInput.svelte'
  import PlaceholderPicker from './ui/PlaceholderPicker.svelte'
  import Segmented from './ui/Segmented.svelte'
  import Select from './ui/Select.svelte'
  import Slider from './ui/Slider.svelte'
  import Toggle from './ui/Toggle.svelte'

  let {
    schema, value, defs = schema.$defs || {}, skip = [], fields = FIELDS, groupOrder = GROUP_ORDER,
    collapsed = COLLAPSED_GROUPS, assetKind = 'images', onchange, plain = false,
  } = $props()

  const COLOR = /(color|fill|outline|background|border|shadow|track|marker)2?$/
  const FORMAT_PRESETS = ['%H:%M', '%H:%M:%S', '%d.%m.%Y', '%a %d.%m.', '%A', '%d. %B']
  const ENUM_LABELS = {
    left: t('Left'), center: t('Center'), right: t('Right'), none: t('None'), stretch: t('Stretch'), cover: t('Cover'),
    contain: t('Contain'), vertical: t('Vertical'), horizontal: t('Horizontal'), diagonal: t('Diagonal'), de: t('German'), en: t('English'), off: t('Off'), check: t('Check only'), install: t('Install'), auto: t('Auto'),
    up: t('Up'), down: t('Down'), fade: t('Fade'), always: t('Always'),
    rgbmatrix: t('Matrix'), preview: t('Preview only'), area: t('Area'), line: t('Line'), bars: t('Bars'),
  }

  const resolve = (s) => (s?.$ref ? defs[s.$ref.split('/').pop()] : s)

  function describe(key, prop) {
    let s = resolve(prop)
    let optional = false
    if (s.anyOf) {
      const inner = s.anyOf.filter((x) => x.type !== 'null')
      optional = inner.length < s.anyOf.length
      s = { ...resolve(inner[0]), description: prop.description }
    }
    let kind = 'json'
    if (key === 'when') kind = 'condition'
    else if (s.enum) kind = 'enum'
    else if (s.type === 'boolean') kind = 'bool'
    else if (s.type === 'integer' || s.type === 'number') kind = 'number'
    else if (s.type === 'string') {
      if (s.format === 'password' || s.writeOnly) kind = 'secret'
      else if (COLOR.test(key)) kind = 'color'
      else if (/font$/.test(key)) kind = 'font'
      else if (key === 'asset') kind = 'asset'
      else if (key === 'icon') kind = 'icon'
      else if (key === 'format') kind = 'format'
      else if (key === 'text') kind = 'text'
      else if (key === 'transition') kind = 'transition'
      else if (s.pattern?.includes('(sunrise|sunset)')) kind = 'time' // HH:MM or the sun
      else kind = 'string'
    } else if (s.type === 'array' && key === 'assets') kind = 'assets'
    else if (s.type === 'array' && key === 'colors') kind = 'colors'
    else if (s.type === 'array' && key === 'filters') kind = 'filters'
    else if (s.type === 'array' && key === 'motion') kind = 'motion'
    else if (s.type === 'array' && key === 'days' && resolve(s.items)?.type === 'integer') kind = 'days'
    else if (s.type === 'array' && resolve(s.items)?.type === 'string') kind = 'lines'
    else if (s.type === 'array' && resolve(s.items)?.properties) kind = 'objects'
    else if (s.type === 'object' && s.properties) kind = 'object'
    else if (s.type === 'object' && s.additionalProperties?.type === 'string') kind = 'kv'
    const meta = fields[key] ?? {}
    const min = s.minimum
    const max = s.maximum ?? s.exclusiveMaximum
    return {
      key, s, kind, optional, min, max,
      label: meta.label ?? prop.title ?? key,
      help: meta.help || t(prop.description ?? ''),
      group: kind === 'object' ? (meta.group ?? prop.title ?? key) : (meta.group ?? t('More')),
      // sliders only for whole numbers: coordinates and other decimals need typing
      slider: kind === 'number' && s.type === 'integer' && min !== undefined && max !== undefined && max - min <= 255 && !optional && meta.slider !== false,
    }
  }

  const groups = $derived.by(() => {
    const all = Object.entries(schema.properties || {})
      .filter(([k]) => !skip.includes(k))
      .map(([k, p]) => describe(k, p))
    if (plain) return [['', all]] // list items: no group headings
    const byGroup = new Map()
    for (const f of all) {
      if (!byGroup.has(f.group)) byGroup.set(f.group, [])
      byGroup.get(f.group).push(f)
    }
    const order = (g) => groupOrder.indexOf(g) + 1 || groupOrder.length
    return [...byGroup.entries()].sort((a, b) => order(a[0]) - order(b[0]))
  })

  const GROUPS = ['colors', 'assets', 'condition', 'filters', 'motion', 'objects', 'days', 'kv'] // several controls: the field's name is around them
  let open = $state({})
  const isOpen = (g) => open[g] ?? !collapsed.includes(g)

  function set(key, v) {
    value[key] = v
    onchange?.()
  }
  // new list item: schema defaults, else an empty value of the field's type
  const EMPTY = { string: '', number: 0, integer: 0, boolean: false, array: [], object: {} }
  const blank = (s) => Object.fromEntries(Object.entries(s.properties)
    .map(([k, p]) => [k, p.default !== undefined ? $state.snapshot(p.default) : (EMPTY[resolve(p).type] ?? null)]))
  function insertText(key, snippet) {
    set(key, (value[key] ?? '') + snippet)
  }
  function setJson(key, raw) {
    try {
      set(key, JSON.parse(raw))
    } catch {
      /* keep the old value until the JSON is valid */
    }
  }
  const enumOptions = (f) => [
    ...(f.optional ? [{ value: null, label: t('Default') }] : []),
    ...f.s.enum.map((v) => ({ value: v, label: f.key === 'fit' && v === 'none' ? t('Original') : ENUM_LABELS[v] ?? String(v) })),
  ]
  const TRANSITION_LABELS = {
    none: t('Cut (none)'), fade: t('Fade'), 'slide-left': t('Slide left'), 'slide-right': t('Slide right'),
    'slide-up': t('Slide up'), 'slide-down': t('Slide down'), wipe: t('Wipe'), dissolve: t('Dissolve'),
    iris: t('Iris'), pixelate: t('Pixelate'), blinds: t('Blinds'), zoom: t('Zoom'), glitch: t('Glitch'),
  }
  // transitions come from the server (mods can add their own); optional fields offer "default"
  const transitionOptions = (optional) => [
    ...(optional ? [{ value: '', label: t('Default from settings') }] : []),
    ...(catalog.types.transitions ?? []).map((n) => ({ value: n, label: TRANSITION_LABELS[n] ?? n })),
  ]
  const imageOptions = $derived(catalog.images.map((f) => ({ value: f.replace(/\.\w+$/, ''), label: f })))
</script>

{#snippet control(f)}
  {#if f.kind === 'bool' && !f.optional}
    <Toggle checked={value[f.key]} onchange={(v) => set(f.key, v)} label={f.label} />
  {:else if f.kind === 'bool'}
    <Segmented
      size="sm" label={f.label} value={value[f.key]} onchange={(v) => set(f.key, v)}
      options={[{ value: null, label: t('Default') }, { value: true, label: t('On') }, { value: false, label: t('Off') }]}
    />
  {:else if f.kind === 'enum'}
    {#if f.s.enum.length <= 4}
      <Segmented size="sm" label={f.label} value={value[f.key]} options={enumOptions(f)} onchange={(v) => set(f.key, v)} />
    {:else}
      <Select label={f.label} value={value[f.key]} options={enumOptions(f)} onchange={(v) => set(f.key, v)} />
    {/if}
  {:else if f.kind === 'number' && f.slider}
    <Slider
      label={f.label} value={value[f.key]} min={f.min} max={f.max} step={f.s.type === 'integer' ? 1 : 0.1}
      oninput={(v) => set(f.key, v)}
    />
  {:else if f.kind === 'number'}
    <NumberInput
      label={f.label} value={value[f.key]} min={f.min} above={f.s.exclusiveMinimum} max={f.max} step={f.s.type === 'integer' ? 1 : 0.5}
      nullable={f.optional} onchange={(v) => set(f.key, v)}
    />
  {:else if f.kind === 'color'}
    <ColorInput label={f.label} value={value[f.key]} nullable={f.optional} onchange={(v) => set(f.key, v)} />
  {:else if f.kind === 'colors'}
    <div class="chips">
      {#each value[f.key] ?? [] as c, i}
        <span class="color-stop">
          <ColorInput label="{f.label} {i + 1}" value={c} onchange={(v) => set(f.key, value[f.key].map((x, j) => (j === i ? v : x)))} />
          {#if value[f.key].length > 1}
            <button type="button" class="btn icon sm ghost" aria-label={t('Remove color')}
              onclick={() => set(f.key, value[f.key].filter((_, j) => j !== i))}><X size={13} /></button>
          {/if}
        </span>
      {/each}
      {#if (value[f.key] ?? []).length < 6}
        <button type="button" class="btn sm ghost" onclick={() => set(f.key, [...(value[f.key] ?? []), '#000000'])}>{t('+ Color')}</button>
      {/if}
    </div>
  {:else if f.kind === 'font'}
    <FontInput label={f.label} value={value[f.key]} onchange={(v) => set(f.key, v)} />
  {:else if f.kind === 'asset'}
    <AssetInput label={f.label} value={value[f.key]} kind={assetKind} onchange={(v) => set(f.key, v)} />
  {:else if f.kind === 'condition'}
    <ConditionInput value={value[f.key]} onchange={(v) => set(f.key, v)} />
  {:else if f.kind === 'icon'}
    <IconInput label={f.label} value={value[f.key]} onchange={(v) => set(f.key, v)} />
  {:else if f.kind === 'assets'}
    <div class="chips">
      {#each value[f.key] ?? [] as a, i}
        <span class="chip">
          {a}
          <button type="button" aria-label={t('Remove')} onclick={() => set(f.key, value[f.key].filter((_, j) => j !== i))}>
            <X size={11} />
          </button>
        </span>
      {/each}
      <div class="add">
        <Select label={f.label} options={imageOptions} placeholder={t('+ Image')} onchange={(v) => set(f.key, [...(value[f.key] ?? []), v])} />
      </div>
    </div>
  {:else if f.kind === 'transition'}
    <Select label={f.label} value={value[f.key] ?? ''} options={transitionOptions(f.optional)}
      onchange={(v) => set(f.key, v === '' && f.optional ? null : v)} />
  {:else if f.kind === 'text'}
    <div class="with-tool">
      <input class="input" aria-label={f.label} value={value[f.key] ?? ''} oninput={(e) => set(f.key, e.target.value)} />
      <PlaceholderPicker oninsert={(s) => insertText(f.key, s)} />
    </div>
  {:else if f.kind === 'format'}
    <div class="stack">
      <input class="input mono" aria-label={f.label} value={value[f.key] ?? ''} oninput={(e) => set(f.key, e.target.value)} />
      {#if f.s.default?.includes('%')}<!-- strftime presets only for date/time formats -->
      <div class="presets">
        {#each FORMAT_PRESETS as p}
          <button type="button" class={['chip', { amber: value[f.key] === p }]} onclick={() => set(f.key, p)}>{p}</button>
        {/each}
      </div>
      {/if}
    </div>
  {:else if f.kind === 'secret'}
    <input
      class="input mono" type="password" aria-label={f.label} value={value[f.key] ?? ''} autocomplete="off"
      oninput={(e) => set(f.key, e.target.value)}
    />
  {:else if f.kind === 'string'}
    <input
      class="input" aria-label={f.label} value={value[f.key] ?? ''} placeholder={f.optional ? t('Default') : ''}
      oninput={(e) => set(f.key, e.target.value === '' && f.optional ? null : e.target.value)}
    />
  {:else if f.kind === 'filters'}
    <FilterList value={value[f.key]} onchange={(v) => set(f.key, v)} />
  {:else if f.kind === 'motion'}
    <MotionList value={value[f.key]} onchange={(v) => set(f.key, v)} />
  {:else if f.kind === 'lines'}
    <!-- one entry per line; applied on blur so new lines can be typed -->
    <div class="with-tool">
      <textarea class="input mono" aria-label={f.label} rows={Math.max(2, (value[f.key]?.length ?? 0) + 1)} value={(value[f.key] ?? []).join('\n')}
        onchange={(e) => set(f.key, e.target.value.split('\n').map((l) => l.trim()).filter(Boolean))}></textarea>
      {#if f.key === 'texts'}<PlaceholderPicker oninsert={(s) => set(f.key, [...(value[f.key] ?? []), s])} />{/if}
    </div>
  {:else if f.kind === 'objects'}
    <div class="items">
      {#each value[f.key] ?? [] as item, i}
        <div class="item">
          <Self schema={resolve(f.s.items)} {defs} value={item} {fields} {assetKind} {onchange} plain />
          <button type="button" class="btn icon sm ghost" aria-label={t('Remove')}
            onclick={() => set(f.key, value[f.key].filter((_, j) => j !== i))}><X size={13} /></button>
        </div>
      {/each}
      <button type="button" class="btn sm ghost"
        onclick={() => set(f.key, [...(value[f.key] ?? []), blank(resolve(f.s.items))])}>{t('+ Add')}</button>
    </div>
  {:else if f.kind === 'time'}
    <TimePoint value={value[f.key]} onchange={(v) => set(f.key, v)} label={f.label} />
  {:else if f.kind === 'days'}
    <DayPicker value={value[f.key]} onchange={(v) => set(f.key, v)} />
  {:else if f.kind === 'kv'}
    <KeyValue value={value[f.key]} onchange={(v) => set(f.key, v)} />
  {:else}
    <textarea class="input mono" aria-label={f.label} rows="3" onchange={(e) => setJson(f.key, e.target.value)}
      >{JSON.stringify(value[f.key])}</textarea>
  {/if}
{/snippet}

<div class="form">
  {#each groups as [group, list] (group)}
    {#if list[0].kind === 'object'}
      <section class="group">
        <div class="ghead"><span class="label">{group}</span></div>
        <Self schema={list[0].s} {defs} value={value[list[0].key]} {fields} {groupOrder} {collapsed} {onchange} />
      </section>
    {:else}
      <section class="group">
        {#if group}
          <button type="button" class="ghead" onclick={() => (open[group] = !isOpen(group))}>
            <span class="label">{group}</span>
            <ChevronRight size={14} class={isOpen(group) ? 'rot' : ''} />
          </button>
        {/if}
        {#if !group || isOpen(group)}
          <div class={['fields', { pos: group === t('Position') }]}>
            {#each list as f (f.key)}
              <div class={['field', { wide: ['text', 'format', 'kv', 'json', 'assets', 'colors', 'condition', 'objects', 'lines'].includes(f.kind) }]}
                role={GROUPS.includes(f.kind) ? 'group' : null} aria-label={GROUPS.includes(f.kind) ? f.label : null}>
                <span class="flabel">
                  {f.label}
                  {#if f.help}<FieldHelp label={f.label} text={f.help} />{/if}
                </span>
                <div class="fctl">{@render control(f)}</div>
              </div>
            {/each}
            {#if list.some((f) => f.key === 'latitude') && schema.properties.longitude}
              <!-- address search + map for any latitude/longitude pair (settings, weather, fuel ...) -->
              <LocationSearch lat={value.latitude} lon={value.longitude}
                onpick={(la, lo) => { value.latitude = la; value.longitude = lo; onchange?.() }} />
            {/if}
          </div>
        {/if}
      </section>
    {/if}
  {/each}
</div>

<style>
  .form { display: grid; gap: 0.4rem; }
  .group { border-top: 1px solid var(--line); padding-top: 0.5rem; }
  .group:first-child { border-top: 0; padding-top: 0; }
  .ghead {
    display: flex; align-items: center; justify-content: space-between; width: 100%; padding: 0.35rem 0;
    background: none; border: 0; color: var(--muted); cursor: pointer;
  }
  .ghead :global(svg) { transition: transform 0.15s; }
  .ghead :global(.rot) { transform: rotate(90deg); }
  .fields { display: grid; gap: 0.6rem; padding: 0.3rem 0 0.7rem; }
  .fields.pos { grid-template-columns: 1fr 1fr; }
  .field { display: grid; grid-template-columns: 7.5rem 1fr; align-items: center; gap: 0.6rem; min-width: 0; }
  .pos .field { grid-template-columns: 1fr; gap: 0.25rem; }
  .field.wide { grid-template-columns: 1fr; gap: 0.3rem; }
  .color-stop { display: inline-flex; align-items: center; gap: 0.15rem; }
  .flabel { display: flex; align-items: center; gap: 0.3rem; font-size: 0.82rem; color: var(--text-2); }
  .fctl { min-width: 0; display: flex; }
  .fctl > :global(*) { flex: 1; }
  .fctl > :global(.toggle), .fctl > :global(.seg) { flex: none; }
  .with-tool { display: flex; gap: 0.35rem; }
  .stack { display: grid; gap: 0.35rem; }
  .presets, .chips { display: flex; flex-wrap: wrap; gap: 0.3rem; align-items: center; }
  .presets .chip { cursor: pointer; }
  .chips .chip button { display: inline-flex; background: none; border: 0; color: var(--muted); cursor: pointer; padding: 0; }
  .chips .add { min-width: 9rem; }
  .items { display: grid; gap: 0.4rem; justify-items: start; }
  .item { display: flex; gap: 0.3rem; align-items: flex-start; width: 100%; padding: 0.5rem; border: 1px solid var(--line); border-radius: 6px; }
  .item > :global(.form) { flex: 1; min-width: 0; }
  @media (max-width: 520px) {
    .field { grid-template-columns: 1fr; gap: 0.25rem; }
  }
</style>
