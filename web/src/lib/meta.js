// Human-friendly names, icons and grouping for node types, services and form fields.
import {
  AudioLines, Bell, Calendar, CalendarDays, Circle, Clock, CloudSun, Cpu, Dice5, Film, Folder,
  Image, Images, Link, List, ListRestart, Minus, Pentagon, Puzzle, ScrollText, Sparkles, Square, Sun, Tag,
  Type, Zap, Blend, Shapes, Gauge, ChartArea, FlaskConical,
} from '@lucide/svelte'
import { t } from './i18n.js'

// category names are matching keys (NODE_META cat vs NODE_CATEGORIES): always the same t() key on both sides
const TEXT = t('Text'), DATA = t('Time & data'), MEDIA = t('Media'), SHAPES = t('Shapes'), STRUCTURE = t('Structure'), MODS = t('Mods')

export const NODE_META = {
  text: { label: t('Text'), icon: Type, cat: TEXT, desc: t('Free text with placeholders') },
  label: { label: t('Label'), icon: Tag, cat: TEXT, desc: t('Text in a box with background and border') },
  scrolling_text: { label: t('Scrolling text'), icon: ScrollText, cat: TEXT, desc: t('Text that scrolls by') },
  rotating_text: { label: t('Rotating text'), icon: ListRestart, cat: TEXT, desc: t('Several texts or values in one line, one after another') },
  clock: { label: t('Clock'), icon: Clock, cat: DATA, desc: t('Time of day, any format') },
  date: { label: t('Date'), icon: CalendarDays, cat: DATA, desc: t('Date, any format') },
  data_list: { label: t('Data list'), icon: List, cat: DATA, desc: t('List from a service, e.g. appointments') },
  notification_list: { label: t('Messages'), icon: Bell, cat: DATA, desc: t('The latest notifications') },
  icon: { label: t('Icon'), icon: Shapes, cat: SHAPES, desc: t('Pixel icon or one of 2000+ Lucide icons') },
  gradient: { label: t('Gradient'), icon: Blend, cat: SHAPES, desc: t('Color gradient, also transparent – e.g. to darken behind text') },
  graph: { label: t('Graph'), icon: ChartArea, cat: DATA, desc: t('Line, area or bar chart of a list or of a value over time') },
  progress: { label: t('Bar'), icon: Gauge, cat: DATA, desc: t('Progress of a value, e.g. seconds (%S) or {system.load}') },
  weather_icon: { label: t('Weather icon'), icon: CloudSun, cat: DATA, desc: t('Animated symbol for the current weather') },
  sky: { label: t('Sky'), icon: Sun, cat: MEDIA, desc: t('Sky by time of day or in a fixed color, with the weather: clouds, rain, thunderstorm, snow, fog, leaves or blossoms') },
  image: { label: t('Image'), icon: Image, cat: MEDIA, desc: t('Image from the assets') },
  gif: { label: t('GIF'), icon: Sparkles, cat: MEDIA, desc: t('Animated GIF or WebP') },
  slideshow: { label: t('Slideshow'), icon: Images, cat: MEDIA, desc: t('Images one after another with crossfade') },
  video: { label: t('Video'), icon: Film, cat: MEDIA, desc: t('Video from the assets (needs ffmpeg)') },
  rect: { label: t('Rectangle'), icon: Square, cat: SHAPES, desc: t('Rectangle, optionally rounded') },
  circle: { label: t('Circle'), icon: Circle, cat: SHAPES, desc: t('Circle around a center point') },
  line: { label: t('Line'), icon: Minus, cat: SHAPES, desc: t('Line between two points') },
  polygon: { label: t('Polygon'), icon: Pentagon, cat: SHAPES, desc: t('Polygon made of points') },
  pixel: { label: t('Pixel'), icon: Square, cat: SHAPES, desc: t('A single pixel') },
  group: { label: t('Group'), icon: Folder, cat: STRUCTURE, desc: t('Bundles elements, moves and clips them together') },
  now_playing: { label: t('Spotify'), icon: AudioLines, cat: MODS, desc: t('Cover, title, artist and progress') },
  bouncing_text: { label: t('Bouncing text'), icon: Sparkles, cat: MODS, desc: t('Example mod') },
}
export const NODE_CATEGORIES = [TEXT, DATA, MEDIA, SHAPES, STRUCTURE, MODS]

