// Saved choices from before the rename (pyxel.* keys) move to dotstage.* once. Imported first in
// main.js, so it runs before anything reads them. The mod pages (Retro, Doom, Live, Pomodoro) carry
// the same line, since they can be opened directly.
for (const k of Object.keys(localStorage)) if (k.startsWith('pyxel.')) { const n = 'dotstage' + k.slice(5); if (localStorage.getItem(n) === null) localStorage.setItem(n, localStorage.getItem(k)); localStorage.removeItem(k) }
