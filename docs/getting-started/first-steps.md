# First steps

For anyone who has just installed Dotstage, on a Pi or [on a PC](try-on-your-pc.md). At the end you
have a few scenes with your own data running as a playlist on the panel.

## 1. Set the password

Open the web interface: `http://dotstage.local` (or `http://<hostname>.local`, or the address the
installer printed). On the first visit it asks for an admin password, then offers to add Wi-Fi
networks and ends on **System → Matrix hardware** for the size of your panels. If you put a password
into `dotstage.conf` or gave one to the installer, log in with that.

The **First steps** card on the Overview lists what is still missing: check the panel, set your place, create
a scene, add a service. It disappears once the last three are done.

The matrix shows *Welcome* until you add a scene; you can redesign that screen under System → **Screens** (*Idle*).

## 2. Set your place

**System → Display & server → Location**: search for your town or address, or enter the coordinates.
Weather, air quality, rain, aircraft, earthquakes, fuel prices, weather warnings and the ISS tracker use this place
unless you give them their own.

## 3. Create scenes from templates

**Scenes → New scene** offers 130 templates, from clocks and weather to departures, calendars and
effects. The picker shows each template at your matrix size and lists the data sources it needs.

![The Scenes page with scenes made from templates](../img/ui/scenes.png)

A new scene opens in the editor. Under the title, **Data from** shows the data sources it reads: green
means set up; for a missing one, **set up** creates it with the right type and comes back to the scene.
Many sources need nothing but your place (weather, air quality); some need an address or a key, and
their form explains where to get it. More in [Data sources](../integrations/data-sources.md).

## 4. Change what you like

Click an element on the canvas or in the layer list and change it on the right: text, colors, font,
position. **Live edit** puts the scene on the panel while you work, so you see every change on the
real LEDs. **Save** when you're done.

![The scene editor with the weather scene open](../img/ui/editor.png)

The editor is described in detail in [Scenes and the editor](../using/scenes.md).

## 5. Build the playlist

**Playlist → + Scene** adds scenes in the order they should play, each with its own duration. The
clock button limits an entry to a time of day (a commute scene only on weekday mornings), the funnel
button to a condition (the music scene only while something plays). See
[Playlist, schedule and screens](../using/playlist.md).

![A playlist with a time window on one entry](../img/ui/playlist.png)

## 6. Dim it at night

**System → Schedule** sets the brightness by time of day, for example 0 % from 23:00 to 07:00. At 0 %
Dotstage stops drawing and fetching until the next window.

## Where to go from here

- Put the web interface on your phone's home screen: [Network, HTTPS and phone app](../using/network-and-access.md#on-the-phone-as-an-app).
- Show Home Assistant entities and send notifications: [Home Assistant](../integrations/home-assistant.md).
- Play games or draw on the panel from your phone: [Apps](../using/apps.md).
- A tour of every page: [The web interface](../using/web-interface.md).
