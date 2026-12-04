<script>
  import { api } from '../lib/api.js'
  import { attempt, session } from '../lib/state.svelte.js'

  let { onDone } = $props()
  let password = $state('')
  let repeat = $state('')
  let busy = $state(false)
  const setup = $derived(session.setupNeeded)

  async function submit(e) {
    e.preventDefault()
    if (setup && password !== repeat) return attempt(async () => { throw new Error('Passwörter stimmen nicht überein') })
    busy = true
    await attempt(async () => {
      await api(setup ? '/setup' : '/login', { method: 'POST', body: { password } })
      await onDone()
    })
    busy = false
  }
</script>

<form class="card login" onsubmit={submit}>
  <h1><span>▦</span> Pyxel</h1>
  <p class="muted">{setup ? 'Erster Start: Admin-Passwort festlegen.' : 'Bitte anmelden.'}</p>
  <!-- svelte-ignore a11y_autofocus -->
  <input type="password" placeholder="Passwort" bind:value={password} autofocus autocomplete={setup ? 'new-password' : 'current-password'} />
  {#if setup}<input type="password" placeholder="Wiederholen" bind:value={repeat} autocomplete="new-password" />{/if}
  <button disabled={busy || !password}>{setup ? 'Festlegen' : 'Anmelden'}</button>
</form>

<style>
  .login { max-width: 22rem; margin: 18vh auto; display: grid; gap: 0.7rem; }
  h1 span { color: var(--accent); }
  p { margin: 0; }
</style>
