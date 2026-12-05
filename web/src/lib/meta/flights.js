// UI metadata for the built-in "flights" mod (format: see the end of lib/meta.js)
import { Plane } from '@lucide/svelte'

export default {
  cat: 'Travel & deliveries',
  services: {
    flights: { label: 'Aircraft overhead', icon: Plane, desc: 'Nearest plane with callsign, type, altitude and speed from adsb.lol, no API key' },
  },
  fields: {
    radius_km: ['Radius (km)', 'Location', 'Planes within this distance of the place are counted'],
  },
}
