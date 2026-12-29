// The scene as a tree: elements are addressed by their path, the index in each `children` list from
// the scene down ([] = the scene itself). The functions change the scene in place.

export const nodeAt = (scene, path) => path.reduce((node, i) => node?.children?.[i], scene)

export const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i])

/** path is `group` itself or somewhere in it */
export const inside = (path, group) => path.length >= group.length && same(path.slice(0, group.length), group)

/** The picked paths in drawing order, without those inside a picked group: they go along with it. */
export const outermost = (picks) => picks
  .filter((p) => !picks.some((q) => q.length < p.length && inside(p, q)))
  .sort((a, b) => {
    const k = a.findIndex((v, i) => v !== b[i])
    return a[k] - b[k]
  })

/** Children are drawn relative to their group's x/y: the sum along a path of containers. */
export const offsetOf = (scene, path) => path.reduce((o, _, k) => {
  const n = nodeAt(scene, path.slice(0, k + 1))
  return { x: o.x + (n.x ?? 0), y: o.y + (n.y ?? 0) }
}, { x: 0, y: 0 })

export function shift(n, dx, dy) {
  if (n.x === undefined) return
  n.x += dx
  n.y += dy
  if (n.x2 !== undefined) { // a line's other end
    n.x2 += dx
    n.y2 += dy
  }
}

/** Moves the element at `from` to `index` in the children of `parent` (paths before the move);
 * it stays where it is on the matrix. Returns its new path. */
export function moveNode(scene, from, parent, index) {
  const fp = from.slice(0, -1)
  const fi = from.at(-1)
  const oldOff = offsetOf(scene, fp)
  const newOff = offsetOf(scene, parent)
  const [node] = nodeAt(scene, fp).children.splice(fi, 1)
  // the removal shifts later siblings (and the target path through them) up by one
  if (parent.length > fp.length && inside(parent, fp) && parent[fp.length] > fi) {
    parent = [...parent]
    parent[fp.length]--
  }
  if (same(parent, fp) && index > fi) index--
  shift(node, oldOff.x - newOff.x, oldOff.y - newOff.y)
  nodeAt(scene, parent).children.splice(index, 0, node)
  return [...parent, index]
}

/** Puts a copy behind each of these elements (paths as from `outermost`); returns the copies' paths. */
export function duplicateNodes(scene, paths, clone = structuredClone) {
  for (const p of [...paths].reverse()) { // from the back: earlier paths stay valid
    const list = nodeAt(scene, p.slice(0, -1)).children
    list.splice(p.at(-1) + 1, 0, clone(list[p.at(-1)]))
  }
  // each copy sits behind its original; copies made before it in the same lists push it further
  return paths.map((p) => p.map((v, k) => v + (k === p.length - 1 ? 1 : 0)
    + paths.filter((q) => q.length === k + 1 && q[k] < v && same(q.slice(0, k), p.slice(0, k))).length))
}

export function removeNodes(scene, paths) {
  for (const p of [...paths].reverse()) nodeAt(scene, p.slice(0, -1)).children.splice(p.at(-1), 1)
}
