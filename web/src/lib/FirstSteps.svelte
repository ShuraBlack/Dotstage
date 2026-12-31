<script>
  // What a new install still needs, on the overview: gone once place, scene and service are there, or
  // when hidden. Only whether the panel's picture is right has to be ticked by hand.
  import { Check, X } from '@lucide/svelte'
  import { api } from './api.js'
  import { t } from './i18n.js'
  import { attempt, session } from './state.svelte.js'
  import HelpButton from './ui/HelpButton.svelte'
  import { SYSTEM_SCENES } from './util.js'

  let { scenes, services } = $props()

  const KEY = 'dotstage.firststeps'
  let mine = $state(JSON.parse(localStorage.getItem(KEY) ?? '{}')) // { panel, hidden }, kept per browser
  function mark(what) {
    mine[what] = true
    localStorage.setItem(KEY, JSON.stringify(mine))
  }

  let place = $state(null) // own place set? null = not known yet
  $effect(() => {
    attempt(async () => {
      const { settings, schema } = await api('/settings')
      place = ['latitude', 'longitude'].some((k) => settings[k] !== schema.properties[k].default)
    })
  })

  const size = $derived(session.status?.display)
  const auto = $derived([
    [place, t('Set your place'), t('For weather, sun times and everything near you'), '#/settings/display/display'],
    [Object.keys(scenes).some((id) => !SYSTEM_SCENES.includes(id)), t('Create your first scene'), t('Pick one of the ready-made templates'), '#/scenes'],
    [services.length > 0, t('Add a service'), t('Live data for your scenes, e.g. the weather'), '#/services'],
  ])
  const steps = $derived([
    [!!mine.panel, t('Check the panel'), t('Set to {w}×{h}. Is the picture complete and are the colors right?', { w: size?.width, h: size?.height }), '#/settings/display/matrix'],
    ...auto,
  ])
</script>

{#if !mine.hidden && place !== null && auto.some(([done]) => !done)}
  <section class="panel">
    <div class="panel-head">
      <span class="label">{t('First steps')}</span>
      <span class="chip">{steps.filter(([done]) => done).length}/{steps.length}</span>
      <HelpButton doc="getting-started/first-steps.md" />
      <span class="spacer"></span>
      <button class="btn icon sm ghost" title={t('Hide')} aria-label={t('Hide')} onclick={() => mark('hidden')}><X size={15} /></button>
    </div>
    <ol>
      {#each steps as [done, title, text, href], i (href)}
        <li class={{ done }}>
          <span class="nr">{#if done}<Check size={14} aria-label={t('Done')} />{:else}{i + 1}{/if}</span>
          <div>
            <a {href}>{title}</a>
            {#if !done}<p>{text}</p>{/if}
            {#if i === 0 && !done}<button class="btn sm" onclick={() => mark('panel')}><Check size={14} /> {t('Looks right')}</button>{/if}
          </div>
        </li>
      {/each}
    </ol>
  </section>
{/if}

<style>
  .panel { margin-bottom: 1.2rem; }
  ol { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(14rem, 100%), 1fr)); gap: 1rem 1.4rem; margin: 0; padding: 1rem; list-style: none; }
  li { display: flex; gap: 0.7rem; min-width: 0; }
  li > div { min-width: 0; }
  .nr {
    display: grid; place-items: center; flex: none; width: 1.6rem; height: 1.6rem; border: 1px solid var(--amber); border-radius: 50%;
    color: var(--amber); font: 600 0.82rem var(--font-display);
  }
  .done .nr { border-color: var(--green); color: var(--green); }
  a { color: var(--text); font: 600 0.95rem/1.6rem var(--font-display); letter-spacing: 0.03em; }
  a:hover { color: var(--amber); }
  .done a { color: var(--muted); }
  p { margin: 0.1rem 0 0; color: var(--text-2); font-size: 0.86rem; }
  li .btn { margin-top: 0.5rem; }
</style>
