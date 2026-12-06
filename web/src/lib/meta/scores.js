// UI metadata for the built-in "scores" mod (format: see the end of lib/meta.js)
import { Medal } from '@lucide/svelte'

export default {
  cat: 'Media & news',
  services: {
    scores: { label: 'Scores (ESPN)', icon: Medal, desc: 'Live score, last result or next game in NBA, NFL, NHL, football leagues and more; no API key' },
  },
  fields: {
    sport: ['Sport', 'Content', 'ESPN name, e.g. basketball, football, hockey, baseball, soccer'],
    competition: ['League', 'Content', 'ESPN name, e.g. nba, nfl, nhl, mlb, eng.1, ger.1, uefa.champions'],
    // team: shared key with bundesliga (part of the team name; here also the abbreviation)
  },
}
