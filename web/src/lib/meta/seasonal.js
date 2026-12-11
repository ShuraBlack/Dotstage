// UI metadata for the built-in "seasonal" mod (format: see the end of lib/meta.js). German: lib/i18n/de/seasonal.js
import { TreePine } from '@lucide/svelte'

export default {
  label: 'Seasonal', icon: TreePine,
  cat: 'Calendar',
  nodes: {
    advent_wreath: { label: 'Advent wreath', icon: TreePine, desc: 'Fir wreath with four candles; one more burns each Advent Sunday' },
  },
  fields: {
    candles: ['Lit candles', 'Content', '-1 = by date: one more each Advent Sunday, all four until Jan 6'],
    candle_color: ['Candle color', 'Appearance'],
    fir_color: ['Fir color', 'Appearance'],
    ribbon_color: ['Ribbon color', 'Appearance'],
  },
}
