// UI metadata for the built-in "flights" mod (format: see the end of lib/meta.js)
import { Plane, Radar } from '@lucide/svelte'

export default {
  cat: 'Travel & deliveries',
  nodes: {
    flight_sky: { label: 'Sky with planes', icon: Radar, cat: 'Time & data', desc: 'The aircraft around you as they fly, you in the middle, north at the top' },
  },
  services: {
    flights: { label: 'Aircraft overhead', icon: Plane, desc: 'Nearest plane with callsign, type, altitude and speed from adsb.lol, no API key' },
  },
  fields: {
    plane_color: ['Plane color', 'Appearance'],
    nearest_color: ['Nearest plane', 'Appearance'],
    home_color: ['Color of your place', 'Appearance'],
    ring_color: ['Ring color', 'Appearance'],
    radius_km: ['Radius (km)', 'Location', 'Planes within this distance of the place are counted'],
  },
}
