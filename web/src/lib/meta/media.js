// UI metadata for the built-in "media" mod (format: see the end of lib/meta.js)
import { AudioLines, Clapperboard, Film, Music, Speaker } from '@lucide/svelte'

export default {
  label: 'Now playing',
  cat: 'Media & news',
  services: {
    jellyfin: { label: 'Jellyfin', icon: Clapperboard, desc: 'What is playing on your Jellyfin server, with cover and progress' },
    plex: { label: 'Plex', icon: Film, desc: 'What is playing on your Plex server, with cover and progress' },
    lastfm: { label: 'Last.fm', icon: AudioLines, desc: 'The track you are scrobbling right now, with cover' },
    mpd: { label: 'MPD', icon: Music, desc: 'Current song of a Music Player Daemon, with progress' },
    sonos: { label: 'Sonos', icon: Speaker, desc: 'What a Sonos speaker plays, with cover and progress' },
  },
  fields: {
    server_url: ['Server address', 'Fetching', 'e.g. http://192.168.1.10:8096'],
    jellyfin_key: ['API key', 'Sign-in', 'Jellyfin → Dashboard → API keys'],
    plex_token: ['Token', 'Sign-in', 'X-Plex-Token, see the help above'],
    lastfm_key: ['API key', 'Sign-in', 'last.fm/api/account/create'],
    host: ['Host', 'Fetching', 'IP address or host name, e.g. 192.168.1.30'],
    port: ['Port', 'Fetching'],
  },
}
