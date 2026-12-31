import { Marked } from './vendor/marked.esm.js'

const ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
const URL = /\bhttps?:\/\/[^\s<>"')\]]+/g
const LINK = /\b(?:repa|nh)\/([0-9a-f]{24})\b/g

const TASK = /^((?:[ \t]*>)*[ \t]*(?:[-*+]|\d+[.)])[ \t]+)\[[ xX]\](?=[ \t]+\S)/
const FENCE = /^(?:[ \t]*>)*[ \t]*(`{3,}|~{3,})/

const BLOCK = /^<(ocr|transcript)>[ \t]*\n([^]*?)\n<\/\1>[ \t]*(?:\n+|$)/
const BLOCK_START = /^<(?:ocr|transcript)>[ \t]*$/m
const PLAIN_BLOCK = /^&lt;(ocr|transcript)&gt;\n+([^]*?)\n+&lt;\/\1&gt;$/gm
const LABELS = { ocr: 'OCR', transcript: 'generated transcript' }

export const setTask = (content, index, checked, total) => {
  const lines = content.split('\n')
  const tasks = []
  let fence = null
  lines.forEach((line, n) => {
    const mark = line.match(FENCE)?.[1]
    if (fence) {
      if (mark?.startsWith(fence)) fence = null
    } else if (mark) {
      fence = mark
    } else if (TASK.test(line)) {
      tasks.push(n)
    }
  })
  if (tasks.length !== total) return null
  lines[tasks[index]] = lines[tasks[index]].replace(TASK, `$1[${checked ? 'x' : ' '}]`)
  return lines.join('\n')
}

export const escape = text => String(text).replace(/[&<>"']/g, c => ENTITIES[c])

const safeHref = href => /^(https?:|mailto:|#)/i.test(href) ? href : null

const blockHtml = (kind, html) =>
  `<div class="generated" data-label="${LABELS[kind]}">${html}</div>`

const generated = {
  name: 'generated',
  level: 'block',
  start: source => source.match(BLOCK_START)?.index,
  tokenizer (source) {
    const [raw, kind, text] = source.match(BLOCK) ?? []
    if (raw) return { type: 'generated', raw, kind, tokens: this.lexer.blockTokens(text) }
  },
  renderer ({ kind, tokens }) {
    return blockHtml(kind, this.parser.parse(tokens))
  }
}

const marked = new Marked({
  extensions: [generated],
  gfm: true,
  breaks: true,
  renderer: {
    html: ({ text }) => escape(text),
    checkbox: ({ checked }) => `<input type="checkbox" class="task"${checked ? ' checked' : ''}> `,
    link ({ href, tokens }) {
      const label = this.parser.parseInline(tokens)
      const target = safeHref(href)
      if (!target) return label
      const external = target.startsWith('#') ? '' : ' target="_blank" rel="noopener"'
      return `<a href="${escape(target)}"${external}>${label}</a>`
    }
  }
})

const renderPlain = text => escape(text)
  .replace(URL, url => `<a href="${url}" target="_blank" rel="noopener">${url}</a>`)
  .replace(LINK, (link, id) => `<a href="#entry/${id}">${link}</a>`)
  .replace(PLAIN_BLOCK, (block, kind, html) => blockHtml(kind, html))

const renderMarkdown = text =>
  marked.parse(text.replace(LINK, (link, id) => `[${link}](#entry/${id})`))

export const renderContent = entry => entry.format === 'text'
  ? `<pre class="plain">${renderPlain(entry.content)}</pre>`
  : `<div class="md">${renderMarkdown(entry.content)}</div>`

const caretRange = (x, y) => {
  if (document.caretPositionFromPoint) {
    const p = document.caretPositionFromPoint(x, y)
    if (!p) return null
    const range = document.createRange()
    range.setStart(p.offsetNode, p.offset)
    return range
  }
  return document.caretRangeFromPoint ? document.caretRangeFromPoint(x, y) : null
}

const renderedOffset = (container, x, y) => {
  const point = caretRange(x, y)
  if (!point || !container.contains(point.startContainer)) return null
  const range = document.createRange()
  range.setStart(container, 0)
  range.setEnd(point.startContainer, point.startOffset)
  return range.toString().length
}

const nearest = (source, needle, estimate) => {
  let best = -1
  for (let i = source.indexOf(needle); i !== -1; i = source.indexOf(needle, i + 1)) {
    if (best === -1 || Math.abs(i - estimate) < Math.abs(best - estimate)) best = i
  }
  return best
}

export const caretFromClick = (container, entry, x, y) => {
  const offset = renderedOffset(container, x, y)
  const source = entry.content
  if (offset == null) return source.length
  const shown = container.textContent
  if (entry.format === 'text' && shown.length === source.length) return offset
  const estimate = Math.round(offset / Math.max(shown.length, 1) * source.length)
  for (const size of [24, 12, 6]) {
    const before = shown.slice(Math.max(0, offset - size), offset)
    if (before.trim().length < 3) continue
    const at = nearest(source, before, estimate - before.length)
    if (at !== -1) return at + before.length
  }
  return Math.min(estimate, source.length)
}
