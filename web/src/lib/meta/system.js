// UI metadata for the extended "system" service (format: see the end of lib/meta.js)
import { Cpu } from '@lucide/svelte'

export default {
  services: {
    system: { label: 'System', icon: Cpu, desc: 'CPU, memory, disk, temperature, IP address and uptime of the Pi' },
  },
}
