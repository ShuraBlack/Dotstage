// UI metadata for the built-in "solar" mod (format: see the end of lib/meta.js)
import { SolarPanel, Zap } from '@lucide/svelte'

export default {
  cat: 'Finance & energy',
  nodes: {
    solar_flow: { label: 'Energy flow', icon: Zap, cat: 'Time & data', desc: 'Lights run between sun, house, grid and battery, faster with more watts' },
  },
  services: {
    solar: { label: 'Solar power', icon: SolarPanel, desc: 'PV or balcony power plant from OpenDTU, Fronius or a Shelly on your network, no cloud' },
  },
  fields: {
    sun_color: ['Sun color', 'Appearance'],
    house_color: ['House color', 'Appearance'],
    grid_color: ['Grid color', 'Appearance'],
    battery_color: ['Battery color', 'Appearance'],
    source: ['Source', 'Fetching', 'opendtu (Hoymiles), fronius, shelly (Plus/Pro/Gen3+) or shelly_gen1'],
    address: ['Address', 'Fetching'],
    user: ['User', 'Sign-in', 'Only if the device asks for a login (OpenDTU: admin)'],
    password: ['Password', 'Sign-in'],
    peak: ['Peak', 'Content', 'Watts your system delivers at most, e.g. 800 for a balcony power plant; for the gauge'],
  },
}
