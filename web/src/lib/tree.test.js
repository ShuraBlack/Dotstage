import assert from 'node:assert/strict'
import test from 'node:test'
import { duplicateNodes, moveNode, nodeAt, offsetOf, outermost, removeNodes } from './tree.js'

// a, group g at 10,5 (b, line l), c
const make = () => ({
  children: [
    { name: 'a', x: 1, y: 1 },
    { name: 'g', x: 10, y: 5, children: [{ name: 'b', x: 2, y: 3 }, { name: 'l', x: 0, y: 0, x2: 4, y2: 0 }] },
    { name: 'c', x: 7, y: 7 },
  ],
})
const names = (n) => n.children.map((c) => (c.children ? { [c.name]: names(c) } : c.name))

test('moving into a group behind it: the target slides up, the place on the matrix stays', () => {
  const s = make()
  const path = moveNode(s, [0], [1], 2)
  assert.deepEqual(path, [0, 2])
  assert.deepEqual(names(s), [{ g: ['b', 'l', 'a'] }, 'c'])
  assert.deepEqual([nodeAt(s, path).x, nodeAt(s, path).y], [-9, -4])
})
test('moving out of a group, both ends of a line', () => {
  const s = make()
  assert.deepEqual(moveNode(s, [1, 1], [], 2), [2])
  assert.deepEqual(names(s), ['a', { g: ['b'] }, 'l', 'c'])
  assert.deepEqual(s.children[2], { name: 'l', x: 10, y: 5, x2: 14, y2: 5 })
})
test('reordering in the same list', () => {
  const s = make()
  assert.deepEqual(moveNode(s, [0], [], 3), [2])
  assert.deepEqual(names(s), [{ g: ['b', 'l'] }, 'c', 'a'])
  assert.deepEqual(s.children[2], { name: 'a', x: 1, y: 1 })
})
test('picked elements: in drawing order, without those in a picked group', () => {
  assert.deepEqual(outermost([[2], [1, 0], [1], [0]]), [[0], [1], [2]])
})
test('copies are found again, also in groups behind other copies', () => {
  const s = make()
  const copies = duplicateNodes(s, [[0], [1, 0], [2]])
  assert.deepEqual(names(s), ['a', 'a', { g: ['b', 'b', 'l'] }, 'c', 'c'])
  assert.deepEqual(copies, [[1], [2, 1], [4]])
  copies.forEach((p, i) => assert.equal(nodeAt(s, p).name, ['a', 'b', 'c'][i]))
})
test('remove several; offsets add up along the groups', () => {
  const s = make()
  assert.deepEqual(offsetOf(s, [1, 0]), { x: 12, y: 8 })
  removeNodes(s, [[0], [1, 0], [2]])
  assert.deepEqual(names(s), [{ g: ['l'] }])
})
