// Human-friendly names, icons and grouping for node types, services and form fields.
import {
  AudioLines, Bell, Calendar, CalendarDays, Circle, Clock, CloudSun, Cpu, Dice5, Film, Folder,
  Image, Images, Link, List, Minus, Pentagon, Puzzle, ScrollText, Sparkles, Square, Sun, Tag,
  Type, Zap, Blend, Shapes, Gauge,
} from '@lucide/svelte'

export const NODE_META = {
  text: { label: 'Text', icon: Type, cat: 'Text', desc: 'Freier Text mit Platzhaltern' },
  label: { label: 'Label', icon: Tag, cat: 'Text', desc: 'Text in einem Kasten mit Hintergrund und Rahmen' },
  scrolling_text: { label: 'Lauftext', icon: ScrollText, cat: 'Text', desc: 'Text, der durchläuft' },
  clock: { label: 'Uhr', icon: Clock, cat: 'Zeit & Daten', desc: 'Uhrzeit, Format frei wählbar' },
  date: { label: 'Datum', icon: CalendarDays, cat: 'Zeit & Daten', desc: 'Datum, Format frei wählbar' },
  data_list: { label: 'Datenliste', icon: List, cat: 'Zeit & Daten', desc: 'Liste aus einem Service, z. B. Termine' },
  notification_list: { label: 'Nachrichten', icon: Bell, cat: 'Zeit & Daten', desc: 'Die letzten Benachrichtigungen' },
  icon: { label: 'Icon', icon: Shapes, cat: 'Formen', desc: 'Kleines Pixel-Icon: Glocke, Note, Kalender, Pfeile …' },
  gradient: { label: 'Verlauf', icon: Blend, cat: 'Formen', desc: 'Farbverlauf, auch transparent – z. B. zum Abdunkeln hinter Text' },
  progress: { label: 'Balken', icon: Gauge, cat: 'Zeit & Daten', desc: 'Fortschritt eines Werts, z. B. Sekunden (%S) oder {system.load}' },
  weather_icon: { label: 'Wetter-Icon', icon: CloudSun, cat: 'Zeit & Daten', desc: 'Animiertes Symbol zum aktuellen Wetter' },
  sky: { label: 'Himmel', icon: Sun, cat: 'Medien', desc: 'Animierter Hintergrund je nach Tageszeit und Wetter' },
  image: { label: 'Bild', icon: Image, cat: 'Medien', desc: 'Bild aus den Assets' },
  gif: { label: 'GIF', icon: Sparkles, cat: 'Medien', desc: 'Animiertes GIF oder WebP' },
  slideshow: { label: 'Diashow', icon: Images, cat: 'Medien', desc: 'Bilder nacheinander mit Überblendung' },
  video: { label: 'Video', icon: Film, cat: 'Medien', desc: 'Video aus den Assets (braucht ffmpeg)' },
  rect: { label: 'Rechteck', icon: Square, cat: 'Formen', desc: 'Rechteck, optional abgerundet' },
  circle: { label: 'Kreis', icon: Circle, cat: 'Formen', desc: 'Kreis um einen Mittelpunkt' },
  line: { label: 'Linie', icon: Minus, cat: 'Formen', desc: 'Linie zwischen zwei Punkten' },
  polygon: { label: 'Polygon', icon: Pentagon, cat: 'Formen', desc: 'Vieleck aus Punkten' },
  pixel: { label: 'Pixel', icon: Square, cat: 'Formen', desc: 'Ein einzelner Pixel' },
  group: { label: 'Gruppe', icon: Folder, cat: 'Struktur', desc: 'Fasst Elemente zusammen, verschiebt und beschneidet sie gemeinsam' },
  now_playing: { label: 'Spotify', icon: AudioLines, cat: 'Mods', desc: 'Cover, Titel, Interpret und Fortschritt' },
  bouncing_text: { label: 'Hüpfender Text', icon: Sparkles, cat: 'Mods', desc: 'Beispiel-Mod' },
}
export const NODE_CATEGORIES = ['Text', 'Zeit & Daten', 'Medien', 'Formen', 'Struktur', 'Mods']

export function nodeMeta(type, schema) {
  return NODE_META[type] ?? {
    label: schema?.title ?? type, icon: Puzzle, cat: 'Mods', desc: schema?.description ?? '',
  }
}

