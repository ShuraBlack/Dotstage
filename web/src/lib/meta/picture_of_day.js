// UI metadata for the built-in "picture_of_day" mod (format: see the end of lib/meta.js)
import { Telescope } from '@lucide/svelte'

export default {
  cat: 'Media & news',
  services: {
    picture_of_day: { label: 'Picture of the day', icon: Telescope, desc: 'NASA APOD or the Wikimedia Commons picture of the day, scaled for the matrix' },
  },
  fields: {
    source: ['Source', 'Fetching', 'wikimedia: Wikimedia Commons, no key; nasa: NASA Astronomy Picture of the Day'],
    nasa_key: ['NASA API key', 'Sign-in', 'Optional, from api.nasa.gov; empty = shared demo key'],
  },
}
