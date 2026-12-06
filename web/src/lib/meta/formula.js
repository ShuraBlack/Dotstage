// UI metadata for the built-in "formula" mod (format: see the end of lib/meta.js)
import { Calculator } from '@lucide/svelte'

export default {
  cat: 'Other',
  services: {
    formula: { label: 'Formula', icon: Calculator, desc: 'Computes new values from other services, e.g. differences, sums or thresholds' },
  },
  fields: {
    formulas: ['Formulas', 'Content', 'Run from top to bottom; each one sees the results above it'],
    name: ['Name', 'Content', 'Data key of the result, e.g. feels_diff -> {formula.feels_diff}'],
    expr: ['Expression', 'Content', 'e.g. {weather.feels_like} - {weather.temp}'],
    format: ['Number format', 'Content', 'Python format, e.g. .1f; empty = the number as is'],
    levels: ['Levels', 'Content', 'The first level whose "below" is above the value applies'],
    below: ['Below', 'Content', 'Applies to values below this; empty = everything above'],
    label: ['Label', 'Content', 'Text of the level: {formula.<name>_level}'],
    color: ['Color', 'Content', 'Color of the level: {formula.<name>_color}'],
  },
}
