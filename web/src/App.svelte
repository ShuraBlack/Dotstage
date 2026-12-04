<script>
  import { api } from './lib/api.js'
  import { catalog, loadCatalog, session, toast } from './lib/state.svelte.js'
  import Login from './pages/Login.svelte'
  import Dashboard from './pages/Dashboard.svelte'
  import Scenes from './pages/Scenes.svelte'
  import SceneEditor from './pages/SceneEditor.svelte'
  import Playlist from './pages/Playlist.svelte'
  import Services from './pages/Services.svelte'
  import Assets from './pages/Assets.svelte'
  import Settings from './pages/Settings.svelte'
  import Mods from './pages/Mods.svelte'

  let route = $state(location.hash.slice(1) || '/')
  let ready = $state(false)

  const nav = [
    ['/', 'Übersicht'],
    ['/scenes', 'Szenen'],
    ['/playlist', 'Playlist'],
    ['/services', 'Services'],
    ['/assets', 'Assets'],
    ['/mods', 'Mods'],
    ['/settings', 'Einstellungen'],
  ]

  async function refreshStatus() {
    const s = await api('/status')
    session.status = s
    session.setupNeeded = s.setup_needed
    session.loggedIn = s.logged_in
    if (s.logged_in) await loadCatalog(api)
    ready = true
  }

  $effect(() => {
    const onHash = () => (route = location.hash.slice(1) || '/')
    addEventListener('hashchange', onHash)
    refreshStatus()
    return () => removeEventListener('hashchange', onHash)
  })

  async function logout() {
    await api('/logout', { method: 'POST' })
    session.loggedIn = false
  }

  const sceneId = $derived(route.startsWith('/scenes/') ? decodeURIComponent(route.slice(8)) : null)
</script>

<datalist id="dl-fonts">{#each catalog.fontNames as f}<option value={f.replace(/\.(bdf|ttf|otf)$/i, '')}></option>{/each}</datalist>
<datalist id="dl-images">{#each [...catalog.images, ...catalog.videos] as f}<option value={f.replace(/\.\w+$/, '')}></option>{/each}</datalist>

{#if !ready}
  <p class="center">Lade…</p>
{:else if !session.loggedIn}
  <Login onDone={refreshStatus} />
{:else}
  <header>
    <a class="logo" href="#/"><span>▦</span> Pyxel</a>
    <nav>
      {#each nav as [href, label]}
        <a href={'#' + href} class:active={route === href || (href !== '/' && route.startsWith(href))}>{label}</a>
      {/each}
    </nav>
    <button class="ghost" onclick={logout}>Abmelden</button>
  </header>
  <main>
    {#if sceneId !== null}
      {#key sceneId}<SceneEditor id={sceneId} />{/key}
    {:else if route === '/scenes'}
      <Scenes />
    {:else if route === '/playlist'}
      <Playlist />
    {:else if route === '/services'}
      <Services />
    {:else if route === '/assets'}
      <Assets />
    {:else if route === '/mods'}
      <Mods />
    {:else if route === '/settings'}
      <Settings />
    {:else}
      <Dashboard />
    {/if}
  </main>
{/if}

{#if toast.text}
  <div class="toast" class:error={toast.error}>{toast.text}</div>
{/if}

<style>
  header { display: flex; align-items: center; gap: 1.5rem; padding: 0.7rem 1.2rem; border-bottom: 1px solid var(--line); background: var(--panel); flex-wrap: wrap; }
  .logo { font-weight: 700; font-size: 1.15rem; color: var(--text); text-decoration: none; }
  .logo span { color: var(--accent); }
  nav { display: flex; gap: 0.2rem; flex: 1; flex-wrap: wrap; }
  nav a { color: var(--muted); text-decoration: none; padding: 0.35rem 0.7rem; border-radius: 6px; }
  nav a.active, nav a:hover { color: var(--text); background: var(--line); }
  main { max-width: 1100px; margin: 0 auto; padding: 1.2rem; }
  .center { text-align: center; margin-top: 20vh; }
  .toast { position: fixed; bottom: 1rem; right: 1rem; background: var(--panel); border: 1px solid var(--accent); padding: 0.7rem 1rem; border-radius: 8px; white-space: pre-line; max-width: 28rem; z-index: 10; }
  .toast.error { border-color: var(--danger); }
</style>
