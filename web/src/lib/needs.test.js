import assert from 'node:assert/strict'
import test from 'node:test'
import { usesAsset } from './needs.js'

const scene = (...children) => ({ type: 'scene', children: [{ type: 'group', children }] })

test('images are found by name with or without extension, nested and in slideshows', () => {
  assert.ok(usesAsset(scene({ type: 'image', asset: 'logo' }), 'images', 'logo.png'))
  assert.ok(usesAsset(scene({ type: 'gif', asset: 'logo.gif' }), 'images', 'logo.gif'))
  assert.ok(usesAsset(scene({ type: 'slideshow', assets: ['a', 'logo'] }), 'images', 'logo.png'))
  assert.ok(usesAsset(scene({ type: 'slideshow', assets: [] }), 'images', 'logo.png')) // shows every image
  assert.ok(!usesAsset(scene({ type: 'image', asset: 'logo2' }, { type: 'text', text: 'logo' }), 'images', 'logo.png'))
})

test('a video and an image of the same name are told apart', () => {
  const s = scene({ type: 'video', asset: 'clip' })
  assert.ok(usesAsset(s, 'videos', 'clip.mp4'))
  assert.ok(!usesAsset(s, 'images', 'clip.png'))
})

test('fonts are found with their size and in every font field', () => {
  assert.ok(usesAsset(scene({ type: 'text', font: 'Roboto:12' }), 'fonts', 'Roboto.ttf'))
  assert.ok(usesAsset(scene({ type: 'x', font: '', small_font: 'tiny' }), 'fonts', 'tiny.bdf'))
  assert.ok(!usesAsset(scene({ type: 'text', font: '6x10' }), 'fonts', 'tiny.bdf'))
})
