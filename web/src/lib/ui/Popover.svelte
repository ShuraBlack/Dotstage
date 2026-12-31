<script>
  // Floating panel anchored to its trigger. Fixed positioning so scrolling containers
  // (inspector, modals) never clip it; flips upwards near the bottom of the window.
  import { fly } from 'svelte/transition'
  import { layer } from '../layers.js'

  // the menu lives in <body>: no ancestor transform, overflow or stacking context can move or hide it
  function portal(node) {
    document.body.appendChild(node)
    return () => node.remove()
  }

  let { open = $bindable(false), width = null, align = 'left', trigger, children } = $props()
  let root = $state()
  let menu = $state()
  let pos = $state({ top: 0, left: 0, up: false, minWidth: 0 })
  let shift = $state(0)

  function place() {
    const r = root.getBoundingClientRect()
    const up = r.bottom + 320 > innerHeight && r.top > 320
    pos = { top: up ? r.top - 6 : r.bottom + 6, left: align === 'right' ? r.right : r.left, up, minWidth: r.width }
    shift = 0
    requestAnimationFrame(() => {
      // keep the menu inside the window
      if (!menu) return
      const m = menu.getBoundingClientRect()
      if (m.right > innerWidth - 8) shift = innerWidth - 8 - m.right
      else if (m.left < 8) shift = 8 - m.left
    })
  }

  $effect(() => {
    if (!open) return
    place()
    const outside = (e) => {
      if (!root.contains(e.target) && !e.target.closest?.('.pop-menu')) open = false
    }
    const unlayer = layer(() => (open = false), () => menu)
    addEventListener('pointerdown', outside, true)
    addEventListener('resize', place)
    addEventListener('scroll', place, true)
    return () => {
      removeEventListener('pointerdown', outside, true)
      unlayer()
      if (menu?.contains(document.activeElement)) root?.querySelector('button')?.focus()
      removeEventListener('resize', place)
      removeEventListener('scroll', place, true)
    }
  })
</script>

<div class="pop" bind:this={root}>
  {@render trigger()}
  {#if open}
    <div
      bind:this={menu}
      {@attach portal}
      class={['pop-menu', { up: pos.up, right: align === 'right' }]}
      style:top="{pos.top}px"
      style:left="{pos.left + shift}px"
      style:min-width="{width ? 0 : pos.minWidth}px"
      style:width
      transition:fly={{ y: pos.up ? 4 : -4, duration: 120 }}
    >
      {@render children()}
    </div>
  {/if}
</div>

<style>
  .pop { position: relative; min-width: 0; }
  .pop-menu {
    position: fixed; z-index: 60; max-height: 340px; overflow: auto; overscroll-behavior: contain;
    background: var(--panel-2); border: 1px solid var(--line-2); border-radius: var(--radius-sm);
    box-shadow: 0 18px 40px -12px rgba(0, 0, 0, 0.8), 0 0 0 1px rgba(0, 0, 0, 0.4);
    padding: 0.3rem;
  }
  .pop-menu.up { transform: translateY(-100%); }
  .pop-menu.right { transform: translateX(-100%); }
  .pop-menu.up.right { transform: translate(-100%, -100%); }
</style>
