# Spotify and Google Calendar

For anyone who wants their Spotify playback or Google Calendar on the display. At the end the service
is signed in and a scene shows the song or your next events. Both need a free developer app of your
own, which takes about ten minutes to create. Dotstage is not affiliated with Spotify or Google.

Other players (Jellyfin, Plex, Sonos, MPD, Last.fm) and calendars from an iCal address (Google, Nextcloud,
Outlook, iCloud) need no developer app: see [Data sources](data-sources.md#music-video-and-news) and
[iCal calendar](data-sources.md#ical-calendar-ical-built-in-mod).

<p align="center"><img src="../img/scenes/spotify_now-playing.png" width="300" alt="Now playing scene on a 64×32 panel: cover, title, artist and progress"> <img src="../img/scenes/google_calendar_agenda_64x64.png" width="220" alt="Calendar agenda scene on a 64×64 panel with the next four events"></p>

## How the sign-in works

Spotify and Google only allow HTTPS or `http://127.0.0.1` as redirect address, which the Pi
cannot receive. Dotstage therefore uses a **"paste the address"** flow:

1. Create the service, enter the client ID (and secret, if needed), save.
2. **Connect** opens the provider's login page in a new tab.
3. After logging in, the browser lands on `http://127.0.0.1:8888/callback?code=…`.
   The page does not load, **that is intended**.
4. Paste the complete address from the address bar into Dotstage → **Finish**.

Tokens are stored in `<data>/secrets.json` (readable only by the user `dotstage`) and are refreshed
automatically.

### Spotify

1. [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) → *Create app*,
   API: *Web API*, redirect URI exactly `http://127.0.0.1:8888/callback`.
2. Create a `spotify` service with the id `spotify`, enter the client ID, connect.
3. Create a scene from the template `spotify/now-playing`.

Values: `title`, `artist`, `album`, `is_playing`, `progress_ms`, `duration_ms`, `track_id`,
`position` and `length` in seconds (`{spotify.position:m:ss}` keeps running between fetches), `progress` (0-1), and
from the cover `tint` (dark, for backgrounds) and `accent` (bright).
The cover is available as the image `spotify_cover`; it only lives in RAM so the SD card is not
written constantly.

### Google Calendar

1. [console.cloud.google.com](https://console.cloud.google.com): create a project,
   enable the *Google Calendar API*.
2. *OAuth consent screen*: type "External", add yourself as a test user.
   In "Testing" status the login expires after 7 days. To avoid that, publish the app
   (possible without review for personal use).
3. *Credentials → OAuth client ID → Desktop app*. Note the client ID and client secret.
4. Create a `google_calendar` service with the id `calendar`, enter both values, connect.
5. Create a scene from the template `google_calendar/agenda`.

Values: `next_title`, `next_when` ("Today 14:30", "Tomorrow", "Fri 12/11"; German with `lang` de), `count`,
`_events` (list for `data_list`). Other calendars: field `calendar_id`, several IDs separated by commas.
