// UI metadata for the built-in "effects" mod (format: see the end of lib/meta.js)
import { Binary, Flame, Grid3x3, Lamp, Rainbow, Rocket } from '@lucide/svelte'

export default {
  cat: 'Effects',
  categories: ['Effects'],
  nodes: {
    plasma: { label: 'Plasma', icon: Rainbow, cat: 'Effects', desc: 'Flowing color plasma, also as a background' },
    lava_lamp: { label: 'Lava lamp', icon: Lamp, cat: 'Effects', desc: 'Soft wax blobs that rise, merge and sink' },
    fire: { label: 'Fire', icon: Flame, cat: 'Effects', desc: 'Flickering flames, e.g. for a fireplace' },
    matrix_rain: { label: 'Matrix rain', icon: Binary, cat: 'Effects', desc: 'Falling glyph trails with bright heads' },
    life: { label: 'Game of Life', icon: Grid3x3, cat: 'Effects', desc: 'Conway’s cells with color aging; starts over when it gets stuck' },
    starfield: { label: 'Starfield', icon: Rocket, cat: 'Effects', desc: 'Flying through stars, up to warp speed' },
  },
  fields: {
    palette: ['Palette', 'Appearance', 'Color scheme of the effect'],
    intensity: ['Flame height', 'Appearance', 'How high the flames reach'],
    blobs: ['Blobs', 'Appearance', 'Number of wax blobs'],
    head_color: ['Head color', 'Appearance', 'Color of the leading glyph'],
    density: ['Density', 'Appearance', 'Rain: how many drops fall at once. Life: share of living cells when it starts over'],
    trail: ['Trail', 'Appearance', 'How long trails keep glowing (0–1)'],
    cell: ['Cell size', 'Appearance', 'Pixels per cell'],
    stars: ['Stars', 'Appearance', 'Number of stars'],
  },
}
