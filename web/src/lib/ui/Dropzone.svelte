<script>
  // Drag files here or click to choose. onfiles receives a FileList/array.
  import { Upload } from '@lucide/svelte'
  import { t } from '../i18n.js'

  let { accept = '', multiple = true, onfiles, text = t('Drag files here or click'), hint = '' } = $props()
  let over = $state(false)
  let input = $state()
</script>

<button
  type="button" class={['drop', { over }]} onclick={() => input.click()}
  ondragover={(e) => { e.preventDefault(); over = true }}
  ondragleave={() => (over = false)}
  ondrop={(e) => { e.preventDefault(); over = false; onfiles?.([...e.dataTransfer.files]) }}
>
  <Upload size={20} />
  <span>{text}</span>
  {#if hint}<small>{hint}</small>{/if}
</button>
<input bind:this={input} type="file" hidden {accept} {multiple} onchange={(e) => { onfiles?.([...e.target.files]); e.target.value = '' }} />

<style>
  .drop {
    display: grid; justify-items: center; gap: 0.3rem; width: 100%; padding: 1.3rem; cursor: pointer;
    color: var(--muted); background: repeating-linear-gradient(-45deg, transparent 0 10px, rgba(255, 255, 255, 0.012) 10px 20px);
    border: 1px dashed var(--line-2); border-radius: var(--radius); font: inherit; transition: all 0.15s;
  }
  .drop:hover, .drop.over { color: var(--amber); border-color: var(--amber); background-color: var(--amber-dim); }
  span { font-family: var(--font-display); letter-spacing: 0.04em; }
  small { font-size: 0.78rem; }
</style>
