# The web interface

For anyone using Dotstage day to day. A short tour of every page, so you know where things are. The
details of each area are linked from its section.

The web interface runs on the Pi itself: open `http://dotstage.local` (or the Pi's address) in any
browser on your network and log in with the admin password. It follows your browser's language
(English or German); the toggle at the bottom of the navigation switches it. On a phone the navigation
moves to the bottom, with the later pages under **More…** (language and log out are then at the end of System → Maintenance), and you can [add it to the home screen](network-and-access.md#on-the-phone-as-an-app).

The bar at the top shows what is on the matrix right now, what comes next and when, and the brightness.
The two arrows skip to the next or the previous scene of the playlist.
The **?** next to a page's title shows its part of this documentation; **Help** in the navigation holds
all of it. It comes with the installed version and works offline (only the pictures load from GitHub).

## Overview

The live matrix (the same picture the panel shows) and next to it the state of the playlist, the services,
the Pi (load, temperature, RAM) and an update that is ready, each linked to its page (Services with a problem: to just those). Below that the
notifications that came in and the apps (on phones; otherwise they are in the sidebar).
On a new install, **First steps** at the top lists what is still missing (place, scene, service) and
disappears once it is there; the **×** hides it in this browser.
**Live data** has a card per service with its first values; click it to see all of them.
Send a notification yourself under **System → Network → Notifications**.

![The Overview page: live matrix, state, notifications and live data](../img/ui/overview.png)

## Scenes and the editor

**Scenes** lists every scene with a live thumbnail. **New scene** starts from one of the templates;
each card can be shown on the matrix, copied or deleted; a deleted scene also leaves the playlists.
The playlist chip on a card, also in the editor, shows which playlists the scene is in; click it to add the scene to one. Your own versions of the
[screens](playlist.md#screens-boot-notification-update-wi-fi-idle) (boot, idle …) are listed apart under
*System screens*. Clicking a scene opens the **editor**: layers
on the left, the canvas in the middle, the properties of the selected element on the right.
[Scenes and the editor](scenes.md) explains everything in it; the templates are shown in
[Built-in scenes](built-in-scenes.md).

![The scene editor](../img/ui/editor.png)

## Playlist

The order in which scenes play, each with a duration, a time window and a condition. Several
playlists (for example "Day" and "Night") can be kept, exported and imported.
**+ Scene** shows your scenes as thumbnails: pick one or more, they are added at the end in the order you click them.
The bar above the list shows one cycle, each scene as wide as its duration (striped: with a time
window or condition); the scene on the matrix right now is green. A thumbnail opens its scene in the editor.
Drag an entry by its handle or use the arrows to reorder. A removed entry can be brought back with
**Undo** in the message for a few seconds.
Every change is saved by itself; the scene on the matrix keeps playing and the edited list applies
from the next switch.
See [Playlist, schedule and screens](playlist.md).

![The Playlist page](../img/ui/playlist.png)

## Services

Every data source with its current values, grouped by topic, plus your own **global values** (colors
and texts usable in every scene; changes are saved by themselves). Problems show up as a red state with the error message.
See [Data sources](../integrations/data-sources.md).

![The Services page with weather, calendar, system and transit sources](../img/ui/services.png)

## Assets

Images, GIFs, videos and fonts for your scenes, uploaded by drag and drop, and how much of the SD card
they use. Fonts show a sample text; before a file is deleted you see which scenes use it. In the editor you pick them by name without the extension. See [Images, GIFs, slideshow, video](scenes.md#images-gifs-slideshow-video) and [Fonts](scenes.md#fonts).

## Mods

All built-in and installed mods as cards with what they add, their tags and panel sizes. Click a tag
to see similar mods, and a category to fold it (on phones they start folded). Each mod can be turned off; your own mods are
installed here as a ZIP file: drop it on the area at the top or click there. Mods are Python code and run on the Pi, so only install
them from sources you trust. See [Writing mods](../extending/mods.md).

The bar at the top shows how full the SD card is and what the mods take of it.

![The Mods page listing built-in mods by category](../img/ui/mods.png)

## System

The page has four tabs.

**Display**

| Section | What it holds | More |
|---|---|---|
| Matrix hardware | Panel size, chain, GPIO mapping and the other library options (apply after a restart) | [Hardware](../getting-started/hardware.md#settings-for-your-parts) |
| Display & server | Default transition, brightness while the web interface is open, your place, web port, HTTPS | [Network, HTTPS and phone app](network-and-access.md) |
| Schedule | Brightness by time of day, and the switch for the whole schedule | [Playlist, schedule and screens](playlist.md#brightness-schedule) |
| Screens | Your own look for the boot, notification, update, Wi-Fi setup, IP address and idle screens | [Screens](playlist.md#screens-boot-notification-update-wi-fi-idle) |

**Network**

| Section | What it holds | More |
|---|---|---|
| Wi-Fi | Connection, saved networks, setup hotspot | [Wi-Fi away from home](network-and-access.md#wi-fi-away-from-home) |
| Notifications | Send one yourself, the webhook token and an example call | [Notifications and webhooks](../integrations/webhooks.md) |

**Data & backup**

| Section | What it holds | More |
|---|---|---|
| Export, Import | Your whole setup as one file to give to someone | [Sharing your setup](updates-and-maintenance.md#sharing-your-setup) |
| Automatic backups | The same file daily or weekly, also to a WebDAV server | [Automatic backups](updates-and-maintenance.md#automatic-backups) |

**Maintenance**

| Section | What it holds | More |
|---|---|---|
| Updates | Installed and latest version, install, roll back | [Updates and maintenance](updates-and-maintenance.md) |
| RAM and CPU | On the Pi: RAM, the load of each CPU core and the chip temperature over the last 15 minutes. A core reserved with `isolcpus` for the matrix refresh is marked *Matrix*: a high load there is normal. Below: whether the Pi's power supply dropped too low | [Flicker](../reference/troubleshooting.md#flicker) |
| Python runtime | Python version and how Dotstage's process behaves: running time, CPU use (100 % = one full core), threads, async tasks, event loop delay, garbage collector | |
| Log | The last 1000 lines since Dotstage started | [Troubleshooting](../reference/troubleshooting.md) |
| Security | Change the admin password | |

After a change, a bar with **Save** and **Discard** stays at the bottom until you use one of them.

**Restart** at the top restarts Dotstage. **Shut down** powers the Pi off cleanly, so you can unplug
it without risking the SD card. To start it again, unplug the power and plug it back in. The button
is there on installs with the updater (`install.sh` sets it up).

![The System page, Matrix hardware section](../img/ui/system.png)

## Apps

Pages that turn the matrix into a screen for something else: the **Pomodoro** remote, **Live** (mirror
a screen or camera, draw, music visualizer, small games) and **Retro games**. See [Apps](apps.md).
