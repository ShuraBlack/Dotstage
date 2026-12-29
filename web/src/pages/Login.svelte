<script>
  import { ArrowRight, KeyRound } from '@lucide/svelte'
  import WifiPanel from '../lib/WifiPanel.svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import { attempt, notify, session } from '../lib/state.svelte.js'

  let { onDone } = $props()
  let password = $state('')
  let repeat = $state('')
  let busy = $state(false)
  let wifiStep = $state(false)  // initial setup, after the password: Wi-Fi, then System (matrix hardware)
  const setup = $derived(session.setupNeeded)

  // 5x5 dot font of the logo, same as docs/brand/dotstage-wordmark.svg
  const LETTERS = {
    D: ['11110', '10001', '10001', '10001', '11110'],
    O: ['01110', '10001', '10001', '10001', '01110'],
    T: ['11111', '00100', '00100', '00100', '00100'],
    S: ['01111', '10000', '01110', '00001', '11110'],
    A: ['01110', '10001', '11111', '10001', '10001'],
    G: ['01111', '10000', '10011', '10001', '01111'],
    E: ['11111', '10000', '11110', '10000', '11111'],
  }
  const dots = [...'DOTSTAGE'].flatMap((ch, li) =>
    LETTERS[ch].flatMap((row, y) => [...row].map((on, x) => ({ on: on === '1', x: li * 6 + x, y }))),
  )

  async function submit(e) {
    e.preventDefault()
    if (setup && password !== repeat) return notify(t('Passwords do not match'), true)
    busy = true
    await attempt(async () => {
      await api(setup ? '/setup' : '/login', { method: 'POST', body: { password } })
      if (setup) wifiStep = true
      else await onDone()
    })
    busy = false
  }

  function finish() {
    location.hash = '#/settings'
    onDone()
  }
</script>

<div class="wrap">
  <div class="logo" aria-label="Dotstage">
    {#each dots as d}
      <i class={{ on: d.on }} style:grid-column={d.x + 1} style:grid-row={d.y + 1} style:--d="{(d.x * 25 + d.y * 25)}ms"></i>
    {/each}
  </div>
  {#if wifiStep}
    <div class="panel card wide">
      <div class="panel-head"><span class="label">{t('Initial setup')} · {t('Wi-Fi')}</span></div>
      <div class="panel-body">
        <p class="dim">{t('Optional: add the Wi-Fi Dotstage should use. Next you set the size of your panels.')}</p>
        <WifiPanel />
        <button class="btn primary go" onclick={finish}>{t('Next')} <ArrowRight size={16} /></button>
      </div>
    </div>
  {:else}
  <form class="panel card" onsubmit={submit}>
    <div class="panel-head"><span class="label">{setup ? t('Initial setup') : t('Log in')}</span></div>
    <div class="panel-body">
      <p class="dim">
        {setup ? t('Set an admin password. It protects your scenes, mods and settings.') : t('Welcome back.')}
      </p>
      <label class="field">
        <span class="label">{t('Password')}</span>
        <!-- svelte-ignore a11y_autofocus -->
        <input class="input" type="password" bind:value={password} autofocus
          autocomplete={setup ? 'new-password' : 'current-password'} />
      </label>
      {#if setup}
        <label class="field">
          <span class="label">{t('Repeat')}</span>
          <input class="input" type="password" bind:value={repeat} autocomplete="new-password" />
        </label>
        <p class="muted small"><KeyRound size={13} /> {t('At least 6 characters.')}</p>
      {/if}
      <button class="btn primary go" disabled={busy || password.length < (setup ? 6 : 1)}>
        {setup ? t('Set password') : t('Log in')} <ArrowRight size={16} />
      </button>
    </div>
  </form>
  {/if}
</div>

<style>
  .wrap { min-height: 100vh; display: grid; place-content: center; justify-items: center; gap: 2.2rem; padding: 1rem; }
  /* 47 dot columns: the dot size follows the screen width, at most 9 px */
  .logo { --s: min(9px, calc((100vw - 2rem) / 62.4)); display: grid; gap: calc(var(--s) / 3);
    grid-template-columns: repeat(47, var(--s)); grid-template-rows: repeat(5, var(--s)); }
  .logo i { width: var(--s); height: var(--s); border-radius: 50%; background: #1c1f24; }
  .logo i.on { background: var(--amber); box-shadow: 0 0 var(--s) var(--amber); animation: light 0.6s var(--d) both; }
  @keyframes light { from { background: #1c1f24; box-shadow: none; } }
  .card { width: min(24rem, 92vw); }
  .card.wide { width: min(40rem, 92vw); }
  .panel-body { display: grid; gap: 0.9rem; }
  .panel-body p { margin: 0; }
  .field { display: grid; gap: 0.35rem; }
  .small { display: flex; align-items: center; gap: 0.35rem; font-size: 0.82rem; }
  .go { height: 2.6rem; }
</style>
