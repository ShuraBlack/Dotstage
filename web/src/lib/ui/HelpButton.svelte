<script>
  import { BookOpen, CircleQuestionMark } from '@lucide/svelte'
  import { load, render, section } from '../docs.js'
  import { t } from '../i18n.js'
  import Modal from './Modal.svelte'

  let { doc } = $props() // "using/web-interface.md#playlist": that section; without anchor the whole page

  let open = $state(false)
  let title = $state('')
  let html = $state('')

  async function show() {
    const [path, anchor] = doc.split('#')
    const part = section(await load(path), anchor)
    title = part.title
    html = render(part.md, path)
    open = true
  }
</script>

<button type="button" class="btn icon sm ghost help" onclick={show} title={t('Help')} aria-label={t('Help')}>
  <CircleQuestionMark size={17} />
</button>

<Modal bind:open {title} width="48rem">
  <div class="doc">{@html html}</div>
  {#snippet footer()}
    <a class="btn sm" href="#/help/{doc}" onclick={() => (open = false)}><BookOpen size={14} /> {t('Open in the help')}</a>
  {/snippet}
</Modal>

<style>
  .help { vertical-align: middle; color: var(--muted); }
  .help:hover { color: var(--amber); }
</style>
