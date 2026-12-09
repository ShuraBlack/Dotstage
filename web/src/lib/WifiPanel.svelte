<script>
  // System → Wi-Fi: state, saved networks, adding one (scan or by hand) and the setup hotspot.
  // show_ip / wifi_hotspot live in the settings object and are saved with the page's Save button.
  import { Plug, RefreshCw, Trash, Wifi } from '@lucide/svelte'
  import { api } from './api.js'
  import { t } from './i18n.js'
  import { attempt, confirmDialog } from './state.svelte.js'
  import Toggle from './ui/Toggle.svelte'

  let { settings } = $props()
  let info = $state(null)
  let found = $state([])
  let scanning = $state(false)
  let ssid = $state('')
  let password = $state('')

  const load = async () => { info = await api('/wifi') }
  $effect(() => {
    load()
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  })

  async function scan() {
    scanning = true
    found = (await attempt(() => api('/wifi/scan'))) || []
    scanning = false
  }

  // the browser may lose the Pi right after this: when switching from the hotspot, or to another network
  const leaving = () => t('Dotstage switches networks now. The matrix shows the new address; open it there.')

  async function add(e) {
    e.preventDefault()
    if (await attempt(() => api('/wifi', { method: 'POST', body: { ssid, password, connect: true } }), leaving())) {
      ssid = password = ''
      load()
    }
  }
  const connect = (name) => attempt(() => api(`/wifi/${encodeURIComponent(name)}/connect`, { method: 'POST' }), leaving())
  async function remove(name) {
    if (!(await confirmDialog({ title: t('Forget network?'), text: t('Dotstage will no longer join "{name}" by itself.', { name }), confirm: t('Forget'), danger: true }))) return
    if (await attempt(() => api(`/wifi/${encodeURIComponent(name)}`, { method: 'DELETE' }), t('Forgotten'))) load()
  }

  const pick = (n) => { ssid = n.ssid; password = '' }
  const st = $derived(info?.status)
  const pwOk = $derived(password === '' || (password.length >= 8 && password.length <= 63))
</script>

<div class="grid">
  {#if info && !info.available}
    <p class="note">{t('Managing Wi-Fi needs NetworkManager, as on Raspberry Pi OS Bookworm or newer. Not available here.')}</p>
  {:else if st}
    <p class="dim">
      <span class="led-dot" class:on={st.mode === 'wifi' || st.mode === 'ethernet'} class:warn={st.mode === 'hotspot'}></span>
      {#if st.mode === 'wifi'}{t('Connected to {name}', { name: st.ssid })} · <span class="mono">{st.ip}</span>
      {:else if st.mode === 'ethernet'}{t('Connected by cable')} · <span class="mono">{st.ip}</span>
      {:else if st.mode === 'hotspot'}{t('Setup hotspot is on')}
      {:else}{t('No network')}{/if}
    </p>
    {#if info.error}<p class="err">{info.error}</p>{/if}

    {#if info.saved.length}
      <span class="label">{t('Saved networks')}</span>
      {#each info.saved as n (n.name)}
        <div class="net">
          <Wifi size={15} />
          <span class="grow">{n.name}</span>
          {#if st.ssid === n.name}<span class="chip green">{t('connected')}</span>
          {:else}<button class="btn sm" onclick={() => connect(n.name)}><Plug size={13} /> {t('Connect')}</button>{/if}
          <button class="btn icon sm ghost" title={t('Forget')} onclick={() => remove(n.name)}><Trash size={14} /></button>
        </div>
      {/each}
    {/if}

    <span class="label">{t('Add network')}</span>
    <div class="row">
      <button class="btn sm" disabled={scanning} onclick={scan}><RefreshCw size={13} /> {scanning ? t('Searching…') : t('Search networks')}</button>
      {#each found as n (n.ssid)}
        <button class="chip pick" class:sel={ssid === n.ssid} onclick={() => pick(n)}>{n.ssid} <span class="muted">{n.signal}%{n.open ? '' : ' 🔒'}</span></button>
      {/each}
    </div>
    <form class="add" onsubmit={add}>
      <input class="input" placeholder={t('Network name (SSID)')} bind:value={ssid} maxlength="32" />
      <input class="input" type="password" placeholder={t('Password (empty for open networks)')} bind:value={password} autocomplete="off" />
      <button class="btn primary" disabled={!ssid.trim() || !pwOk}>{t('Save and connect')}</button>
    </form>
    {#if !pwOk}<p class="err">{t('Wi-Fi passwords have 8 to 63 characters.')}</p>{/if}
  {/if}

  {#if settings}<!-- not in the initial setup: these are saved with the System page -->
  <div class="opt">
    <Toggle bind:checked={settings.show_ip} label={t('Show the IP address')} />
    <div><strong>{t('Show the IP address')}</strong><p class="note">{t('For a few seconds on the matrix after a reboot and when the network changes.')}</p></div>
  </div>
  <div class="opt">
    <Toggle bind:checked={settings.wifi_hotspot} label={t('Setup hotspot')} />
    <div>
      <strong>{t('Setup hotspot')}</strong>
      <p class="note">{t('If no known network is in reach for a minute, Dotstage opens its own Wi-Fi and shows a QR code to join it on the matrix. Then open http://10.42.0.1 and pick the network here. With nobody on it, Dotstage tries the known networks again every 5 minutes.')}</p>
      {#if info?.available && info.hotspot}
        <p class="note">{t('Name')}: <span class="mono">{info.hotspot.ssid}</span> · {t('Password')}: <span class="mono">{info.hotspot.password}</span></p>
      {/if}
    </div>
  </div>
  {/if}
</div>

<style>
  .grid { display: grid; gap: 0.7rem; }
  .note { margin: 0; color: var(--muted); font-size: 0.86rem; }
  .dim { margin: 0; display: flex; align-items: center; gap: 0.5rem; }
  .err { margin: 0; color: var(--red); }
  .net { display: flex; align-items: center; gap: 0.6rem; padding: 0.4rem 0; border-top: 1px solid var(--line); color: var(--text-2); }
  .grow { flex: 1; min-width: 0; }
  .row { display: flex; gap: 0.4rem; flex-wrap: wrap; align-items: center; }
  .pick { cursor: pointer; }
  .pick.sel { color: var(--amber); border-color: var(--amber); }
  .add { display: grid; grid-template-columns: 1fr 1fr auto; gap: 0.5rem; }
  .opt { display: flex; gap: 0.8rem; align-items: flex-start; padding-top: 0.7rem; border-top: 1px solid var(--line); }
  .opt strong { color: var(--text); }
  @media (max-width: 640px) { .add { grid-template-columns: 1fr; } }
</style>
