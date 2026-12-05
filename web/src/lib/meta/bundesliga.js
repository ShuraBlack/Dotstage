// UI metadata for the built-in "bundesliga" mod (format: see the end of lib/meta.js)
import { Trophy } from '@lucide/svelte'

export default {
  cat: 'Media & news',
  services: {
    bundesliga: { label: 'Football (OpenLigaDB)', icon: Trophy, desc: 'Live score, last result or next match of your team, with table position; no API key' },
  },
  fields: {
    league: ['League', 'Content', 'OpenLigaDB shortcut: bl1 Bundesliga, bl2 2. Bundesliga, bl3 3. Liga, dfb DFB-Pokal'],
    team: ['Team', 'Content', 'Part of the team name, e.g. Bayern or St. Pauli; empty = a match of the current matchday'],
  },
}
