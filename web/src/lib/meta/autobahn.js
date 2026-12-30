// UI metadata for the built-in "autobahn" mod (format: see the end of lib/meta.js)
import { Car, TrafficCone } from '@lucide/svelte'

export default {
  cat: 'Travel & deliveries',
  nodes: {
    road_view: { label: 'Motorway', icon: Car, cat: 'Time & data', desc: 'Traffic from above, dense and slow when there is a jam' },
  },
  services: {
    autobahn: { label: 'Motorway traffic', icon: TrafficCone, desc: 'Jams, warnings and closures on German motorways from the Autobahn API, no API key' },
  },
  fields: {
    roads: ['Motorways', 'Location', 'One per line, e.g. A3'],
    filter: ['Filter', 'Filters', 'Only messages whose section or direction contains this text, e.g. Frankfurt; empty = all'],
  },
}