export function nodeMeta(type, schema) {
  return NODE_META[type] ?? {
    label: schema?.title ?? type, icon: Puzzle, cat: MODS, desc: schema?.description ?? '',
  }
}

// Categories of the "new scene" and "add service" pickers (English t() keys, in this order)
export const PICK_CATEGORIES = [
  'Clocks', 'Weather & environment', 'Calendar', 'Smart home & system', 'Finance & energy',
  'Travel & deliveries', 'Media & news', 'Effects', 'Text effects', 'Other',
]
// per mod; built-in mods with a lib/meta file set `cat` there
const MOD_CAT = { spotify: 'Media & news', google_calendar: 'Calendar' }
const TEMPLATE_CAT = {
  'clock-date': 'Clocks', weather: 'Weather & environment', forecast: 'Weather & environment',
  'sun-moon': 'Weather & environment', system: 'Smart home & system', dashboard: 'Smart home & system',
  morning: 'Smart home & system', 'night-clock': 'Clocks',
}

export const SERVICE_META = {
  weather: { label: t('Weather'), icon: CloudSun, cat: 'Weather & environment', desc: t('Current weather from open-meteo.com, no API key') },
  system: { label: t('System'), icon: Cpu, cat: 'Smart home & system', desc: t('Temperature, load, IP address and uptime of the Pi') },
  http_json: { label: t('JSON API'), icon: Link, cat: 'Smart home & system', desc: t('Values from any JSON API') },
  spotify: { label: t('Spotify'), icon: AudioLines, cat: 'Media & news', desc: t("What's playing right now (sign-in required)") },
  google_calendar: { label: t('Google Calendar'), icon: Calendar, cat: 'Calendar', desc: t('Upcoming events (sign-in required)') },
  time: { label: t('Date & time'), icon: Clock, cat: 'Smart home & system', desc: t('Hour, weekday … and time windows to show or hide elements') },
  testdata: { label: t('Test data'), icon: FlaskConical, cat: 'Smart home & system', desc: t('Fixed values to try out a scene') },
  dice: { label: t('Dice'), icon: Dice5, desc: t('Example mod: rolls dice regularly') },
}
export function serviceMeta(type, schema) {
  return SERVICE_META[type] ?? { label: schema?.title ?? type, icon: Zap, desc: schema?.description ?? '' }
}
export const serviceCat = (type) => SERVICE_META[type]?.cat ?? MOD_CAT[type] ?? 'Other'
export function templateCat(name) {
  const [mod, rest] = name.split('/')
  return (mod === 'dotstage' ? TEMPLATE_CAT[rest] ?? 'Media & news' : TEMPLATE_CAT[name] ?? MOD_CAT[mod]) ?? 'Other'
}
/** [[category, names], …] in PICK_CATEGORIES order; categories of third-party mods go before "Other". */
export function byCategory(names, catOf) {
  const cats = [...new Set([...PICK_CATEGORIES.slice(0, -1), ...names.map(catOf), 'Other'])]
  return cats.map((c) => [c, names.filter((n) => catOf(n) === c)]).filter(([, list]) => list.length)
}

