import assert from 'node:assert/strict'
import test from 'node:test'
import { around, snap, touching } from './snap.js'

const own = { edges: [10, 20], mids: [15] }
const lines = { edges: [0, 64], mids: [32] }

test('snaps edges and middles, rounds elsewhere', () => {
  assert.equal(snap(own, lines, -9.3, 0.8), -10) // left edge to 0
  assert.equal(snap(own, lines, 43.4, 0.8), 44) // right edge to 64
  assert.equal(snap(own, lines, 16.6, 0.8), 17) // middle to 32
  assert.equal(snap(own, lines, -9, 0.8), -9) // one pixel beside a line stays reachable
  assert.equal(snap(own, lines, 5.4, 0.8), 5)
  assert.equal(snap(own, lines, -9.3, 0), -9) // reach 0 = off
})
test('an odd width is centered half a pixel to the left', () => {
  assert.equal(snap({ edges: [0, 5], mids: [2.5] }, { edges: [], mids: [32] }, 29.4, 0.8), 29)
})
test('guides are the lines that are met', () => {
  assert.deepEqual(touching(own, lines, -10), [0])
  assert.deepEqual(touching(own, lines, 17), [32])
  assert.deepEqual(touching(own, lines, 3), [])
})
test('box around several', () => {
  assert.deepEqual(around([{ x: 2, y: 3, w: 4, h: 5 }, { x: -1, y: 6, w: 2, h: 9 }]), { x: -1, y: 3, w: 7, h: 12 })
})
