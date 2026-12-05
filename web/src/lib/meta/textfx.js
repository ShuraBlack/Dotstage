// UI metadata for the built-in "textfx" mod (format: see the end of lib/meta.js)
import { WandSparkles } from '@lucide/svelte'

export default {
  label: 'Text effects',
  cat: 'Text effects',
  nodes: {
    animated_text: { label: 'Animated text', icon: WandSparkles, cat: 'Text', desc: 'Typewriter, decode, wave, glitch … with rainbow, neon flicker or shine' },
  },
  fields: {
    animation: ['Animation', 'Motion', 'typewriter, decode, drop and fade are intros that repeat after Hold; wave and glitch run all the time'],
    color_fx: ['Color effect', 'Appearance', 'rainbow, pulse, neon flicker or a shine sweeping across'],
    accent: ['Accent color', 'Appearance', 'Cursor, scrambled characters and shine'],
    hold: ['Hold', 'Motion', 'Seconds the finished text stays before the intro repeats; 0 = once per scene'],
  },
}