// field label, group and help text (English keys, translated here); unknown fields fall back to the schema title.
// Group names are matching keys for GROUP_ORDER/COLLAPSED_GROUPS and pages' groupOrder: compare t() results.
const F = (label, group, help = '') => ({ label: t(label), group: t(group), help: help && t(help) })
export const FIELDS = {
  verify_tls: F('Verify TLS', 'Sign-in', 'Turn off only for a device on your network with a self-signed certificate (https)'),
  field: F('Field', 'Content', 'For lists of objects: which value, e.g. temp'),
  every: F('Sample every', 'Content', 'Seconds between two points'),
  style: F('Style', 'Appearance'),
  name: F('Name', 'General', 'Only for you, shown in the layer list'),
  visible: F('Visible', 'General'),
  when: F('Condition', 'General', 'Only drawn while this holds, e.g. spotify.is_playing is set'),
  x: F('X', 'Position'), y: F('Y', 'Position'),
  x2: F('X end', 'Position'), y2: F('Y end', 'Position'),
  w: F('Width', 'Position', '0 = as wide as the parent element'),
  h: F('Height', 'Position', '0 = as tall as the parent element'),
  r: F('Radius', 'Position'), size: F('Size', 'Position', 'In pixels. Weather: 0 = height of the parent element'),
  points: F('Points', 'Position', 'List of [x, y] relative to the position'),
  text: F('Text', 'Content', 'Placeholders like {weather.temp:.0f} are replaced'),
  format: F('Format', 'Content', 'strftime, e.g. %H:%M:%S or %d.%m.%Y'),
  asset: F('File', 'Content'), assets: F('Images', 'Content', 'Empty = all uploaded images'),
  key: F('Data source', 'Content', 'Key of a list, e.g. calendar._events'),
  service: F('Service ID', 'Content'), lines: F('Lines', 'Content'),
  empty_text: F('Text when empty', 'Content'), show_time: F('Show time', 'Content'),
  empty_color: F('Color when empty', 'Appearance', 'Color of the text shown when there is nothing to show'),
  font: F('Font', 'Appearance'), color: F('Color', 'Appearance'),
  color2: F('Gradient to', 'Appearance', 'Second color: gradient from top to bottom (left to right for bars)'),
  scale: F('Scale', 'Appearance', 'Font 2×–4× larger, smoothed'),
  colors: F('Colors', 'Appearance', 'Gradient through all colors; with alpha (#000000a0) semi-transparent'),
  direction: F('Direction', 'Appearance'), icon: F('Icon', 'Content'),
  blink: F('Blinking colon', 'Appearance'), lang: F('Language', 'Content', 'Language for %a %A %b %B'),
  always: F('Always scroll', 'Motion', 'Even if the text fits in the box'),
  texts: F('Texts', 'Content', 'One per line, shown one after another; placeholders like {weather.temp:.0f} are replaced'),
  animation: F('Change', 'Motion', 'How the next text comes in'),
  switch_time: F('Change time', 'Motion', 'Seconds the change takes'),
  scroll: F('Scroll', 'Motion', 'Auto: only texts wider than the box, until their end shows. Always: every text runs through once'),
  value: F('Value', 'Content', 'Placeholder like {system.load} or time format like %S'),
  min: F('Minimum', 'Content'), max: F('Maximum', 'Content'), track: F('Background', 'Appearance'),
  prefix: F('Prefix', 'Content', 'Shown before the text in its own color, e.g. {when}'),
  prefix_font: F('Prefix font', 'Appearance'), prefix_color: F('Prefix color', 'Appearance'),
  stacked: F('Two lines', 'Appearance', 'Prefix on its own line above the text'),
  marker: F('Marker', 'Appearance', 'Colored bar at the start of the line'),
  time_color: F('Time color', 'Appearance'), time_font: F('Time font', 'Appearance'),
  small_font: F('Small font', 'Appearance'), tint: F('Cover color as background', 'Appearance'),
  fill: F('Fill', 'Appearance'), outline: F('Outline', 'Appearance'),
  background: F('Background', 'Appearance'), border: F('Border color', 'Appearance'),
  border_width: F('Border width', 'Appearance'), width: F('Line width', 'Appearance'),
  radius: F('Corner radius', 'Appearance'), shadow: F('Shadow', 'Appearance', 'Readable text on images'),
  align: F('Alignment', 'Appearance'), padding: F('Padding', 'Appearance'),
  fit: F('Fit', 'Appearance', 'cover fills and crops, contain fits entirely'),
  artist_color: F('Artist color', 'Appearance'), bar_color: F('Bar color', 'Appearance'),
  artist_speed: F('Artist speed', 'Motion', 'Pixels per second'),
  cover_accent: F('Accent from cover', 'Appearance', 'Artist and progress bar take a bright color from the cover'),
  speed: F('Speed', 'Motion', 'Text: pixels per second. Effects: 1 = normal'), gap: F('Gap', 'Motion'),
  interval: F('Interval', 'Motion', 'Seconds per image or text, or between fetches'),
  fade: F('Crossfade', 'Motion', 'Seconds'), fps: F('Frames/s', 'Motion'),
  loop: F('Loop', 'Motion'), duration: F('Duration', 'General', 'Seconds in the playlist'),
  transition: F('Transition', 'General', 'How this scene appears; empty = default from the settings'),
  transition_time: F('Transition time', 'General', 'Seconds; empty = default from the settings'),
  filters: F('Filters', 'Filters', 'Applied top to bottom to what this element draws'),
  motion: F('Animation', 'Animation', 'Simple movements, combined; they start when the scene appears'),
  update_hz: F('Update rate', 'Timing', 'How often per second data/motion is updated (0 = once)'),
  render_hz: F('Max. redraw', 'Timing', 'Redraw at most this often per second (0 = unlimited)'),
  // services
  enabled: F('Active', 'General'), latitude: F('Latitude', 'Location', 'Empty = your place from the settings; e.g. 52.52 for Berlin (north is positive)'),
  longitude: F('Longitude', 'Location', 'Empty = your place from the settings; e.g. 13.41 for Berlin (east is positive)'),
  url: F('URL', 'Fetching'), headers: F('Headers', 'Fetching'), fields: F('Fields', 'Fetching', 'Name → path in the JSON, e.g. data.0.price'),
  client_id: F('Client ID', 'Sign-in'), client_secret: F('Client secret', 'Sign-in'),
  calendar_id: F('Calendar ID', 'Fetching'), days: F('Days ahead', 'Fetching'), max_events: F('Max. events', 'Fetching'),
  sides: F('Sides', 'General'),
  values: F('Values', 'Values', 'Name → value; numbers, true/false and JSON lists are read as such'),
  replaces: F('Replaces service', 'Values', 'ID of a real service (e.g. weather): this one takes its place while it is on; empty = own ID'),
}
export const GROUP_ORDER = ['General', 'Content', 'Location', 'Sign-in', 'Fetching', 'Position', 'Appearance', 'Motion', 'More', 'Filters', 'Animation', 'Timing'].map((g) => t(g))
export const COLLAPSED_GROUPS = [t('Timing')]

