// UI metadata for the built-in "fritzbox" mod (format: see the end of lib/meta.js)
import { ArrowLeftRight, PhoneIncoming, Router } from '@lucide/svelte'

export default {
  label: 'FRITZ!Box',
  icon: Router,
  cat: 'Smart home & system',
  nodes: {
    data_flow: { label: 'Data flow', icon: ArrowLeftRight, cat: 'Time & data', desc: 'Packets run between internet and router, faster the more the line is in use' },
  },
  services: {
    fritzbox_calls: { label: 'FRITZ!Box calls', icon: PhoneIncoming, desc: 'Incoming calls from the FRITZ!Box call monitor: pop-up, caller name, missed calls' },
    fritzbox: { label: 'FRITZ!Box internet', icon: Router, desc: 'Online status and current download/upload of a FRITZ!Box, no password' },
  },
  fields: {
    down_color: ['Download color', 'Appearance'],
    up_color: ['Upload color', 'Appearance'],
    host: ['Host', 'Fetching', 'fritz.box or the IP address of the box, e.g. 192.168.178.1'],
    names: ['Names', 'Content', 'Phone number → name shown instead of the number'],
    notify: ['Pop-up', 'Content', 'Incoming calls also as Dotstage notifications (overlay and message list)'],
    popup: ['Pop-up seconds', 'Content', '0 = only in the message list'],
    lang: ['Language', 'Content', 'Language of the call texts on the matrix'],
    external_ip: ['External IP', 'Fetching', 'Also fetch the public IPv4 address (anyone in the room can read it)'],
  },
}
