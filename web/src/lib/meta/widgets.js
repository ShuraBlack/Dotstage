// UI metadata for the built-in "widgets" mod (format: see the end of lib/meta.js)
import { Cctv, Clapperboard, Gauge, Hash, QrCode, Shapes } from '@lucide/svelte'

export default {
  label: 'Generic elements',
  icon: Shapes,
  cat: 'Other',
  nodes: {
    qr_code: { label: 'QR code', icon: QrCode, cat: 'Time & data', desc: 'QR code of a text with placeholders, e.g. a link or the guest Wi-Fi' },
    gauge: { label: 'Gauge', icon: Gauge, cat: 'Time & data', desc: 'Ring for any value, with colors per threshold and a centered text' },
    odometer: { label: 'Odometer', icon: Hash, cat: 'Text', desc: 'Number whose digits roll to the new value' },
    sprite: { label: 'Sprite animation', icon: Clapperboard, cat: 'Media', desc: 'Animation from a spritesheet image' },
    camera: { label: 'Camera', icon: Cctv, cat: 'Media', desc: 'Latest picture of a camera snapshot service' },
  },
  services: {
    camera_snapshot: { label: 'Camera snapshot', icon: Cctv, desc: 'Still picture of a camera every few seconds, e.g. from Home Assistant' },
  },
  fields: {
    quiet_zone: ['Quiet zone', 'Appearance', 'Light border in modules; 1–2 usually scan, the standard asks for 4'],
    thresholds: ['Thresholds', 'Content', 'From these values on, the matching color of Colors is used, e.g. [60, 85]'],
    start_angle: ['Start angle', 'Appearance', 'Degrees of the minimum; 0 = top, clockwise'],
    end_angle: ['End angle', 'Appearance', 'Degrees of the maximum'],
    thickness: ['Thickness', 'Appearance'],
    text_color: ['Text color', 'Appearance'],
    roll_time: ['Roll time', 'Motion', 'Seconds a digit takes to roll to the new one'],
    frame_w: ['Frame width', 'Content', '0 = height of the sheet'],
    frame_h: ['Frame height', 'Content', '0 = height of the sheet'],
    frames: ['Frames', 'Content', '0 = all frames on the sheet'],
    mode: ['Playback', 'Motion', 'loop starts over, ping-pong plays back and forth'],
    username: ['User', 'Sign-in'],
    password: ['Password', 'Sign-in'],
    token: ['Access token', 'Sign-in'],
  },
}