// matrix/settings fields
export const SETTINGS_FIELDS = {
  transition: F('Scene transition', 'Display', 'Default when scenes change; a scene can choose its own'),
  transition_time: F('Transition time', 'Display', 'Seconds'),
  web_brightness: F('Brightness while open', 'Display', 'While the web interface is open in a browser; back to normal about 10 s after it is closed or in the background. 0 = unchanged'),
  rows: F('Rows per panel', 'Panel'), cols: F('Columns per panel', 'Panel'),
  chain_length: F('Panels in chain', 'Panel'), parallel: { ...F('Parallel chains', 'Panel'), slider: false }, // a count like chain_length, not an amount
  hardware_mapping: F('GPIO mapping', 'Panel', 'regular, adafruit-hat, adafruit-hat-pwm, compute-module'),
  brightness: F('Brightness', 'Image'), gpio_slowdown: F('GPIO slowdown', 'Timing', 'Pi 3: 1-2, Pi 4: 2-4 – higher if it flickers'),
  pwm_bits: F('PWM bits', 'Image'), pwm_lsb_nanoseconds: F('PWM LSB (ns)', 'Timing'),
  pwm_dither_bits: F('Dither bits', 'Image'), scan_mode: F('Scan mode', 'Panel type'),
  multiplexing: F('Multiplexing', 'Panel type'), row_address_type: F('Row addressing', 'Panel type'),
  panel_type: F('Panel chip', 'Panel type', 'e.g. FM6126A'), led_rgb_sequence: F('Color order', 'Image', 'e.g. RBG if colors are swapped'),
  pixel_mapper_config: F('Pixel mapper', 'Panel', 'e.g. U-mapper;Rotate:180'),
  limit_refresh_rate_hz: F('Refresh limit (Hz)', 'Timing'), disable_hardware_pulsing: F('Hardware pulsing off', 'Timing'),
  show_refresh_rate: F('Show refresh rate', 'Timing'), inverse_colors: F('Invert colors', 'Image'),
  backend: F('Output', 'Display', 'auto uses the matrix if available'), fps: F('Frame rate', 'Display'),
  web_host: F('Web address', 'Server'), web_port: F('Web port', 'Server'),
  https: F('HTTPS', 'Server', 'Encrypted access; needed for app install, camera and microphone. Browsers are sent there.'),
  https_port: F('HTTPS port', 'Server'),
  https_cert: F('Own certificate', 'Server', "Optional: path to a PEM file on the Pi (e.g. from Tailscale or Let's Encrypt); empty = Dotstage's own"),
  https_key: F('Own key', 'Server', 'Its private key (PEM path)'),
  auto_update: F('Automatic updates', 'Updates'),
  update_prereleases: F('Include pre-releases', 'Updates', 'Test versions before a release: they can have bugs. Without it you get them only once they are released.'), notify_token: F('Webhook token', 'Notifications'),
  latitude: F('Latitude', 'Location', 'Your place: weather, air quality, rain, fuel … use it unless a service has its own coordinates. In Google Maps: right-click your place, the first entry shows both numbers'),
  longitude: F('Longitude', 'Location', 'e.g. 13.41 for Berlin (east is positive)'),
}

