<script>
  // Small rendered still of a scene with the LED look. src: image URL (or blob URL).
  import { session } from '../state.svelte.js'

  let { src, alt = '' } = $props()
  const w = $derived(session.status?.display.width ?? 64)
  const h = $derived(session.status?.display.height ?? 32)
  let failed = $state(false)
</script>

<div class="thumb led-mask" style:--cols={w} style:--rows={h} style:aspect-ratio="{w} / {h}">
  {#if src && !failed}
    <img class="pixelated" {src} {alt} loading="lazy" onerror={() => (failed = true)} />
  {/if}
</div>

<style>
  .thumb { width: 100%; background: #000; border-radius: 4px; overflow: hidden; box-shadow: 0 0 0 1px #000; }
  img { display: block; width: 100%; height: 100%; }
</style>
