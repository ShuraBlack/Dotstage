// UI metadata for the built-in "quakes" mod (format: see the end of lib/meta.js)
import { Activity, Globe } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  nodes: {
    quake_map: { label: 'Earthquake map', icon: Globe, cat: 'Time & data', desc: 'World map with the recent quakes, waves around the strongest one' },
  },
  services: {
    quakes: { label: 'Earthquakes', icon: Activity, desc: 'Recent earthquakes from the USGS, worldwide or around your place, no API key' },
  },
  fields: {
    quake_color: ['Quake color', 'Appearance'],
    strongest_color: ['Strongest quake', 'Appearance'],
    land_color: ['Land color', 'Appearance'],
    ocean_color: ['Ocean color', 'Appearance'],
    home_color: ['Color of your place', 'Appearance'],
    min_magnitude: ['Min. magnitude', 'Content', 'Smaller quakes are left out'],
    radius: ['Radius (km)', 'Location', 'Only quakes within this distance of the place; 0 = worldwide'],
    days: ['Days', 'Fetching', 'How far back to look'],
  },
}
