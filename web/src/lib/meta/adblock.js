// UI metadata for the built-in "adblock" mod (format: see the end of lib/meta.js)
import { ShieldBan } from '@lucide/svelte'

export default {
  cat: 'Smart home & system',
  services: {
    adblock: { label: 'Ad blocker', icon: ShieldBan, desc: 'Blocked DNS queries today from Pi-hole or AdGuard Home' },
  },
  fields: {
    blocker: ['Blocker', 'Fetching', 'pihole: Pi-hole v6, pihole5: older Pi-hole, adguard: AdGuard Home'],
    // generic names: no help here so other mods' fields keep their own description
    address: ['Address', 'Fetching'],
    user: ['User', 'Sign-in'],
    password: ['Password', 'Sign-in'],
  },
}
