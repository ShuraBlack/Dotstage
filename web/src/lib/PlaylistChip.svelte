<script>
  // Which playlists a scene is in, as a button to add it to one (AddToPlaylist).
  import { ListChecks, ListPlus } from '@lucide/svelte'
  import { t } from './i18n.js'

  /** lists: the answer of GET /api/playlists, null until it is there */
  let { id, lists, onclick } = $props()
  const names = $derived((lists?.playlists ?? []).filter((p) => p.scenes.includes(id)).map((p) => p.name))
</script>

{#if lists}
  <button type="button" class={['chip', { none: !names.length }]} {onclick} aria-haspopup="dialog"
    title={names.length ? t('In: {names}', { names: names.join(', ') }) : t('Not in a playlist yet. Click to add it.')}>
    {#if names.length}<ListChecks size={12} />{:else}<ListPlus size={12} />{/if}
    <span>{names.length > 1 ? t('{n} playlists', { n: names.length }) : (names[0] ?? 'Playlist')}</span>
  </button>
{/if}

<style>
  button { max-width: 11rem; cursor: pointer; }
  button:hover, button:focus-visible { outline: none; border-color: var(--amber); color: var(--amber); }
  .none { border-style: dashed; background: none; color: var(--muted); }
  button > :global(svg) { flex: none; }
  span { overflow: hidden; text-overflow: ellipsis; }
</style>
