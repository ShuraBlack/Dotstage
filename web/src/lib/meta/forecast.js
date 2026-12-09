// UI metadata for the weather forecast element (format: see the end of lib/meta.js)
import { CloudSunRain, Moon } from '@lucide/svelte'

export default {
  nodes: {
    forecast: { label: 'Forecast', icon: CloudSunRain, cat: 'Time & data', desc: 'Weather for the next days: weekday, icon, high and low' },
    moon: { label: 'Moon', icon: Moon, cat: 'Time & data', desc: 'Current moon phase as a lit disc (weather service)' },
  },
  fields: {
    start: ['First day', 'Content', '0 = today, 1 = tomorrow'],
    min_color: ['Low color', 'Appearance'],
    label_color: ['Weekday color', 'Appearance'],
    today_color: ['Today color', 'Appearance'],
    precip_color: ['Rain chance color', 'Appearance'],
  },
}
