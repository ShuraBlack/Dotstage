// UI metadata for the built-in "printer3d" mod (format: see the end of lib/meta.js)
import { Printer, Ship } from '@lucide/svelte'

export default {
  cat: 'Smart home & system',
  nodes: {
    print_view: { label: 'Print layer by layer', icon: Ship, cat: 'Time & data', desc: 'A little boat grows with the print progress' },
  },
  services: {
    printer3d: { label: '3D printer', icon: Printer, desc: 'Print progress, time left and temperatures from OctoPrint or Klipper (Moonraker)' },
  },
  fields: {
    color: ['Print color', 'Appearance'],
    nozzle_color: ['Nozzle color', 'Appearance'],
    software: ['Software', 'Fetching', 'octoprint or moonraker (Klipper with Mainsail/Fluidd)'],
    address: ['Address', 'Fetching'],
    printer_key: ['API key', 'Sign-in', 'OctoPrint: required, Moonraker: only if it requires sign-in'],
  },
}
