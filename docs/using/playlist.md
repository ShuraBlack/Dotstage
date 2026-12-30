# Playlist, schedule and screens

For anyone deciding what the display shows and when. At the end your scenes rotate in a playlist,
some only at certain times or while something is happening, the panel dims at night, and the boot,
notification and update screens look the way you want.

![A playlist with durations, a time window on one entry and conditions](../img/ui/playlist.png)

## Playlist, pinning, overlays

- **Playlist** (its own page): scenes in order, each with its own or an overridden duration.
  Empty playlist = all scenes alphabetically.
- **Several playlists** (selector at the top of the Playlist page), e.g. "Day" and "Night": one
  plays, the others wait. **Play this one** switches; **+** makes a new one. The **⋯** menu has rename, delete (not the playing one),
  **Export** (a `.dotstage-playlist.json` with the scenes it uses) and **Import** (adds the scenes
  that are missing, never overwrites your own). Stored in `<data>/playlists/<id>.json`; the single
  `playlist.json` of older versions becomes the playlist `default` (the old file stays as a backup).
  API: `GET /api/playlists`, `GET/PUT/DELETE /api/playlists/<id>`, `POST /api/playlists/<id>/activate`,
  `GET /api/playlists/<id>/export`, `POST /api/playlists/import`.
- **Playlists by time** (*Plays by itself* on the Playlist page): a playlist with time windows starts
  when one opens; when it closes, the normal playlist (the last one you chose that has no time
  windows) comes back. A playlist you choose by hand while a window is open plays until the next
  planned change. If several are open, the first by id wins. The [schedule switch](#brightness-schedule)
  turns this off too.
- **Time window** (clock button): an entry only plays between two times, optionally on certain
  weekdays, e.g. a commute scene Mon–Fri 06:00–09:00. Windows over midnight count for the day of
  the evening. Both ends can also follow [sunrise or sunset](#sunrise-and-sunset).
- **Condition** (funnel button): an entry only plays if a data key matches, e.g.
  `spotify.is_playing` *is set*, or `homeassistant.sensor.washer_power` `>` `5`. *Is set* means
  present and not empty, `0` or `false`; numbers are compared as numbers, text ignores case.
  Entries are checked when the scene changes and skipped otherwise. If no entry qualifies, the
  current scene stays. The menu in front of the condition changes what it does:
  - *Only if* (default): as above.
  - *Jump in when*: the moment the condition becomes true, the playlist switches to this entry
    right away for its duration, then continues (e.g. `door.ring` *is set*). It fires again only
    after the condition was false in between.
  - *Only this while*: as long as the condition holds, only such entries play, in turn (e.g.
    `printer3d.printing` *is set*, `weather_warnings.active` *is set*); afterwards the normal
    rotation continues. A *Jump in* entry still gets its turn in between.
  The funnel button adds more conditions; they are joined with *and* (all must hold) or *or* (one is
  enough), the same for all of an entry.
- **Skipping:** the arrows in the top bar go to the next or previous entry that may play now; it gets its full
  time, then the playlist continues. Not while a scene is pinned. API: `POST /api/next`, `POST /api/previous`.
- **Pinning:** from the **Scenes** page or with the editor's "show on matrix" button a scene runs
  permanently until **Resume playlist** in the top bar is clicked.
- **Overlays** take priority for a certain time, e.g. notifications. Afterwards the playlist
  continues. The look of a notification is a regular scene with the id `notification`
  (see [Screens](#screens-boot-notification-update-wi-fi-idle)).

## Sunrise and sunset

Instead of a clock time, each end of a time window can be **Sunrise** or **Sunset**, with minutes
before (−) or after (+), e.g. from 30 minutes before sunset to 23:00. This works for playlists,
their entries, the brightness schedule and the `time` service. The times are computed on the Pi, without
internet, for the place under **System → Display & server → Location**; the page shows today's.
If the sun is ahead of the window's other end (e.g. 06:00 to sunrise in June), the window stays
closed that day. In the JSON: `"start": "sunset-30"`.

## Brightness schedule

**System → Schedule**: time windows with their own brightness, e.g. 23:00–08:00 at 0 %. Dotstage
applies it when a window starts or ends; manual changes in between stay until then. At brightness 0
(scheduled or manual) it stops rendering and all services stop fetching; when the display comes back
the scene is redrawn and every service fetches whose interval has passed since its last fetch. A light sensor or motion sensor can control
the brightness too (see [Sensors on the Pi](../integrations/data-sources.md#sensors-on-the-pi-bme280-light_sensor-motion-built-in-mod-sensors)).

**Switching the schedule off:** the switch in the brightness menu at the top (also under System →
Schedule) turns off the brightness windows and the playlists' time windows, e.g. while you are on
holiday. The normal brightness and playlist then apply around the clock until you switch it on
again. Time windows of single playlist entries keep working. API: `POST /api/schedule` with `{"on": false}`.

**Brightness while open** (System → Display & server) overrides all of this while the web interface is
open in a browser, for example to see the matrix while you edit at night. About 10 seconds after the
last tab is closed or moved to the background, the brightness returns to the schedule's value. 0 turns this off.

## Screens (boot, notification, update, Wi-Fi, idle)

System → **Screens** lets you redesign six built-in screens as ordinary scenes: **Edit** creates
the scene from the built-in look (in your matrix size) and opens it in the editor, **Reset** deletes
it again. The scene ids are fixed:

| Id | Shown | Notes |
|---|---|---|
| `boot` | while Dotstage starts | replaces the Dotstage logo animation; shown for its *duration* (at most 6 s more than starting takes). It starts once the mods are loaded, so the matrix stays dark for about a second first |
| `notification` | over everything when a notification comes in | placeholders `{notify.last_title}`, `{notify.last_text}`, `{notify.last_color}`, `{notify.last_time}`; **Test** sends one |
| `update` | while an update installs | until the update is done |
| `wifi-setup` | while the [setup hotspot](network-and-access.md) is open | placeholders `{wifi.hotspot_ssid}`, `{wifi.hotspot_password}`; the QR code to join is `WIFI:T:WPA;S:{wifi.hotspot_ssid};P:{wifi.hotspot_password};;` |
| `idle` | while no scene can play: no scenes yet, or no playlist item in its time window or condition since the start | built in: *Welcome* typed out. Once a scene has played, the matrix keeps it when the rest of the playlist doesn't apply |
| `ip-address` | for 10 s after the Pi got a new address | placeholders `{wifi.network}` (network name, `LAN` on a cable) and `{wifi.ip}`; off with **Show the IP address** |

They never play in the normal rotation (only if you add them to a playlist yourself).

## Boot animation

While Dotstage starts (loading mods, scenes and services takes a few seconds on a Pi 3), the matrix
plays the Dotstage logo. To show something else, or nothing, redesign the `boot` screen above (a
scene without elements stays dark). The built-in animation is also available as the image asset
`dotstage-boot`, e.g. for a `gif` element.
