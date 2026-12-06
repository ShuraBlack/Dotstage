// UI metadata for the built-in "mqtt" mod (format: see the end of lib/meta.js)
import { RadioTower } from '@lucide/svelte'

export default {
  cat: 'Smart home & system',
  services: {
    mqtt: { label: 'MQTT', icon: RadioTower, desc: 'Values from MQTT topics, notifications and the matrix in Home Assistant' },
  },
  fields: {
    // generic names: no help here so other mods' fields keep their own description
    host: ['Broker', 'Fetching'],
    port: ['Port', 'Fetching'],
    tls: ['TLS', 'Fetching'],
    username: ['User', 'Sign-in'],
    topics: ['Topics', 'Fetching', 'Name → topic, optionally a space and a JSON path, e.g. zigbee2mqtt/livingroom temperature'],
    notify_topic: ['Notification topic', 'Fetching', 'Messages become notifications: text or JSON with title, text, color'],
    discovery: ['Home Assistant', 'Fetching', 'Show the matrix in Home Assistant as a light, scene selection and current scene (MQTT discovery)'],
  },
}
