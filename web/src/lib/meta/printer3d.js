// UI metadata for the built-in "printer3d" mod (format: see the end of lib/meta.js)
import { Printer } from '@lucide/svelte'

export default {
  cat: 'Smart home & system',
  services: {
    printer3d: { label: '3D printer', icon: Printer, desc: 'Print progress, time left and temperatures from OctoPrint or Klipper (Moonraker)' },
  },
  fields: {
    software: ['Software', 'Fetching', 'octoprint or moonraker (Klipper with Mainsail/Fluidd)'],
    address: ['Address', 'Fetching'],
    printer_key: ['API key', 'Sign-in', 'OctoPrint: required, Moonraker: only if it requires sign-in'],
  },
}
