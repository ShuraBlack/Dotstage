// Dotstage Pomodoro: remote control for the timer of the clocks mod. The timer runs on Dotstage
// (/api/ext/clocks/pomodoro/...); this page only shows it and counts down locally between polls.
;(() => {
  'use strict'
  for (const k of Object.keys(localStorage)) if (k.startsWith('pyxel.')) { const n = 'dotstage' + k.slice(5); if (localStorage.getItem(n) === null) localStorage.setItem(n, localStorage.getItem(k)); localStorage.removeItem(k) } // keys from before the rename
  const API = '/api/ext/clocks/pomodoro/'
  const DE = {
    Start: 'Start', Pause: 'Pause', Resume: 'Weiter', Skip: 'Überspringen', Reset: 'Zurücksetzen',
    FOCUS: 'FOKUS', BREAK: 'PAUSE', 'LONG BREAK': 'LANGE PAUSE', running: 'läuft', paused: 'pausiert',
    login: 'Bitte in Dotstage anmelden', offline: 'Dotstage nicht erreichbar',
    'Add the Pomodoro template to a scene to see the timer on the matrix. Minutes and rounds are set on that element.':
      'Füge die Vorlage „Pomodoro“ in eine Szene ein, um den Timer auf der Matrix zu sehen. Minuten und Runden stellst du an diesem Element ein.',
  }
  const saved = localStorage.getItem('dotstage.lang')
  const lang = saved || ((navigator.languages || [navigator.language]).some((l) => l?.startsWith('de')) ? 'de' : 'en')
  const t = (s) => (lang === 'de' && DE[s]) || s
  document.documentElement.lang = lang
  for (const el of document.querySelectorAll('[data-t]')) el.textContent = t(el.dataset.t)

  const $ = (id) => document.getElementById(id)
  const LABELS = { focus: 'FOCUS', short: 'BREAK', long: 'LONG BREAK' }
  let state = null, fetchedAt = 0

  function left() {
    if (!state) return 0
    return Math.max(0, state.running ? state.left - (Date.now() - fetchedAt) / 1000 : state.left)
  }

  function render() {
    if (!state) return
    const secs = Math.ceil(left())
    document.documentElement.style.setProperty('--phase', state.color)
    $('phase').textContent = t(LABELS[state.phase])
    $('time').textContent = `${String(Math.floor(secs / 60)).padStart(2, '0')}:${String(secs % 60).padStart(2, '0')}`
    $('time').className = state.running ? '' : 'paused'
    $('arc').style.strokeDashoffset = 100 - (100 * left()) / Math.max(1, state.total)
    $('dots').replaceChildren(...Array.from({ length: state.rounds }, (_, i) => {
      const dot = document.createElement('span')
      if (i < state.round - 1 || (i === state.round - 1 && state.phase !== 'focus')) dot.className = 'done'
      else if (i === state.round - 1) dot.className = 'now'
      return dot
    }))
    const fresh = !state.running && state.left === state.total
    $('toggle').textContent = t(state.running ? 'Pause' : fresh ? 'Start' : 'Resume')
    for (const id of ['toggle', 'skip', 'reset']) $(id).disabled = false
    document.title = `${$('time').textContent} · ${$('phase').textContent}`
  }

  function setStatus(key, err) {
    $('status').className = `chip ${err ? 'err' : ''}`
    $('status').innerHTML = key === 'login' ? `<a href="/">${t(key)}</a>` : t(key)
  }

  async function call(path, method = 'GET') {
    try {
      const res = await fetch(API + path, { method, credentials: 'same-origin' })
      if (res.status === 401) return setStatus('login', true)
      if (!res.ok) throw new Error(res.status)
      state = await res.json()
      fetchedAt = Date.now()
      setStatus(state.running ? 'running' : 'paused')
      render()
    } catch {
      setStatus('offline', true)
    }
  }

  $('toggle').onclick = () => call(state?.running ? 'pause' : 'start', 'POST')
  $('skip').onclick = () => call('skip', 'POST')
  $('reset').onclick = () => call('reset', 'POST')
  setInterval(() => {
    render()
    if (state?.running && left() <= 0 && Date.now() - fetchedAt > 1500) call('state') // the phase just ended
  }, 250)
  setInterval(() => document.hidden || call('state'), 10000) // other phones / changed settings
  document.addEventListener('visibilitychange', () => document.hidden || call('state'))
  call('state')
})()
