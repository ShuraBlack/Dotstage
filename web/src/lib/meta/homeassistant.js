// UI metadata for the built-in "homeassistant" mod (format: see the end of lib/meta.js)
import { HouseWifi } from '@lucide/svelte'

export default {
  cat: 'Smart home & system',
  services: {
    homeassistant: { label: 'Home Assistant', icon: HouseWifi, desc: 'States of your Home Assistant entities, e.g. temperatures or lights' },
  },
  fields: {
    base_url: ['Address', 'Fetching', 'e.g. http://homeassistant.local:8123'],
    token: ['Access token', 'Sign-in'],  // help: the field description (shared key with github)
    entities: ['Entities', 'Fetching', 'One entity id per line, e.g. sensor.outdoor_temperature'],
  },
}
