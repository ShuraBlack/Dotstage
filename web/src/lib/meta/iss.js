// UI metadata for the built-in "iss" mod (format: see the end of lib/meta.js)
import { Earth, Globe, Satellite } from '@lucide/svelte'

export default {
  cat: 'Weather & environment',
  nodes: {
    iss_globe: { label: 'ISS globe', icon: Earth, cat: 'Time & data', desc: 'The turning earth with day and night, the ISS on its orbit and your place' },
    iss_map: { label: 'ISS map', icon: Globe, cat: 'Time & data', desc: 'World map with day and night, the ISS on its track and your place' },
  },
  services: {
    iss: { label: 'ISS tracker', icon: Satellite, desc: 'Where the space station is, how far away and whether you might see it, no API key' },
  },
  fields: {
    speed: ['Turning speed', 'Appearance', 'Degrees per second; 0 = stands still'],
    iss_color: ['ISS color', 'Appearance'],
    track_color: ['Track color', 'Appearance'],
    land_color: ['Land color', 'Appearance'],
    ocean_color: ['Ocean color', 'Appearance'],
    home_color: ['Color of your place', 'Appearance'],
  },
}
