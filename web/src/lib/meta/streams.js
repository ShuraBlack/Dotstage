// UI metadata for the built-in "streams" mod (format: see the end of lib/meta.js)
import { Radio, TvMinimalPlay } from '@lucide/svelte'

export default {
  label: 'Twitch & YouTube',
  cat: 'Media & news',
  services: {
    twitch: { label: 'Twitch', icon: Radio, desc: 'Whether a channel is live, with viewers, title and game' },
    youtube: { label: 'YouTube', icon: TvMinimalPlay, desc: 'Subscribers, views and videos of a channel' },
  },
  fields: {
    channel: ['Channel', 'Fetching', 'Login name from the channel address, e.g. shroud'],
    channel_id: ['Channel ID', 'Fetching', 'Starts with UC, see the help above'],
    youtube_key: ['API key', 'Sign-in', 'Google Cloud → YouTube Data API v3 → Credentials → API key'],
  },
}
