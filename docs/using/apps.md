# Apps: games, live pictures, Pomodoro

For anyone who wants to use the panel as a screen for something other than scenes. At the end you can
play games, mirror a screen or camera, draw on the panel and run a Pomodoro timer from your phone.

Apps are pages in the web interface (**Apps** in the navigation and on the overview). While Live, Doom or
Retro games is open, its picture is shown on top of the playlist; closing or pausing it returns the
matrix to the playlist. Each app comes from a built-in mod and disappears when you turn that mod off on
the **Mods** page.

<!-- PHOTO P5: a phone in hand next to the panel, Live → Draw or Retro games running (see the photo shot list) -->
<p align="center"><img src="../img/photos/placeholder-p5.svg" alt="Placeholder: photo of a phone drawing on the panel, coming soon" width="600"></p>

## Live: mirror, draw, visualizer, games
**Apps → Live** (`/ext/live/`). Each page renders at the matrix
size in the browser and shows its picture on top of the playlist while it is open (the stream works like
the Retro page's; leaving the page or pressing Stop ends it at once). **Mirror** shares a screen, a
browser tab or the camera (front/back switch on phones), about 25 times a second, *fill* (the middle,
sides cut) or *whole picture*; it keeps running while the shared tab is in front. **Draw** is a pixel
board at matrix size for mouse, pen or finger: pen sizes 1–3, eraser, fill bucket, color picker and
palette, undo (Ctrl+Z) and clear; every stroke appears live, and **Save as image** stores the drawing as
a PNG under Assets → Images (erased pixels stay transparent) for use in scenes. **Visualizer** turns the
microphone into spectrum bars with peak dots, a waveform or a radial burst in five color themes, with a
sensitivity slider; the sound never leaves the browser. Camera, screen sharing and microphone need a
secure page (HTTPS or localhost); over plain `http://dotstage.local` the pages explain how to allow the
address in Chrome/Edge (`chrome://flags/#unsafely-treat-insecure-origin-as-secure`). Drawing works
everywhere. The element **Live picture** (`live_screen`) shows the same picture in your own scenes.
**Games** plays five small games right on the matrix: Snake, Paddle duel (against a beatable computer or a friend on the same device), Stack (a falling-block puzzle), Dash and Blocks. They are drawn pixel by pixel at the matrix size and adapt to 64x64 and 64x32. Play with the keyboard (arrows/WASD, X or Space, Enter pauses), one or two gamepads, or the phone's touch gamepad; *Controller mode* turns the phone into a full-screen landscape gamepad while the matrix is the screen. In Paddle duel on a phone, each player drags in their half of the screen. High scores are kept in the browser, sound can be muted, and pausing or closing the page returns the matrix to its playlist. **Dash** is an endless runner: a little robot races over scrolling hills, jumping rocks, crates and spikes (hold to jump higher) and ducking under drones as the speed rises and day turns to night. **Blocks** is a side-view world made of blocks, built from a random seed with hills, trees, caves, ore and water: walk and jump, mine blocks into a six-slot hotbar and place them again. The world is saved in the browser; on the title screen ←/→ picks between continuing it and starting a new one.

## Retro games
**Apps → Retro games** in the sidebar or on the overview (`/ext/retro/`). Load a `.nes`, `.gb`,
`.gbc` or `.gba` ROM in the browser; the game runs there (sound included) with keyboard (arrows, X = A, Y/Z = B, A/S = L/R, Enter = Start,
Ctrl = Select), a gamepad or, on phones, an on-screen gamepad; **Controller mode** turns the phone
into a fullscreen landscape gamepad (big D-pad you can slide across, A/B, Start/Select, L/R for Game Boy Advance, pause and
quick save) while you watch the matrix. About 30 times a second the picture
is scaled to the matrix (*fill*: the middle, sides cut; *whole picture*: letterboxed) and shown on
top of the playlist until you pause or close the page. The element **Retro game** (`retro_screen`) shows
the same picture in your own scenes. **Matrix look** tunes that picture (the
preview shows the result): zoom into the middle, brightness, contrast, depth (gamma: darker mid
tones, against the bright blob many games become on LEDs), saturation and sharpen (keeps thin
lines after downscaling); **LED preset** is a good start, a double-click puts a slider back. **Sound**: mute button
(also `M` and in the controller bar) and a volume slider, kept per browser. ROMs are not included; a ROM you open stays
in the browser unless you keep it in the **library**: after opening one the page asks whether to
save it on the Pi, and **Upload ROMs** adds several at once (`<data>/mod-data/retro/roms/`, max.
32 MB each, only behind your login). The library shows each game with a picture of where you last
played, its system, when it was last played and whether it has save games; a tap starts it on any
device. Rename or delete it there (its save games can stay for later). **Save games are stored on the Pi** (`<data>/mod-data/retro/saves/`, per ROM), so they
work on every device: what a game saves itself (e.g. Zelda) is backed up automatically every few
seconds and restored when the ROM is loaded again; **Quick save / Quick load** keeps one snapshot
per game at any point, also for games without save memory. Game Boy games fit a 64×64 matrix best (160×144, cropped to the middle); for the original
Game Boy, **Palette** cycles through 84 color schemes. **Game Boy Advance** games are 240×160, a wide
3:2 picture: on a 64×64 matrix *fill* shows the middle 160×160 (the outer thirds are cut, so corner
displays may be missing; *whole picture* gives 64×43), on 64×32 they fit well (48×32). On a gamepad,
LB/RB are L/R. Emulators: [jsnes](https://github.com/bfirsh/jsnes) (Apache-2.0),
[binjgb](https://github.com/binji/binjgb) (MIT) and [mGBA](https://mgba.io) (MPL-2.0; a
single-threaded WebAssembly build, so it runs over plain `http://`; how it was built is in
`retro/web/vendor/mgba-SOURCE.txt`). Turn the mod off on the
Mods page if you don't need it.

## Doom
**Apps → Doom** (`/ext/doom/`) plays the shareware episode of Doom (*Knee-Deep in the Dead*, nine
levels) in the browser and shows it on the matrix like the Retro page: about 30 times a second, on top
of the playlist until you pause or close the page. The engine is
[jacobenget/doom.wasm](https://github.com/jacobenget/doom.wasm) (GPL-2.0, based on Chocolate Doom, the
shareware WAD built in). It is **not shipped with Dotstage**: the first start downloads it (4.5 MB) from
a fixed version on GitHub, checks its SHA-256 and keeps it in `<data>/mod-data/doom/doom.wasm`, so the Pi
needs internet once. The engine has **no sound**, and you can't load your own WADs yet.

The picture keeps Doom's original 4:3 shape (320×200 was made for a 4:3 monitor). *Fill* cuts the sides
to fit a square matrix; *whole picture* letterboxes it (64×48 on a 64×64 panel). Press **+** in the game
(or **−**) to change the view size: without the status bar the scene is bigger on the matrix.

- **Keyboard**: arrows move and turn, Ctrl fires, Space uses/opens, Shift runs, Alt + arrows or `,` `.`
  strafe, 1–7 pick a weapon, Tab shows the map, Esc opens the menu, F2/F3 save/load, F6/F9 quick
  save/load. **Always run** (on by default) holds Shift for you.
- **Gamepad** (standard layout): left stick moves and strafes, right stick turns, D-pad moves/turns and
  steers the menus, RT fires, A uses and confirms (also Doom's "press Y"), B goes back, LB/RB or Y
  cycle the weapons, LT runs, View shows the map, Start opens the menu.
- **Phone**: an on-screen pad (slide-able D-pad, FIRE, USE, MENU, MAP, WPN, OK); **Controller mode**
  makes it a fullscreen landscape gamepad while you watch the matrix.

**Save games** use Doom's own six slots (menu → Save Game) and are stored on the Pi
(`<data>/mod-data/doom/saves/`), so they work on every device. The element **Doom game**
(`doom_screen`) shows the same picture in your own scenes.

## Pomodoro

**Apps → Pomodoro** (`/ext/clocks/`) has big Start/Pause, Skip and Reset
buttons. The timer runs on Dotstage, so it survives page reloads but not a restart. When a phase runs
out, Dotstage shows a notification and the next phase waits for Start; Skip keeps it running. The minutes
come from the `pomodoro` element of the scene on screen (or else of any saved scene). Routes (login
required): `GET /api/ext/clocks/pomodoro/state` and `POST /api/ext/clocks/pomodoro/{start|pause|skip|reset}`.
The data keys `pomodoro.phase` (`focus`, `short`, `long`) and `pomodoro.running` work in playlist
conditions, e.g. give the Pomodoro scene the condition `pomodoro.running` *is set* so it stays on
while the timer runs.
