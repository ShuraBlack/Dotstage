<script>
  import {
    BookOpen, Ellipsis, Image, Layers, LayoutDashboard, ListOrdered, LogOut, Play, Puzzle, RotateCw, Settings, SkipBack, SkipForward, Sun, Zap,
  } from '@lucide/svelte'
  import { fly } from 'svelte/transition'
  import { api } from './lib/api.js'
  import { attempt, catalog, confirmDialog, dialog, leave, loadCatalog, restartDotstage, session, setSchedule, toasts, waitForRestart } from './lib/state.svelte.js'
  import { focus } from './lib/util.js'
  import Modal from './lib/ui/Modal.svelte'

  let barH = $state(0) // sticky toolbars sit right below the top bar, whose height wraps on phones
  $effect(() => document.documentElement.style.setProperty('--bar-h', `${barH}px`))
  import Popover from './lib/ui/Popover.svelte'
  import Segmented from './lib/ui/Segmented.svelte'
  import Slider from './lib/ui/Slider.svelte'
  import Toggle from './lib/ui/Toggle.svelte'
  import Login from './pages/Login.svelte'
  import Dashboard from './pages/Dashboard.svelte'
  import Scenes from './pages/Scenes.svelte'
  import SceneEditor from './pages/SceneEditor.svelte'
  import Playlist from './pages/Playlist.svelte'
  import Services from './pages/Services.svelte'
  import Assets from './pages/Assets.svelte'
  import Mods from './pages/Mods.svelte'
  import Settings_ from './pages/Settings.svelte'
  import Help from './pages/Help.svelte'
  import { lang, setLang, t } from './lib/i18n.js'
  import { appsOf, modMeta } from './lib/meta.js'

  const isActive = (href) => route === href || (href !== '/' && route.startsWith(href))
  let moreOpen = $state(false) // phones: the pages after the fourth
  let route = $state(location.hash.slice(1) || '/')
  let ready = $state(false)
  let brightOpen = $state(false)
  let brightness = $state(80)
  let countdown = $state(null)
  // logged in once: an expired session shows the login over the app, so the open editor keeps its changes
  let shown = $state(false)
  $effect(() => { if (session.loggedIn) shown = true })

  const nav = [
    ['/', t('Overview'), LayoutDashboard],
    ['/scenes', t('Scenes'), Layers],
    ['/playlist', 'Playlist', ListOrdered],
    ['/services', 'Services', Zap],
    ['/assets', 'Assets', Image],
    ['/mods', 'Mods', Puzzle],
    ['/settings', 'System', Settings],
    ['/help', t('Help'), BookOpen],
  ]

  let misses = 0 // status requests in a row without an answer; one alone is no outage
  async function refreshStatus(full = false) {
    try {
      const s = await api('/status', { signal: AbortSignal.timeout(5000) })
      misses = 0
      session.offline = false
      session.status = s
      session.setupNeeded = s.setup_needed
      session.loggedIn = s.logged_in
      if (!brightOpen) brightness = s.display.brightness
      countdown = s.remaining
      if (s.logged_in && full) await loadCatalog(api)
    } catch {
      session.offline = ++misses > 1 // keep the last state
    }
    ready = true
  }

  $effect(() => {
    const target = () => location.hash.slice(1) || '/'
    const system = (r) => r.startsWith('/settings') // its tabs share one form: nothing is lost between them
    const onHash = async () => {
      if (target() !== route && !(system(target()) && system(route)) && leave.dirty?.() && !(await confirmDialog({
        title: t('Discard changes?'), text: t('There are unsaved changes on this page.'), confirm: t('Discard'), danger: true,
      }))) history.replaceState(null, '', `#${route}`) // stay; fires no hashchange
      route = target()
    }
    addEventListener('hashchange', onHash)
    refreshStatus(true)
    const poll = setInterval(() => session.loggedIn && !document.hidden && refreshStatus(), 3000) // hidden tabs don't count as open (web_brightness)
    const tick = setInterval(() => countdown !== null && (countdown = Math.max(0, countdown - 1)), 1000)
    return () => {
      removeEventListener('hashchange', onHash)
      clearInterval(poll)
      clearInterval(tick)
    }
  })

  async function logout() {
    await api('/logout', { method: 'POST' })
    shown = false
    session.loggedIn = false
  }

  async function skip(to) { // 'next' or 'previous'
    if (!(await attempt(() => api(`/${to}`, { method: 'POST' })))) return
    await new Promise((r) => setTimeout(r, 150)) // the matrix switches with its next frame
    refreshStatus()
  }

  let pending
  function setBrightness(v) {
    clearTimeout(pending)
    pending = setTimeout(() => attempt(() => api('/brightness', { method: 'POST', body: { value: v } })), 120)
  }

  function closeDialog(result) {
    dialog.open = false
    dialog.resolve?.(dialog.kind === 'prompt' ? (result ? dialog.value : null) : result)
  }

  const sceneId = $derived(route.startsWith('/scenes/') ? decodeURIComponent(route.slice(8)) : null)
  const st = $derived(session.status)
  const editing = $derived(sceneId !== null)
  const apps = $derived(appsOf(catalog.mods))
