// UI metadata for the built-in "energy" mod (format: see the end of lib/meta.js)
import { PlugZap } from '@lucide/svelte'

export default {
  cat: 'Finance & energy',
  services: {
    energy: { label: 'Electricity price', icon: PlugZap, desc: 'Hourly day-ahead prices for Germany and Austria from aWATTar, no API key' },
  },
  fields: {
    country: ['Country', 'Location', 'de: Germany, at: Austria'],
    surcharge: ['Surcharge', 'Content', 'ct/kWh, net: grid fees, taxes and levies added to the exchange price'],
    vat: ['VAT', 'Content', 'Percent on top, e.g. 19 in Germany, 20 in Austria; 0 = exchange price only'],
  },
}
