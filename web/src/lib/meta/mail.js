// UI metadata for the built-in "mail" mod (format: see the end of lib/meta.js)
import { Mail } from '@lucide/svelte'

export default {
  cat: 'Smart home & system',
  services: {
    mail: { label: 'Mail (IMAP)', icon: Mail, desc: 'Number of unread mails in an IMAP mailbox' },
  },
  fields: {
    // generic names: no help here so other mods' fields keep their own description
    host: ['Host', 'Fetching'],
    port: ['Port', 'Fetching'],
    folder: ['Folder', 'Fetching', 'Usually INBOX'],
    preview: ['Preview', 'Content', 'Also show sender and subject of the newest unread mail on the matrix'],
  },
}
