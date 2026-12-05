// UI metadata for the built-in "fuel" mod (format: see the end of lib/meta.js)
import { Fuel } from '@lucide/svelte'

export default {
  cat: 'Finance & energy',
  services: {
    fuel: { label: 'Fuel prices', icon: Fuel, desc: 'Cheapest petrol station around you from Tankerkönig (Germany); free API key' },
  },
  fields: {
    tankerkoenig_key: ['API key', 'Sign-in', 'Free key from creativecommons.tankerkoenig.de'],
    search_radius: ['Search radius (km)', 'Location', 'Search radius around the place in km, max. 25'],
    fuel: ['Fuel', 'Content', 'e5: Super, e10: Super E10, diesel: Diesel'],
  },
}
