// UI metadata for the built-in "solar" mod (format: see the end of lib/meta.js)
import { SolarPanel } from '@lucide/svelte'

export default {
  cat: 'Finance & energy',
  services: {
    solar: { label: 'Solar power', icon: SolarPanel, desc: 'PV or balcony power plant from OpenDTU, Fronius or a Shelly on your network, no cloud' },
  },
  fields: {
    source: ['Source', 'Fetching', 'opendtu (Hoymiles), fronius, shelly (Plus/Pro/Gen3+) or shelly_gen1'],
    address: ['Address', 'Fetching'],
    user: ['User', 'Sign-in', 'Only if the device asks for a login (OpenDTU: admin)'],
    password: ['Password', 'Sign-in'],
    peak: ['Peak', 'Content', 'Watts your system delivers at most, e.g. 800 for a balcony power plant; for the gauge'],
  },
}
