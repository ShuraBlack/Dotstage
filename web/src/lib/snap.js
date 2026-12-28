// Snapping on the editor's canvas, one axis at a time. Lines are pixel borders: a box covers [start, start + length).

/** The whole-pixel shift for a pointer moved by `raw` pixels: onto the nearest line within `reach`, else rounded.
 *  own / lines: { edges, mids }; edges meet edges, middles meet middles (half a pixel off counts as centered). */
export function snap(own, lines, raw, reach) {
  let best = null
  const offer = (d) => { if (Math.abs(d - raw) < reach && (best === null || Math.abs(d - raw) < Math.abs(best - raw))) best = d }
  for (const l of lines.edges) for (const e of own.edges) offer(l - e)
  for (const l of lines.mids) for (const m of own.mids) offer(Math.floor(l - m))
  return best ?? Math.round(raw)
}

/** The lines a box touches after it moved by `d`, to draw as guides. */
export function touching(own, lines, d) {
  return [...new Set([
    ...lines.edges.filter((l) => own.edges.some((e) => e + d === l)),
    ...lines.mids.filter((l) => own.mids.some((m) => Math.floor(l - m) === d)),
  ])]
}

/** The smallest box around several. */
export function around(boxes) {
  const x = Math.min(...boxes.map((b) => b.x))
  const y = Math.min(...boxes.map((b) => b.y))
  return { x, y, w: Math.max(...boxes.map((b) => b.x + b.w)) - x, h: Math.max(...boxes.map((b) => b.y + b.h)) - y }
}
