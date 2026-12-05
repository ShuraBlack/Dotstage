// UI metadata for the built-in "air" mod (format: see the end of lib/meta.js)
import { Flower2, Gauge, Leaf } from '@lucide/svelte'

export default {
  label: 'Air quality & pollen',
  cat: 'Weather & environment',
  nodes: {
    aqi_gauge: { label: 'Air quality gauge', icon: Gauge, cat: 'Time & data', desc: 'Air quality index on its color scale with a marker' },
    pollen_bars: { label: 'Pollen bars', icon: Flower2, cat: 'Time & data', desc: 'Pollen types with a bar per level, strongest first' },
  },
  services: {
    air: { label: 'Air quality & pollen', icon: Leaf, desc: 'Air quality index, fine dust, UV and pollen from open-meteo.com, no API key' },
  },
  fields: {
    aqi_index: ['AQI scale', 'Content', 'european: 0–100+ in six levels, us: 0–500'],
    dim: ['Dimmed levels', 'Appearance', 'Brightness of the other levels (0–1)'],
    marker_color: ['Marker color', 'Appearance'],
  },
}