// Extensions (built-in mods): lib/meta/<name>.js -> export default {
//   cat: 'Clocks',                                picker category of the mod's services and templates
//   label: 'Clocks', icon: Clock,                 name/icon on the Mods page (default: its first service/element)
//   page: 'Pomodoro timer for the phone',          mods with a web page: short text in the Apps menu
//   app: 'Pomodoro',                               its name there (default: label)
//   categories: ['Clocks'],                       new palette categories (English)
//   templateCats: { 'my-clock': 'Clocks' },        a template's own picker category (default: cat)
//   nodes: { type: { label, icon, cat, desc } },   English strings, translated here
//   services: { type: { label, icon, desc } },
//   fields: { key: [label, group, help?] },
// } with German texts in lib/i18n/de/<name>.js. Plain data only: these files must not import meta.js.
const MOD_META = {}
const TYPE_FIELDS = { // node/service type -> its own field labels (mods: from their meta file)
  sky: {
    kind: F('Weather', 'Appearance', 'auto = from the weather service; clear = only the sky'),
    intensity: F('Intensity', 'Appearance', 'How much falls; clouds and fog: how much of the sky'),
    background: F('Background', 'Appearance', 'Empty = sky color by time of day; a color = always this color'),
    service: F('Service ID', 'Content', 'Weather service: its weather for auto, sunrise and sunset for the sky color'),
  },
  graph: { points: F('Points', 'Content', 'How many of the newest values are shown') },
  time: {
    windows: F('Time windows', 'Time windows', 'Each one is true inside, false outside; to before from runs over midnight'),
    name: F('Name', 'Time windows', 'Data key, e.g. night gives {time.night}'),
    start: F('From', 'Time windows'), end: F('To', 'Time windows'), days: F('Days', 'Time windows', 'None selected = every day'),
  },
}
for (const [path, ext] of Object.entries(import.meta.glob('./meta/*.js', { eager: true, import: 'default' }))) {
  const mod = path.slice(7, -3) // './meta/<mod>.js'
  if (ext.cat) MOD_CAT[mod] = ext.cat
  for (const [name, cat] of Object.entries(ext.templateCats ?? {})) TEMPLATE_CAT[`${mod}/${name}`] = cat
  const first = Object.values(ext.services ?? {})[0] ?? Object.values(ext.nodes ?? {})[0]
  const label = t(ext.label ?? first?.label ?? mod)
  MOD_META[mod] = { label, app: ext.app ? t(ext.app) : label, icon: ext.icon ?? first?.icon, page: t(ext.page ?? '') }
  for (const c of ext.categories ?? []) {
    if (!NODE_CATEGORIES.includes(t(c))) NODE_CATEGORIES.splice(NODE_CATEGORIES.indexOf(MODS), 0, t(c))
  }
  for (const [type, m] of Object.entries(ext.nodes ?? {})) {
    NODE_META[type] = { ...m, label: t(m.label), cat: t(m.cat ?? 'Mods'), desc: t(m.desc ?? '') }
  }
  for (const [type, m] of Object.entries(ext.services ?? {})) {
    SERVICE_META[type] = { cat: ext.cat ?? SERVICE_META[type]?.cat, ...m, label: t(m.label), desc: t(m.desc ?? '') }
  }
  const own = Object.fromEntries(Object.entries(ext.fields ?? {}).map(([key, f]) => [key, F(...f)]))
  for (const [key, f] of Object.entries(own)) FIELDS[key] ??= f
  for (const type of [...Object.keys(ext.nodes ?? {}), ...Object.keys(ext.services ?? {})]) TYPE_FIELDS[type] = own
}

/** Form labels for a node/service type: its own mod's fields win over same-named ones of other mods. */
export const fieldsFor = (type) => ({ ...FIELDS, ...TYPE_FIELDS[type] })

/** Name, icon, category and app text of a mod; third-party mods without a meta file get their name. */
export function modMeta(name) {
  const m = MOD_META[name] ?? (SERVICE_META[name] && { label: SERVICE_META[name].label, icon: SERVICE_META[name].icon })
  return { label: name, app: m?.label ?? name, icon: Puzzle, page: '', ...m, cat: MOD_CAT[name] ?? 'Other' }
}
/** Mods with their own page that is reachable now. */
export const appsOf = (mods) => mods.filter((m) => m.page && m.enabled)
