// UI metadata for the built-in "uptime" mod (format: see the end of lib/meta.js)
import { ServerCog } from '@lucide/svelte'

export default {
  cat: 'Smart home & system',
  services: {
    uptime: { label: 'Server status', icon: ServerCog, desc: 'Are your web addresses and host:port targets reachable?' },
  },
  fields: {
    checks: ['Checks', 'Fetching', 'URL or host:port → name (empty = from the address), e.g. https://nas.local:5001 or 192.168.1.1:53'],
  },
}
