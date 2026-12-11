// UI metadata for the built-in "social" mod (format: see the end of lib/meta.js)
import { AtSign, Users } from '@lucide/svelte'

export default {
  label: 'Mastodon & Bluesky',
  cat: 'Media & news',
  services: {
    mastodon: { label: 'Mastodon', icon: Users, desc: 'Followers and posts of a public account, no login' },
    bluesky: { label: 'Bluesky', icon: AtSign, desc: 'Followers and posts of a public account, no login' },
  },
  fields: {
    account: ['Account', 'Fetching', 'Full address, e.g. @Gargron@mastodon.social'],
    handle: ['Handle', 'Fetching', 'e.g. name.bsky.social, without the @'],
  },
}