</script>


<svelte:head>
  <title>{session.loggedIn ? [sceneId, nav.findLast(([href]) => isActive(href))?.[1], 'Dotstage'].filter(Boolean).join(' · ') : 'Dotstage'}</title>
</svelte:head>

{#if !ready}
  <div class="boot"><span class="led-dot warn pulse"></span><span class="label">{t('Dotstage is starting…')}</span></div>
{:else if !session.loggedIn && !shown}
  <Login onDone={() => refreshStatus(true)} />
{:else}
  {#if !session.loggedIn}
    <div class="relogin"><Login onDone={() => refreshStatus()} /></div>
  {/if}
  <div class={['shell', { editing }]} inert={!!session.restarting}>
    <aside class="side">
      <a class="brand" href="#/">
        <span class="logo" aria-hidden="true">{#each Array(9) as _, i}<i style:--d="{(i * 137) % 900}ms"></i>{/each}</span>
        <span class="word">DOTSTAGE</span>
      </a>
      <nav>
        {#each nav as [href, label, Icon], i}
          <a href={'#' + href} class={{ active: isActive(href), rest: i > 3 }}><Icon size={18} /><span>{label}</span></a>
        {/each}
        <div class="more">
          <Popover bind:open={moreOpen} align="right" width="11rem">
            {#snippet trigger()}
              <button type="button" class={{ active: nav.slice(4).some(([href]) => isActive(href)) }} aria-expanded={moreOpen} onclick={() => (moreOpen = !moreOpen)}>
                <Ellipsis size={18} /><span>{t('More…')}</span>
              </button>
            {/snippet}
            {#each nav.slice(4) as [href, label, Icon] (href)}
              <a href={'#' + href} class={['moreitem', { active: isActive(href) }]} onclick={() => (moreOpen = false)}><Icon size={18} /> {label}</a>
            {/each}
          </Popover>
        </div>
      </nav>
      {#if apps.length}
        <nav class="apps">
          <span class="label">Apps</span>
          {#each apps as m (m.name)}
            {const meta = $derived(modMeta(m.name))}
            <a href={m.page} title={meta.page}><meta.icon size={18} /><span>{meta.app}</span></a>
          {/each}
        </nav>
      {/if}
      <div class="side-foot">
        <div class="mono dim">{st?.display.backend === 'preview' ? t('Preview mode') : 'Matrix'} · {st?.display.width}×{st?.display.height}</div>
        <div class="mono muted">v{st?.version}</div>
        <a class="mono gh" href="https://github.com/ShuraBlack/Dotstage" target="_blank" rel="noopener noreferrer" title="GitHub">
          <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>
          by ShuraBlack
        </a>
        <div class="lang" title={t('Language')}>
          <Segmented size="sm" value={lang} onchange={setLang}
            options={[{ value: 'en', label: 'EN', title: 'English' }, { value: 'de', label: 'DE', title: 'Deutsch' }]} />
        </div>
        <button class="btn ghost sm" onclick={logout}><LogOut size={14} /> {t('Log out')}</button>
      </div>
    </aside>

    <div class="main">
      <header class="bar" bind:clientHeight={barH}>
        <span class={['live', { offline: session.offline }]} role="status">
          <span class={['led-dot', session.offline ? 'err' : 'on pulse']}></span><span class="label">{session.offline ? t('No connection') : 'Live'}</span>
        </span>
        <span class="now">
          <span class="label">{t('Now')}</span>
          {#if !st?.live_edit}<span class="mono sname">{st?.current_name ?? st?.current ?? '–'}</span>{/if}
          {#if st?.pinned}
            <span class="chip amber">{t('pinned')}</span>
            <button class="btn sm ghost resume" title={t('Unpin and continue the playlist')}
              onclick={async () => { await attempt(() => api('/unpin', { method: 'POST' })); session.status = await api('/status') }}>
              <Play size={13} /> {t('Resume playlist')}
            </button>
          {/if}
          {#if st?.overlay}<span class="chip amber">Overlay</span>{/if}
          {#if st?.live_edit}<span class="chip live-chip">{t('Live edit')}</span>{/if}
        </span>
        {#if st?.next && !st?.pinned && !st?.live_edit && !session.offline}
          <span class="skip">
            <button class="btn icon sm ghost" title={t('Previous scene')} aria-label={t('Previous scene')} disabled={st.overlay}
              onclick={() => skip('previous')}><SkipBack size={14} /></button>
            <button class="btn sm ghost next" title={t('Next scene: {name}', { name: st.next_name ?? st.next })}
              aria-label={t('Next scene: {name}', { name: st.next_name ?? st.next })} disabled={st.overlay} onclick={() => skip('next')}>
              <SkipForward size={14} />
              <span class="mono dim sname">{st.next_name ?? st.next}</span>
              {#if countdown !== null}<span class="mono muted secs">{Math.ceil(countdown)}s</span>{/if}
            </button>
          </span>
        {/if}
        <span class="spacer"></span>
        <Popover bind:open={brightOpen} width="16rem" align="right">
          {#snippet trigger()}
            <button class="btn ghost sm" onclick={() => (brightOpen = !brightOpen)} title={t('Brightness')}>
              <Sun size={15} /><span class="mono">{brightness}%</span>
            </button>
          {/snippet}
          <div class="bright">
            <span class="label">{t('Brightness')}</span>
            <Slider bind:value={brightness} min={1} max={100} unit="%" oninput={setBrightness} />
            <div class="sched" title={t('Brightness and playlists by time of day. Off: the normal brightness and playlist, around the clock.')}>
              <span class="label">{t('Schedule')}</span>
              <Toggle checked={st?.schedule_on ?? true} onchange={(on) => setSchedule(api, on)} label={t('Schedule')} />
            </div>
          </div>
        </Popover>
      </header>

      {#if st?.restart_required}
        <div class="banner restart" transition:fly={{ y: -6 }}>
          <RotateCw size={16} />
          <span class="grow">{t('Some changes (hardware, server, mods) only take effect after a restart.')}</span>
          <button class="btn primary sm" onclick={() => restartDotstage(api)}>{t('Restart now')}</button>
        </div>
      {/if}

      <main class={{ full: editing }}>
        {#if sceneId !== null}
          {#key sceneId}<SceneEditor id={sceneId} />{/key}
        {:else if route === '/scenes'}
          <Scenes />
        {:else if route === '/playlist'}
          <Playlist />
        {:else if route === '/services' || route.startsWith('/services/')}
          <Services path={route} />
        {:else if route === '/assets'}
          <Assets />
        {:else if route === '/mods'}
          <Mods />
        {:else if route === '/settings' || route.startsWith('/settings/')}
          <Settings_ path={route} onlogout={logout} />
        {:else if route === '/help' || route.startsWith('/help/')}
          <Help path={route.slice(6)} />
        {:else}
          <Dashboard />
        {/if}
      </main>
    </div>
  </div>
{/if}

{#if session.restarting}
  <div class="relogin restarting" role="alert">
    {#if session.restarting === 'busy'}
      <span class="led-dot warn pulse"></span>
      <strong>{t('Dotstage is restarting…')}</strong>
      <span class="muted">{t('The page reloads by itself as soon as it is back.')}</span>
    {:else}
      <span class="led-dot err"></span>
      <strong>{t('Dotstage does not answer')}</strong>
      <span class="muted">{t('The restart takes longer than usual. Check the power and network of the Pi.')}</span>
      <span class="row">
        <button class="btn ghost" onclick={() => (session.restarting = '')}>{t('Close')}</button>
        <button class="btn primary" onclick={waitForRestart}>{t('Try again')}</button>
      </span>
    {/if}
  </div>
{/if}

<Modal bind:open={dialog.open} title={dialog.title} width="26rem" onclose={() => dialog.resolve?.(dialog.kind === 'prompt' ? null : false)}>
  {#if dialog.text}<p class="dtext">{dialog.text}</p>{/if}
  {#if dialog.kind === 'prompt'}
    <input class="input" bind:value={dialog.value} placeholder={dialog.placeholder} {@attach focus}
      onkeydown={(e) => e.key === 'Enter' && closeDialog(true)} />
  {/if}
  {#snippet footer()}
    <button class="btn ghost" onclick={() => closeDialog(false)}>{t('Cancel')}</button>
    <button class={['btn', { primary: !dialog.danger, danger: dialog.danger }]} onclick={() => closeDialog(true)}>{dialog.confirm}</button>
  {/snippet}
</Modal>

<div class="toasts" role="status">
  {#each toasts as toast (toast.id)}
    <div class={['toast', { error: toast.error }]} transition:fly={{ x: 30, duration: 180 }}>
      <span class={['led-dot', { on: !toast.error, err: toast.error }]}></span>
      <span>{toast.text}</span>
      {#if toast.action}<button class="btn sm ghost act" onclick={toast.action.run}>{toast.action.label}</button>{/if}
    </div>
  {/each}
</div>

<style>
  .relogin { position: fixed; inset: 0; z-index: 90; overflow: auto; background: rgba(10, 11, 13, 0.94); }
  .restarting { display: grid; place-content: center; justify-items: center; gap: 0.7rem; padding: 1rem; text-align: center; }
  .restarting .row { display: flex; gap: 0.5rem; }
  .boot { height: 100vh; display: grid; place-content: center; justify-items: center; gap: 0.8rem; }
  .shell { display: grid; grid-template-columns: 220px 1fr; min-height: 100vh; }

  .side {
    position: sticky; top: 0; height: 100vh; display: flex; flex-direction: column; gap: 1.4rem;
    padding: 1.2rem 0.9rem; border-right: 1px solid var(--line);
    background: linear-gradient(180deg, #121418, #0d0e11);
  }
  .brand { display: flex; align-items: center; gap: 0.7rem; padding: 0 0.4rem; color: var(--text); }
  .logo { display: grid; grid-template-columns: repeat(3, 7px); gap: 3px; }
  .logo i {
    width: 7px; height: 7px; border-radius: 50%; background: var(--amber); box-shadow: 0 0 6px var(--amber);
    animation: blink 2.6s var(--d) infinite;
  }
  @keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0.25; box-shadow: none; } }
  .word { font: 700 1.25rem var(--font-display); letter-spacing: 0.16em; }
  nav { display: grid; gap: 0.15rem; }
  nav a {
    position: relative; display: flex; align-items: center; gap: 0.75rem; padding: 0.6rem 0.75rem;
    color: var(--text-2); border-radius: var(--radius-sm);
    font: 500 0.92rem var(--font-display); letter-spacing: 0.04em; transition: background 0.15s, color 0.15s;
  }
  nav a:hover { background: var(--panel-2); color: var(--text); }
  nav a.active { background: linear-gradient(90deg, var(--amber-dim), transparent); color: var(--amber); }
  nav a.active::before {
    content: ''; position: absolute; left: -0.9rem; top: 22%; bottom: 22%; width: 3px; border-radius: 0 3px 3px 0;
    background: var(--amber); box-shadow: 0 0 12px var(--amber);
  }
  .more { display: none; }
  .moreitem { display: flex; align-items: center; gap: 0.75rem; padding: 0.75rem; border-radius: 4px; color: var(--text-2); font: 500 0.92rem var(--font-display); letter-spacing: 0.04em; }
  .moreitem.active { background: var(--amber-dim); color: var(--amber); }
  .apps .label { padding: 0 0.75rem 0.3rem; }
  .side-foot { margin-top: auto; display: grid; gap: 0.3rem; padding: 0 0.4rem; font-size: 0.85rem; }
  .side-foot .btn { justify-self: start; margin-top: 0.4rem; }
  .gh { justify-self: start; display: inline-flex; align-items: center; gap: 0.35rem; color: var(--amber); text-shadow: 0 0 6px var(--amber); transition: text-shadow 0.15s; }
  .gh svg { filter: drop-shadow(0 0 4px var(--amber)); }
  .gh:hover { text-shadow: 0 0 10px var(--amber); }
  .side-foot .lang { justify-self: start; margin-top: 0.4rem; }

  .main { min-width: 0; display: flex; flex-direction: column; }
  .bar {
    position: sticky; top: 0; z-index: 20; display: flex; align-items: center; gap: 1.2rem; flex-wrap: wrap;
    padding: 0.55rem 1.6rem; border-bottom: 1px solid var(--line);
    background: rgba(12, 13, 16, 0.85); backdrop-filter: blur(8px);
  }
  .live, .now, .skip { display: flex; align-items: center; gap: 0.5rem; }
  .skip { gap: 0.1rem; }
  .next { font-size: 1rem; font-weight: 400; letter-spacing: normal; text-transform: none; }
  .secs { min-width: 1.6rem; text-align: left; }
  .live .label { color: var(--green); }
  .live.offline .label { color: var(--red); }
  .now .mono { color: var(--text); }
  .sname { max-width: 14rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .spacer { flex: 1; }
  .resume { color: var(--amber); }
  .live-chip { color: var(--green); border-color: rgba(62, 229, 142, 0.45); }
  .sched { display: flex; align-items: center; justify-content: space-between; margin-top: 0.4rem; padding-top: 0.6rem; border-top: 1px solid var(--line); }
  .bright { display: grid; gap: 0.4rem; padding: 0.5rem; }
  .restart { margin: 1rem 1.6rem 0; }
  main { width: 100%; max-width: 1240px; margin: 0 auto; padding: 1.8rem 1.6rem 4rem; }
  main.full { max-width: none; padding: 1rem 1.2rem 1.2rem; }

  .dtext { margin: 0 0 0.8rem; color: var(--text-2); }
  .toasts { position: fixed; right: 1rem; bottom: 1rem; z-index: 80; display: grid; gap: 0.5rem; }
  .toast {
    display: flex; align-items: center; gap: 0.6rem; max-width: 26rem; padding: 0.7rem 0.9rem;
    background: var(--panel-2); border: 1px solid var(--line-2); border-radius: var(--radius-sm);
    box-shadow: 0 14px 30px -10px #000; white-space: pre-line; font-size: 0.9rem;
  }
  .toast .act { margin-left: auto; color: var(--amber); }
  .toast.error { border-color: rgba(255, 93, 82, 0.5); }

  @media (max-width: 860px) {
    .shell { grid-template-columns: 1fr; }
    .side {
      position: fixed; top: auto; bottom: 0; left: 0; right: 0; z-index: 40; height: auto; flex-direction: row;
      padding: 0.35rem; border-right: 0; border-top: 1px solid var(--line);
    }
    .brand, .side-foot, .apps { display: none; }
    nav { display: flex; width: 100%; justify-content: space-around; }
    nav a { flex-direction: column; gap: 0.15rem; padding: 0.4rem 0.1rem; min-width: 0; font-size: 0.62rem; }
    nav a.active::before { display: none; }
    .bar { padding: 0.5rem 1rem; gap: 0.4rem; } /* one line on a 360 px phone */
    .next .mono { display: none; }
    .now .label { display: none; }
    .now .sname { max-width: 6.5rem; }
    main, main.full { padding: 1.2rem 1rem 6rem; }
    .restart { margin: 0.8rem 1rem 0; }
    .toasts { bottom: 4.8rem; }
  }
  @media (max-width: 560px) { /* four pages and "more" instead of eight tiny entries */
    nav a.rest { display: none; }
    .more { display: block; }
    nav a, .more { flex: 1 1 0; }
    nav a, .more button { align-items: center; font-size: 0.68rem; }
    .more button {
      display: flex; flex-direction: column; gap: 0.15rem; width: 100%; padding: 0.4rem 0.1rem; cursor: pointer;
      background: none; border: 0; border-radius: var(--radius-sm); color: var(--text-2);
      font-family: var(--font-display); font-weight: 500; letter-spacing: 0.04em; line-height: normal; /* like the links */
    }
    .more button.active { background: linear-gradient(90deg, var(--amber-dim), transparent); color: var(--amber); }
  }
</style>