export const SERVICE_META = {
  weather: { label: 'Wetter', icon: CloudSun, desc: 'Aktuelles Wetter von open-meteo.com, ohne API-Key' },
  system: { label: 'System', icon: Cpu, desc: 'Temperatur, Last, IP-Adresse und Laufzeit des Pi' },
  http_json: { label: 'JSON-API', icon: Link, desc: 'Werte aus einer beliebigen JSON-Schnittstelle' },
  spotify: { label: 'Spotify', icon: AudioLines, desc: 'Was gerade läuft (Anmeldung nötig)' },
  google_calendar: { label: 'Google Kalender', icon: Calendar, desc: 'Nächste Termine (Anmeldung nötig)' },
  dice: { label: 'Würfel', icon: Dice5, desc: 'Beispiel-Mod: würfelt regelmäßig' },
}
export function serviceMeta(type, schema) {
  return SERVICE_META[type] ?? { label: schema?.title ?? type, icon: Zap, desc: schema?.description ?? '' }
}

// field label, group and help text; unknown fields fall back to the schema title
const F = (label, group, help = '') => ({ label, group, help })
export const FIELDS = {
  name: F('Name', 'Allgemein', 'Nur für dich, erscheint in der Ebenenliste'),
  visible: F('Sichtbar', 'Allgemein'),
  x: F('X', 'Position'), y: F('Y', 'Position'),
  x2: F('X Ende', 'Position'), y2: F('Y Ende', 'Position'),
  w: F('Breite', 'Position', '0 = so breit wie das Elternelement'),
  h: F('Höhe', 'Position', '0 = so hoch wie das Elternelement'),
  r: F('Radius', 'Position'), size: F('Größe', 'Position', '0 = Höhe des Elternelements'),
  points: F('Punkte', 'Position', 'Liste von [x, y] relativ zur Position'),
  text: F('Text', 'Inhalt', 'Platzhalter wie {weather.temp:.0f} werden ersetzt'),
  format: F('Format', 'Inhalt', 'strftime, z. B. %H:%M:%S oder %d.%m.%Y'),
  asset: F('Datei', 'Inhalt'), assets: F('Bilder', 'Inhalt', 'Leer = alle hochgeladenen Bilder'),
  key: F('Datenquelle', 'Inhalt', 'Schlüssel einer Liste, z. B. calendar._events'),
  service: F('Service-ID', 'Inhalt'), lines: F('Zeilen', 'Inhalt'),
  empty_text: F('Text wenn leer', 'Inhalt'), show_time: F('Uhrzeit zeigen', 'Inhalt'),
  font: F('Schrift', 'Darstellung'), color: F('Farbe', 'Darstellung'),
  color2: F('Verlauf bis', 'Darstellung', 'Zweite Farbe: Verlauf von oben nach unten (bei Balken von links nach rechts)'),
  scale: F('Vergrößerung', 'Darstellung', 'Schrift 2×–4× größer, geglättet'),
  colors: F('Farben', 'Darstellung', 'Verlauf durch alle Farben; mit Alpha (#000000a0) halbtransparent'),
  direction: F('Richtung', 'Darstellung'), icon: F('Icon', 'Inhalt'),
  blink: F('Doppelpunkt blinkt', 'Darstellung'), lang: F('Sprache', 'Inhalt', 'Sprache für %a %A %b %B'),
  always: F('Immer laufen', 'Bewegung', 'Auch wenn der Text in den Kasten passt'),
  value: F('Wert', 'Inhalt', 'Platzhalter wie {system.load} oder Zeitformat wie %S'),
  min: F('Minimum', 'Inhalt'), max: F('Maximum', 'Inhalt'), track: F('Hintergrund', 'Darstellung'),
  prefix: F('Vorspann', 'Inhalt', 'Steht vor dem Text in eigener Farbe, z. B. {when}'),
  prefix_font: F('Schrift Vorspann', 'Darstellung'), prefix_color: F('Farbe Vorspann', 'Darstellung'),
  stacked: F('Zweizeilig', 'Darstellung', 'Vorspann in eigener Zeile über dem Text'),
  marker: F('Markierung', 'Darstellung', 'Farbiger Balken am Zeilenanfang'),
  time_color: F('Farbe Uhrzeit', 'Darstellung'), time_font: F('Schrift Uhrzeit', 'Darstellung'),
  small_font: F('Kleine Schrift', 'Darstellung'), tint: F('Cover-Farbe als Hintergrund', 'Darstellung'),
  fill: F('Füllung', 'Darstellung'), outline: F('Rahmen', 'Darstellung'),
  background: F('Hintergrund', 'Darstellung'), border: F('Rahmenfarbe', 'Darstellung'),
  border_width: F('Rahmenstärke', 'Darstellung'), width: F('Linienstärke', 'Darstellung'),
  radius: F('Eckenradius', 'Darstellung'), shadow: F('Schatten', 'Darstellung', 'Gut lesbarer Text auf Bildern'),
  align: F('Ausrichtung', 'Darstellung'), padding: F('Innenabstand', 'Darstellung'),
  fit: F('Einpassen', 'Darstellung', 'cover füllt und schneidet ab, contain passt ganz hinein'),
  artist_color: F('Farbe Interpret', 'Darstellung'), bar_color: F('Farbe Balken', 'Darstellung'),
  particles: F('Partikel', 'Darstellung', 'Regentropfen, Schneeflocken, Sterne'),
  speed: F('Tempo', 'Bewegung', 'Pixel pro Sekunde'), gap: F('Abstand', 'Bewegung'),
  interval: F('Intervall', 'Bewegung', 'Sekunden pro Bild bzw. zwischen Abrufen'),
  fade: F('Überblendung', 'Bewegung', 'Sekunden'), fps: F('Bilder/s', 'Bewegung'),
  loop: F('Endlos', 'Bewegung'), duration: F('Anzeigedauer', 'Allgemein', 'Sekunden in der Playlist'),
  update_hz: F('Aktualisierung', 'Timing', 'Wie oft pro Sekunde Daten/Bewegung aktualisiert werden (0 = einmal)'),
  render_hz: F('Max. Zeichnen', 'Timing', 'Höchstens so oft pro Sekunde neu zeichnen (0 = unbegrenzt)'),
  // services
  enabled: F('Aktiv', 'Allgemein'), latitude: F('Breitengrad', 'Ort'), longitude: F('Längengrad', 'Ort'),
  url: F('URL', 'Abruf'), headers: F('Header', 'Abruf'), fields: F('Felder', 'Abruf', 'Name → Pfad im JSON, z. B. data.0.price'),
  client_id: F('Client-ID', 'Anmeldung'), client_secret: F('Client-Secret', 'Anmeldung'),
  calendar_id: F('Kalender-ID', 'Abruf'), days: F('Tage voraus', 'Abruf'), max_events: F('Max. Termine', 'Abruf'),
  sides: F('Seiten', 'Allgemein'),
}
export const GROUP_ORDER = ['Allgemein', 'Inhalt', 'Ort', 'Anmeldung', 'Abruf', 'Position', 'Darstellung', 'Bewegung', 'Weitere', 'Timing']
export const COLLAPSED_GROUPS = ['Timing']

