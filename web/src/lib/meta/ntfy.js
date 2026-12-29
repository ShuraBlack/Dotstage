// UI metadata for the built-in "ntfy" mod (format: see the end of lib/meta.js)
import { BellRing, Smartphone } from '@lucide/svelte'

export default {
  label: 'Phone notifications',
  cat: 'Smart home & system',
  nodes: {
    phone_card: { label: 'Phone notification', icon: Smartphone, cat: 'Time & data', desc: 'Newest phone notification from ntfy: app, title, text, time' },
  },
  services: {
    ntfy: { label: 'Phone (ntfy)', icon: BellRing, desc: 'Notifications from your phone via ntfy.sh or your own ntfy server' },
  },
  fields: {
    topic: ['Topic', 'Fetching', 'On ntfy.sh anyone who knows the name can read it: pick a long random one'],
    notify: ['Pop-up', 'Content', 'New messages also as Dotstage notifications (overlay and message list)'],
    popup: ['Pop-up seconds', 'Content', '0 = only in the message list'],
    keep: ['Keep (minutes)', 'Content', 'How long a message stays on the card'],
    tint: ['Background glow', 'Appearance', "Background glow in the app's color"],
  },
}
