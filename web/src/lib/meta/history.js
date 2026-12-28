// UI metadata for the built-in "history" mod (format: see the end of lib/meta.js)
import { ChartLine } from '@lucide/svelte'

export default {
  cat: 'Other',
  services: {
    history: { label: 'History', icon: ChartLine, desc: 'Records values such as the temperature over hours or days for a graph' },
  },
  fields: {
    values: ['Values', 'Content', 'Name and data key, e.g. temp and weather.temp; the curve is then history._temp'],
    hours: ['Time span (hours)', 'Content', 'How far the curves go back, up to a week (168)'],
  },
}
