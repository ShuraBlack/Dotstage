<script>
  // Font = "<file stem>" for BDF bitmap fonts or "<stem>:<px>" for TrueType/OpenType.
  import NumberInput from './NumberInput.svelte'
  import Select from './Select.svelte'
  import { catalog } from '../state.svelte.js'
  import { t } from '../i18n.js'

  let { value = $bindable(''), onchange } = $props()

  const BUILTIN = { '4x6': t('tiny'), '5x7': t('small'), '6x10': t('Default'), '7x13': t('medium'), '9x18': t('large') }
  const stem = (f) => f.replace(/\.(bdf|ttf|otf)$/i, '')
  const scalable = (f) => /\.(ttf|otf)$/i.test(f)

  const files = $derived(catalog.fontNames ?? [])
  const options = $derived([
    { value: '', label: t('Default'), hint: '6x10 Bitmap' },
    ...files.map((f) => ({
      value: stem(f), label: stem(f),
      hint: scalable(f) ? t('TrueType – adjustable size') : BUILTIN[stem(f)] ? `Bitmap, ${BUILTIN[stem(f)]}` : 'Bitmap',
    })),
  ])

  const name = $derived((value ?? '').split(':')[0])
  const size = $derived(Number((value ?? '').split(':')[1]) || 10)
  const isScalable = $derived(files.some((f) => stem(f) === name && scalable(f)))

  function setName(n) {
    const ttf = files.some((f) => stem(f) === n && scalable(f))
    value = ttf ? `${n}:${size}` : n
    onchange?.(value)
  }
  function setSize(s) {
    value = `${name}:${s ?? 10}`
    onchange?.(value)
  }
</script>

<div class="font">
  <Select value={name} {options} onchange={setName} />
  {#if isScalable}
    <div class="size"><NumberInput value={size} min={4} max={64} onchange={setSize} /></div>
  {/if}
</div>

<style>
  .font { display: flex; gap: 0.45rem; width: 100%; }
  .font > :global(:first-child) { flex: 1; }
  .size { width: 7rem; flex: none; }
</style>
