<script>
  // Dialog: put one scene at the end of a playlist.
  import { Check, Plus } from '@lucide/svelte'
  import { api } from './api.js'
  import { t } from './i18n.js'
  import { attempt, confirmDialog } from './state.svelte.js'
  import Modal from './ui/Modal.svelte'

  /** id: the scene, null = closed; lists: the answer of GET /api/playlists, reloaded after adding */
  let { id = $bindable(null), name, lists = $bindable() } = $props()
  let busy = $state(false)

  async function add(p) {
    if (!p.count && !(await confirmDialog({
      title: t('Add to the empty playlist?'), confirm: t('Add'),
      text: t('"{name}" is empty and therefore plays all scenes. Afterwards it only plays the ones you added.', { name: p.name }),
    }))) return
    busy = true
    await attempt(async () => {
      const url = `/playlists/${encodeURIComponent(p.id)}`
      const list = await api(url) // as it is now: it may have changed elsewhere
      await api(url, { method: 'PUT', body: { ...list, items: [...list.items, { scene: id, duration: null }] } })
      lists = await api('/playlists')
    }, t('Added to "{name}"', { name: p.name }))
    busy = false
  }
</script>

<Modal open={id !== null} title={t('Add to playlist')} width="28rem" onclose={() => (id = null)}>
  <p class="scene">{name}</p>
  {#each lists?.playlists ?? [] as p (p.id)}
    <div class="row">
      <span class="name">{p.name}</span>
      {#if p.id === lists.active}<span class="chip green">{t('playing')}</span>{/if}
      <span class="spacer"></span>
      {#if p.scenes.includes(id)}
        <span class="in"><Check size={14} /> {t('in the playlist')}</span>
      {:else}
        <button class="btn sm" disabled={busy} aria-label={t('Add to "{name}"', { name: p.name })} onclick={() => add(p)}><Plus size={14} /> {t('Add')}</button>
      {/if}
    </div>
  {/each}
</Modal>

<style>
  .scene { margin: 0 0 0.6rem; color: var(--text); font: 600 1rem var(--font-display); overflow-wrap: anywhere; }
  .row { display: flex; align-items: center; gap: 0.6rem; min-height: 3rem; border-top: 1px solid var(--line); }
  .name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .spacer { flex: 1; }
  .in { display: inline-flex; align-items: center; gap: 0.3rem; flex: none; color: var(--muted); font-size: 0.85rem; }
</style>
