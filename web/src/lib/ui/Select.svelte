<script>
  // Custom dropdown. options: [{ value, label, hint?, icon? }]
  import { Check, ChevronDown } from '@lucide/svelte'
  import { t } from '../i18n.js'
  import Popover from './Popover.svelte'

  let {
    value = $bindable(), options = [], placeholder = t('Select…'), onchange, mono = false, disabled = false, label = '',
  } = $props()
  let open = $state(false)
  let query = $state('')
  let active = $state(0)

  const current = $derived(options.find((o) => o.value === value))
  const filtered = $derived(
    query ? options.filter((o) => `${o.label} ${o.hint ?? ''}`.toLowerCase().includes(query.toLowerCase())) : options,
  )

  function pick(o) {
    value = o.value
    open = false
    query = ''
    onchange?.(o.value)
  }

  function key(e) {
    if (!open) {
      if (e.key === 'ArrowDown' || e.key === 'Enter') { open = true; e.preventDefault() }
      return
    }
    if (e.key === 'ArrowDown') { active = Math.min(active + 1, filtered.length - 1); e.preventDefault() }
    if (e.key === 'ArrowUp') { active = Math.max(active - 1, 0); e.preventDefault() }
    if (e.key === 'Enter' && filtered[active]) { pick(filtered[active]); e.preventDefault() }
  }

  $effect(() => {
    if (open) active = Math.max(0, filtered.findIndex((o) => o.value === value))
  })
</script>

<Popover bind:open>
  {#snippet trigger()}
    <button type="button" class={['sel input', { mono }]} {disabled} onclick={() => (open = !open)} onkeydown={key}
      aria-expanded={open} aria-label={label ? `${label}: ${current?.label ?? placeholder}` : null}>
      {#if current?.icon}<current.icon size={15} />{/if}
      <span class={['val', { ph: !current }]}>{current?.label ?? placeholder}</span>
      <ChevronDown size={15} class="chev" />
    </button>
  {/snippet}
  {#if options.length > 8}
    <!-- svelte-ignore a11y_autofocus -->
    <div class="pop-search"><input class="input search" placeholder={t('Search…')} bind:value={query} onkeydown={key} autofocus /></div>
  {/if}
  {#each filtered as o, i}<!-- no key: logo.png and logo.jpg have the same value -->
    <button
      type="button" class={['opt', { on: o.value === value, active: i === active }]}
      onclick={() => pick(o)} onmouseenter={() => (active = i)}
    >
      {#if o.icon}<o.icon size={15} />{/if}
      <span class="txt"><span class={{ mono }}>{o.label}</span>{#if o.hint}<small>{o.hint}</small>{/if}</span>
      {#if o.value === value}<Check size={14} />{/if}
    </button>
  {:else}
    <div class="none">{t('No matches')}</div>
  {/each}
</Popover>

<style>
  .sel { display: flex; align-items: center; gap: 0.5rem; cursor: pointer; text-align: left; }
  .sel:disabled { opacity: 0.5; cursor: default; }
  .val { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ph { color: var(--placeholder); }
  .sel :global(.chev) { color: var(--muted); flex: none; }
  .search { width: 100%; height: 2rem; }
  .opt {
    display: flex; align-items: center; gap: 0.55rem; width: 100%; padding: 0.45rem 0.6rem;
    background: none; border: 0; border-radius: 4px; color: var(--text-2); font: inherit; font-size: 0.88rem;
    cursor: pointer; text-align: left;
  }
  .opt.active { background: var(--panel-3); color: var(--text); }
  .opt.on { color: var(--amber); }
  .txt { flex: 1; display: grid; }
  .txt small { color: var(--muted); font-size: 0.75rem; }
  .none { padding: 0.6rem; color: var(--muted); font-size: 0.85rem; }
</style>
