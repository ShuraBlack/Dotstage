// UI metadata for the built-in "homelab" mod (format: see the end of lib/meta.js)
import { Container, Gauge, Server } from '@lucide/svelte'

export default {
  cat: 'Smart home & system',
  label: 'Homelab',
  icon: Server,
  services: {
    proxmox: { label: 'Proxmox VE', icon: Server, desc: 'CPU and memory of your Proxmox nodes, running VMs and containers' },
    docker: { label: 'Docker', icon: Container, desc: 'Running, stopped and unhealthy containers of a Docker host' },
    speedtest_tracker: { label: 'Speedtest Tracker', icon: Gauge, desc: 'Latest download, upload and ping from your self-hosted Speedtest Tracker' },
  },
  fields: {
    // address and token: shared keys (adblock, github); their help is the field description
    token_id: ['API token', 'Sign-in', 'Token ID, e.g. root@pam!dotstage'],
    verify_tls: ['Verify TLS', 'Sign-in', "Off for Proxmox' self-signed certificate"],
  },
}