// matrix/settings fields
export const SETTINGS_FIELDS = {
  rows: F('Zeilen pro Panel', 'Panel'), cols: F('Spalten pro Panel', 'Panel'),
  chain_length: F('Panels in Kette', 'Panel'), parallel: F('Parallele Ketten', 'Panel'),
  hardware_mapping: F('GPIO-Belegung', 'Panel', 'regular, adafruit-hat, adafruit-hat-pwm, compute-module'),
  brightness: F('Helligkeit', 'Bild'), gpio_slowdown: F('GPIO-Verzögerung', 'Timing', 'Pi 3: 1-2, Pi 4: 2-4 – höher bei Flackern'),
  pwm_bits: F('PWM-Bits', 'Bild'), pwm_lsb_nanoseconds: F('PWM-LSB (ns)', 'Timing'),
  pwm_dither_bits: F('Dither-Bits', 'Bild'), scan_mode: F('Scan-Modus', 'Panel-Typ'),
  multiplexing: F('Multiplexing', 'Panel-Typ'), row_address_type: F('Zeilen-Adressierung', 'Panel-Typ'),
  panel_type: F('Panel-Chip', 'Panel-Typ', 'z. B. FM6126A'), led_rgb_sequence: F('Farbreihenfolge', 'Bild', 'z. B. RBG bei vertauschten Farben'),
  pixel_mapper_config: F('Pixel-Mapper', 'Panel', 'z. B. U-mapper;Rotate:180'),
  limit_refresh_rate_hz: F('Refresh-Limit (Hz)', 'Timing'), disable_hardware_pulsing: F('Hardware-Pulsing aus', 'Timing'),
  show_refresh_rate: F('Refresh-Rate anzeigen', 'Timing'), inverse_colors: F('Farben invertieren', 'Bild'),
  drop_priv_user: F('Rechte abgeben an', 'System'), drop_priv_group: F('Gruppe', 'System'),
  backend: F('Ausgabe', 'Anzeige', 'auto nutzt die Matrix, wenn vorhanden'), fps: F('Bildrate', 'Anzeige'),
  web_host: F('Web-Adresse', 'Server'), web_port: F('Web-Port', 'Server'),
  auto_update: F('Automatische Updates', 'Updates'), notify_token: F('Webhook-Token', 'Benachrichtigungen'),
}
