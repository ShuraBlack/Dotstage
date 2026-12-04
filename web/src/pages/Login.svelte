<script>
  import { ArrowRight, KeyRound } from '@lucide/svelte'
  import { api } from '../lib/api.js'
  import { t } from '../lib/i18n.js'
  import { attempt, notify, session } from '../lib/state.svelte.js'

  let { onDone } = $props()
  let password = $state('')
  let repeat = $state('')
  let busy = $state(false)
  const setup = $derived(session.setupNeeded)

  // 5x5 dot font for the logo: P Y X E L
  const LETTERS = {
    P: ['11110', '10001', '11110', '10000', '10000'],
    Y: ['10001', '01010', '00100', '00100', '00100'],
    X: ['10001', '01010', '00100', '01010', '10001'],
    E: ['11111', '10000', '11110', '10000', '11111'],
    L: ['10000', '10000', '10000', '10000', '11111'],
  }
  const dots = [...'PYXEL'].flatMap((ch, li) =>
    LETTERS[ch].flatMap((row, y) => [...row].map((on, x) => ({ on: on === '1', x: li * 6 + x, y }))),
  )

  async function submit(e) {
    e.preventDefault()
    if (setup && password !== repeat) return notify(t('Passwords do not match'), true)
    busy = true
    await attempt(async () => {
      await api(setup ? '/setup' : '/login', { method: 'POST', body: { password } })
      await onDone()
    })
    busy = false
  }
</script>

<div class="wrap">
  <div class="logo" aria-label="Pyxel">
    {#each dots as d}
      <i class:on={d.on} style:grid-column={d.x + 1} style:grid-row={d.y + 1} style:--d="{(d.x * 40 + d.y * 25)}ms"></i>
    {/each}
  </div>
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
</div>

<style>
  .wrap { min-height: 100vh; display: grid; place-content: center; justify-items: center; gap: 2.2rem; padding: 1rem; }
  .logo { display: grid; grid-template-columns: repeat(29, 11px); grid-template-rows: repeat(5, 11px); gap: 4px; }
  .logo i { width: 11px; height: 11px; border-radius: 50%; background: #1c1f24; }
  .logo i.on { background: var(--amber); box-shadow: 0 0 10px var(--amber); animation: light 0.6s var(--d) both; }
  @keyframes light { from { background: #1c1f24; box-shadow: none; } }
  .card { width: min(24rem, 92vw); }
  .panel-body { display: grid; gap: 0.9rem; }
  .panel-body p { margin: 0; }
  .field { display: grid; gap: 0.35rem; }
  .small { display: flex; align-items: center; gap: 0.35rem; font-size: 0.82rem; }
  .go { height: 2.6rem; }
  @media (max-width: 480px) {
    .logo { grid-template-columns: repeat(29, 7px); grid-template-rows: repeat(5, 7px); gap: 3px; }
    .logo i { width: 7px; height: 7px; }
  }
</style>
