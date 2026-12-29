import assert from 'node:assert/strict'
import test from 'node:test'
import { rebase } from './rebase.js'

test('keeps own edits and takes everything else from the server', () => {
  const base = { fps: 30, schedule: [], matrix: { rows: 32, brightness: 80 } }
  const mine = { fps: 60, schedule: [{ start: '23:00' }], matrix: { rows: 64, brightness: 80 }, backup_password: 'x' }
  const theirs = { fps: 30, schedule: [], matrix: { rows: 32, brightness: 20 }, latitude: 5 }
  assert.deepEqual(rebase(base, mine, theirs), {
    fps: 60, schedule: [{ start: '23:00' }], matrix: { rows: 64, brightness: 20 }, latitude: 5, backup_password: 'x',
  })
})
test('a value set back to null counts as an edit', () => {
  assert.deepEqual(rebase({ latitude: 5 }, { latitude: null }, { latitude: 5 }), { latitude: null })
})
