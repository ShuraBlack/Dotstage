// UI metadata for the built-in "holidays" mod (format: see the end of lib/meta.js)
import { PartyPopper } from '@lucide/svelte'

export default {
  cat: 'Calendar',
  services: {
    holidays: { label: 'Public holidays', icon: PartyPopper, desc: 'Next public holidays of a country or state with a countdown, no API key' },
  },
  fields: {
    region: ['Region', 'Fetching', 'Country code, optionally with its state, e.g. DE or DE-BY'],
    max_holidays: ['Max. holidays', 'Fetching'],
  },
}
