// The guides from docs/, bundled into the UI: help works offline and always matches this version.
// Rendered by a small Markdown renderer for what the docs use (headings, tables, code, lists, quotes,
// images). Text is escaped first; only <br>, <img> and <p align> from the docs pass through.
import { session } from './state.svelte.js'

const ROOT = '../../../docs/'
const files = import.meta.glob('../../../docs/**/*.md', { query: '?raw', import: 'default' })
const REPO = 'ShuraBlack/Dotstage'

export const exists = (path) => ROOT + path in files
export const load = (path) => files[ROOT + path]()

// pictures are not bundled (several MB): they come from GitHub at the installed version, offline only the alt text shows
const ref = () => (session.status?.version ? `v${session.status.version}` : 'main')
const external = (url) => /^[a-z]+:/i.test(url)

// repo path of a link written in docs/<base>
function resolve(base, target) {
  const out = ['docs', ...base.split('/').slice(0, -1)]
  for (const part of target.split('/')) part === '..' ? out.pop() : part !== '.' && out.push(part)
  return out.join('/')
}

function href(target, base) {
  if (external(target)) return [target, true]
  const [path, anchor] = target.split('#')
  if (!path) return [`#/help/${base}#${anchor}`, false]
  const repo = resolve(base, path)
  const doc = repo.slice('docs/'.length)
  if (repo.startsWith('docs/') && exists(doc)) return [`#/help/${doc}${anchor ? `#${anchor}` : ''}`, false]
  return [`https://github.com/${REPO}/blob/${ref()}/${repo}`, true]
}

const src = (url, base) => (external(url) ? url : `https://raw.githubusercontent.com/${REPO}/${ref()}/${resolve(base, url)}`)

const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
const esc = (s) => s.replace(/[&<>"']/g, (c) => ESC[c])
const unesc = (s) => s.replace(/&(amp|lt|gt|quot|#39);/g, (m) => Object.keys(ESC).find((k) => ESC[k] === m))

function img(url, alt, width, base) {
  return `<img src="${esc(src(unesc(url), base))}" alt="${alt}"${width ? ` width="${width}"` : ''} loading="lazy">`
}

function inline(text, base) {
  const code = []
  // `code` and `` code with ` inside ``; entities the docs write themselves (&lt;version&gt;) stay entities
  let s = text.replace(/(`+) ?(.+?) ?\1(?!`)/g, (_, __, c) => `\0${code.push(esc(c)) - 1}\0`)
  s = s
    .replace(/&(?!#?\w+;)|[<>"']/g, (c) => ESC[c])
    .replace(/&lt;br&gt;/g, '<br>')
    .replace(/&lt;img (.*?)&gt;/g, (_, attrs) => {
      const a = Object.fromEntries([...attrs.matchAll(/(\w+)=&quot;(.*?)&quot;/g)].map((m) => [m[1], m[2]]))
      return img(a.src ?? '', a.alt ?? '', /^\d+$/.test(a.width) ? a.width : '', base)
    })
    .replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (_, alt, url) => img(url, alt, '', base))
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, target) => {
      const [url, out] = href(unesc(target), base)
      return `<a href="${esc(url)}"${out ? ' target="_blank" rel="noopener noreferrer"' : ''}>${label}</a>`
    })
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*\s][^*]*?)\*/g, '<em>$1</em>')
  return s.replace(/\0(\d+)\0/g, (_, i) => `<code>${code[i]}</code>`)
}

// GitHub's anchor for a heading; repeated headings get -1, -2 …
function slug(text, seen) {
  let s = text
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .toLowerCase()
    .replace(/[^\p{L}\p{N} _-]/gu, '')
    .replace(/ /g, '-')
  if (s in seen) s = `${s}-${++seen[s]}`
  else seen[s] = 0
  return s
}

const plain = (text) => text.replace(/[`*]/g, '').replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
const LIST = /^( *)([-*]|\d+\.) +/
const HEADING = /^(#{1,6}) +(.*)/
const indentOf = (line) => line.match(/^ */)[0].length
const cells = (row) => row.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, '|'))
const startsBlock = (line) => /^(```|>|\|)/.test(line) || HEADING.test(line) || LIST.test(line)

function blocks(lines, base, seen) {
  const inl = (s) => inline(s, base)
  let html = ''
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    let m
    if (!line.trim()) {
      i++
    } else if (line.trimStart().startsWith('```')) {
      const pad = indentOf(line)
      let end = i + 1
      while (end < lines.length && !lines[end].trimStart().startsWith('```')) end++
      html += `<pre><code>${esc(lines.slice(i + 1, end).map((l) => l.slice(Math.min(pad, indentOf(l)))).join('\n'))}</code></pre>`
      i = end + 1
    } else if ((m = line.match(HEADING))) {
      const n = m[1].length
      html += `<h${n} id="${slug(m[2], seen)}">${inl(m[2])}</h${n}>`
      i++
    } else if (line.startsWith('|') && /^\|[\s:|-]+$/.test(lines[i + 1]?.trim() ?? '')) {
      const rows = []
      while (lines[i]?.startsWith('|')) rows.push(cells(lines[i++]))
      const row = (r, tag) => `<tr>${r.map((c) => `<${tag}>${inl(c)}</${tag}>`).join('')}</tr>`
      html += `<div class="table"><table><thead>${row(rows[0], 'th')}</thead><tbody>${rows.slice(2).map((r) => row(r, 'td')).join('')}</tbody></table></div>`
    } else if (line.startsWith('>')) {
      const quote = []
      while (lines[i]?.startsWith('>')) quote.push(lines[i++].replace(/^> ?/, ''))
      html += `<blockquote>${blocks(quote, base, seen)}</blockquote>`
    } else if ((m = line.match(LIST))) {
      const indent = m[1].length
      const tag = /\d/.test(m[2]) ? 'ol' : 'ul'
      const items = []
      while (i < lines.length) {
        const l = lines[i]
        const item = l.match(LIST)
        if (item && item[1].length === indent) {
          items.push({ width: item[0].length, lines: [l.slice(item[0].length)] })
        } else if (l.trim() && indentOf(l) > indent) {
          const { width } = items.at(-1)
          items.at(-1).lines.push(l.slice(Math.min(width, indentOf(l))))
        } else if (!l.trim() && lines[i + 1] && (indentOf(lines[i + 1]) > indent || lines[i + 1].match(LIST)?.[1].length === indent)) {
          items.at(-1).lines.push('')
        } else break
        i++
      }
      html += `<${tag}>${items.map((it) => `<li>${blocks(it.lines, base, seen)}</li>`).join('')}</${tag}>`
    } else {
      const para = [line]
      while (++i < lines.length && lines[i].trim() && !startsBlock(lines[i])) para.push(lines[i])
      const text = inl(para.join('\n'))
      html += /^\s*&lt;p /.test(esc(para[0])) ? raw(text) : `<p>${text}</p>`
    }
  }
  return html
}

// <p align="center"> … </p> around pictures in the docs
const raw = (html) => html.replace(/&lt;p align=&quot;center&quot;&gt;/g, '<p class="center">').replace(/&lt;\/p&gt;/g, '</p>')

// notes like <!-- PHOTO P3 … --> stay hidden, also over several lines; not a safety filter (all text is escaped),
// a loop instead of replace(/<!--[\s\S]*?--!?>\n?/g) only so CodeQL does not flag it as one
function hide(md) {
  let out = ''
  let i = 0
  for (let a; (a = md.indexOf('<!--', i)) >= 0; ) {
    const end = /--!?>\n?/.exec(md.slice(a + 4))
    if (!end) break
    out += md.slice(i, a)
    i = a + 4 + end.index + end[0].length
  }
  return out + md.slice(i)
}

export function render(md, base) {
  return blocks(hide(md).split('\n'), base, {})
}

// the part below the heading with this anchor (without anchor: everything below the title), until the next heading of its level
export function section(md, anchor) {
  const lines = md.split('\n')
  const seen = {}
  let fence = false
  let start = -1
  let level = 0
  let title = ''
  for (let i = 0; i < lines.length; i++) {
    if (lines[i].trimStart().startsWith('```')) fence = !fence
    const m = !fence && lines[i].match(HEADING)
    if (!m) continue
    if (start >= 0) {
      if (m[1].length <= level) return { title, md: lines.slice(start + 1, i).join('\n') }
    } else if (anchor ? slug(m[2], seen) === anchor : true) {
      ;[start, level, title] = [i, m[1].length, plain(m[2])]
    }
  }
  return start < 0 ? { title: '', md } : { title, md: lines.slice(start + 1).join('\n') }
}

// the table of contents: the groups and pages of docs/README.md
export function contents(readme) {
  const groups = []
  const listed = new Set()
  for (const line of readme.split('\n')) {
    const h = line.match(/^## +(.*)/)
    if (h) groups.push({ title: h[1], docs: [] })
    const [, title, path] = line.match(/\[([^\]]+)\]\(([^)#\s]+\.md)\)/) ?? [] // the first link of a row is its page
    if (!path || !groups.length || listed.has(path) || !exists(path)) continue
    listed.add(path)
    groups.at(-1).docs.push({ title, path })
  }
  return groups
}
