import { api, attachmentUrl } from './api.js'
import { escape, renderContent, caretFromClick, setTask } from './render.js'

const $ = (selector, root = document) => root.querySelector(selector)
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)]

const MARKS = { image: '◫', pdf: '▤', audio: '♪', file: '▢' }

const state = {
  view: { kind: 'new' },
  viewKey: null,
  stream: { items: [], cursor: null, loading: false, total: 0, token: 0, tags: [] },
  sidebar: { q: '', rows: [], cursor: null, loading: false },
  pinned: { items: [] },
  entries: new Map(),
  editing: null,
  places: []
}

const local = {
  get: key => { try { return JSON.parse(localStorage.getItem(key)) } catch { return null } },
  set: (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)) } catch {} },
  drop: key => { try { localStorage.removeItem(key) } catch {} },
  keys: prefix => { try { return Object.keys(localStorage).filter(k => k.startsWith(prefix)) } catch { return [] } }
}

const draftKey = id => `repa-draft-${id}`

// Drafts saved before the rename to repa
for (const key of local.keys('nh-draft-')) {
  local.set(key.replace('nh-', 'repa-'), local.get(key))
  local.drop(key)
}

const newId = () => Math.floor(Date.now() / 1000).toString(16).padStart(8, '0') +
  [...crypto.getRandomValues(new Uint8Array(8))].map(b => b.toString(16).padStart(2, '0')).join('')

const isoNow = () => new Date().toISOString().replace(/\.\d+Z$/, '+00:00')

const localTime = e =>
  new Date(Date.parse(e.time) + e.offset * 60000).toISOString().slice(0, 16).replace('T', ' ')

const parseLocal = (text, offset) => {
  const match = text.trim().match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{1,2}):(\d{2})$/)
  if (!match) return null
  const [y, mo, d, h, mi] = match.slice(1).map(Number)
  const utc = Date.UTC(y, mo - 1, d, h, mi) - offset * 60000
  return Number.isNaN(utc) ? null : new Date(utc).toISOString().replace(/\.\d+Z$/, '+00:00')
}

const offsetAt = time => -new Date(time).getTimezoneOffset()

const shortDate = e => {
  const t = localTime(e)
  return t.startsWith(String(new Date().getFullYear())) ? t.slice(5, 10) : t.slice(0, 10)
}

const parseTags = text => [...new Set(text.split(/[,\s]+/)
  .map(t => t.trim().toLowerCase().replace(/\./g, '_')).filter(Boolean))]

const nodeOf = id => $(`.entry[data-id="${id}"]`)

let flashTimer
const flash = (html, ms = 5000) => {
  $('#flash').innerHTML = html
  clearTimeout(flashTimer)
  flashTimer = setTimeout(() => { $('#flash').innerHTML = '' }, ms)
}

const go = hash => {
  if (location.hash === hash) route()
  else location.hash = hash
}

const selectedId = () => state.view.kind === 'entry' ? state.view.id : null

const markSelected = () => {
  for (const row of $$('#sidebar .row')) row.classList.toggle('selected', row.dataset.id === selectedId())
}

const tagsHtml = (tags, matched = []) => tags.map(t =>
  `<span class="${t.auto ? 'auto' : 'tag'}${matched.includes(t.name) ? ' matched' : ''}" data-tag="${escape(t.name)}"${
    matched.includes(t.name) ? ' title="in this stream through this tag"' : ''}>${escape(t.name)}</span>`).join(' ')

const marksHtml = s => s.attachment_types.map(k => MARKS[k] || '').join('') +
  (s.status === 'running' ? '…' : s.status === 'failed' ? '!' : '')

const rowHtml = (s, pin = null) => `
  <div class="row" data-id="${s.id}"${pin ? ` data-pin="${pin}" draggable="true"` : ''}>
    <div class="r1">${pin ? '<a class="unpin" title="unpin">▲</a>' : ''}<span class="t">${tagsHtml(s.tags) || '<span class="auto">untagged</span>'}</span><span class="m">${marksHtml(s)}</span></div>
    <div class="r2"><span class="d">${shortDate(s)}</span><span class="p">${escape(s.preview || '(empty)')}</span></div>
  </div>`

const searchRowHtml = p => `
  <div class="row search" data-q="${escape(p.q)}" data-pin="${p.pin}" draggable="true">
    <div class="r1"><a class="unpin" title="unpin">▲</a><span class="t"><span class="auto">search</span></span></div>
    <div class="r2"><span class="p">“${escape(p.q)}”</span></div>
  </div>`

const searchPin = q => state.pinned.items.find(i => i.kind === 'search' && i.q === q)

const searchPinHtml = q => {
  const pinned = searchPin(q)
  return `<a href="#" class="glyph pin-search" data-q="${escape(q)}" title="${pinned ? 'unpin' : 'pin'}">${pinned ? '▲' : '△'}</a>`
}

const renderPinned = () => {
  $('#pinned').innerHTML = state.pinned.items
    .map(i => i.kind === 'search' ? searchRowHtml(i) : rowHtml(i, i.pin)).join('')
  for (const pin of $$('.pin-search')) pin.outerHTML = searchPinHtml(pin.dataset.q)
  markSelected()
}

const loadPinned = async () => {
  state.pinned = await api.pinned()
  renderPinned()
}

const toggleSearchPin = async q => {
  const pinned = searchPin(q)
  state.pinned = await (pinned ? api.unpin(pinned.pin) : api.pinSearch(q))
  renderPinned()
}

const renderList = () => {
  const { q, rows } = state.sidebar
  $('#list-head').innerHTML = q
    ? `<span class="q">“${escape(q)}”</span>` +
      `<a href="#search/${encodeURIComponent(q)}" class="glyph" title="stream">≡</a>` +
      searchPinHtml(q) +
      '<a href="#" class="glyph clear-search" title="clear">×</a>'
    : ''
  $('#list').innerHTML = rows.map(s => rowHtml(s)).join('') ||
    '<div class="row"><span class="p" style="color: var(--dim)">nothing found</span></div>'
  markSelected()
}

const loadList = async (reset = false) => {
  const sidebar = state.sidebar
  if (!reset && (sidebar.loading || !sidebar.cursor)) return
  sidebar.loading = true
  try {
    const cursor = reset ? null : sidebar.cursor
    const page = sidebar.q ? await api.search(sidebar.q, cursor) : await api.recent(cursor)
    sidebar.rows = reset ? page.items : sidebar.rows.concat(page.items)
    sidebar.cursor = page.next_cursor
    renderList()
  } finally {
    sidebar.loading = false
  }
}

const refreshSidebar = () => Promise.all([loadPinned(), loadList(true)])

const filters = () => ({
  start: $('#f-start').value,
  end: $('#f-end').value,
  place: $('#f-place').value,
  source: $('#f-source').value,
  text: $('#f-text').value.trim()
})

const clearFilters = () => {
  for (const id of ['#f-start', '#f-end', '#f-place', '#f-source', '#f-text']) $(id).value = ''
}

const showFilters = open => {
  $('#filters').hidden = !open
  $('#f-toggle').setAttribute('aria-expanded', open)
}

const streamParams = () => {
  const view = state.view
  if (view.kind === 'entry') {
    const narrowed = view.active.size < view.tags.length
    return { like: view.id, tags: narrowed ? [...view.active].join(',') : null, ...filters() }
  }
  if (view.kind === 'search') return { q: view.q, ...filters() }
  return filters()
}

const remember = e => {
  const old = state.entries.get(e.id)
  const merged = { ...e, matched: e.matched ?? old?.matched }
  state.entries.set(e.id, merged)
  return merged
}

const attachmentHtml = a => {
  const url = attachmentUrl(a.id)
  const name = escape(a.filename)
  const media = {
    image: `<a href="${url}" target="_blank" rel="noopener"><img src="${url}" alt="${name}"></a>`,
    pdf: `<iframe src="${url}" title="${name}"></iframe>`,
    audio: `<audio controls preload="metadata" src="${url}"></audio>`
  }[a.kind] || ''
  const transcript = a.transcript
    ? `<details><summary>${a.kind === 'audio' ? 'transcript' : 'text'}</summary><pre>${escape(a.transcript)}</pre></details>`
    : ''
  const download = `<a class="download" href="${url}" download="${name}" title="${name}" aria-label="download ${name}"><span class="glyph">⤓</span>${media ? '' : ` ${name}`}</a>`
  return `<div class="attachment">${media}<div>${download}</div>${transcript}</div>`
}

const statusHtml = status => {
  if (!status) return ''
  if (status.state === 'running') return '<span class="status">processing…</span>'
  if (status.state === 'failed') {
    return `<span class="status failed">failed at ${escape(status.step)}: ${escape(status.error)} · <a class="retry">retry</a></span>`
  }
  return ''
}

const placeHtml = e => {
  if (!e.place && !e.location) return ''
  const name = escape(e.place || 'location')
  if (!e.location) return `<span class="glyph map" title="${name}">⌖</span>`
  const { lat, lon } = e.location
  return `<a class="glyph map" href="https://maps.google.com/?q=${lat},${lon}" target="_blank" rel="noopener" title="${name}">⌖</a>`
}

const controlsHtml = e => e.deleted
  ? '<a class="glyph undelete" title="restore">restore</a>'
  : `<a class="glyph pin" title="${e.pinned ? 'unpin' : 'pin'}">${e.pinned ? '▲' : '△'}</a>` +
    `<a class="glyph" href="#entry/${e.id}" title="permalink">#</a>` +
    `<a class="glyph copy" title="copy repa/ link">⧉</a>` +
    '<a class="glyph hist" title="history">⏲</a>' +
    '<a class="glyph del" title="delete">x</a>'

const tagLineHtml = e => e.tags.length
  ? tagsHtml(e.tags, e.matched)
  : '<span class="none">add tags</span>'

const renderTags = (node, e) => {
  $('.tags', node).innerHTML = tagLineHtml(e)
}

const fillEntry = (node, e) => {
  const draft = local.get(draftKey(e.id))
  if (draft && !e.isNew && draft.content === e.content) local.drop(draftKey(e.id))
  const hasDraft = draft && !e.isNew && draft.content !== e.content
  const locked = e.deleted ? ' disabled' : ''
  node.classList.toggle('selected', e.id === selectedId())
  node.innerHTML = `
    <div class="dateline">
      <span class="when" data-time="${localTime(e)}"><input class="date" value="${localTime(e)}" spellcheck="false"${locked}></span>${placeHtml(e)}
      <span class="edited" hidden>edited</span>${statusHtml(e.status)}
      <span class="tags${e.deleted ? ' locked' : ''}" title="click to edit tags">${tagLineHtml(e)}</span>
      <span class="controls">${controlsHtml(e)}</span>
    </div>
    <div class="text">
      <div class="attachments">${e.attachments.map(attachmentHtml).join('')}</div>
      <div class="body">${e.content ? renderContent(e) : ''}</div>
      <textarea class="editor" hidden></textarea>
      ${hasDraft ? '<div class="draft">unsaved changes from before · <a class="draft-restore">restore</a> · <a class="draft-discard">discard</a></div>' : ''}
      <div class="history" hidden></div>
      ${e.backlinks?.length ? `<div class="backlinks">linked from: ${e.backlinks.map(b => `<a href="#entry/${b.id}">${escape(b.preview.slice(0, 40))}</a>`).join(' · ')}</div>` : ''}
    </div>`
}

const entryNode = e => {
  const node = document.createElement('article')
  node.className = 'entry'
  node.dataset.id = e.id
  fillEntry(node, e)
  return node
}

const replaceEntry = e => {
  const merged = remember(e)
  const node = nodeOf(e.id)
  if (node) fillEntry(node, merged)
  return merged
}

const renderHead = () => {
  const view = state.view
  const { total } = state.stream
  const words = `${total} ${total === 1 ? 'entry' : 'entries'}`
  const count = `<span class="count" role="img" aria-label="${words}" title="${words}">(${total})</span>`
  if (view.kind === 'entry') {
    const chips = view.tags.map(t =>
      `<a class="chip${view.active.has(t) ? '' : ' off'}" data-tag="${escape(t)}">${escape(t)}</a>`).join('')
    $('#stream-head').innerHTML = (chips ? `<div class="chips">${chips}</div>` : '<span class="count">no tags</span>') + count
  } else if (view.kind === 'search') {
    $('#stream-head').innerHTML = `<div class="chips">search: “${escape(view.q)}”</div>${count}${searchPinHtml(view.q)}`
  } else if (view.kind === 'new') {
    $('#stream-head').innerHTML = 'new entry'
  } else {
    $('#stream-head').innerHTML = `<span>${view.kind}</span>${count}`
  }
  const filtered = Object.values(filters()).some(Boolean)
  $('#f-toggle').classList.toggle('on', filtered)
  $('#f-toggle').title = filtered ? 'filter (on)' : 'filter'
  $('#add').hidden = $('#f-toggle').hidden = !['entry', 'search'].includes(view.kind)
}

const streamTags = () => state.view.kind === 'entry' ? [...state.view.active]
  : state.view.kind === 'search' ? state.stream.tags : []

const renderStream = () => {
  const box = $('#stream')
  const shown = new Set($$('.entry', box).map(n => n.dataset.id))
  for (const e of state.stream.items) {
    if (!shown.has(e.id)) box.append(entryNode(state.entries.get(e.id)))
  }
  renderHead()
  const { cursor, items } = state.stream
  $('#stream-foot').innerHTML = state.view.kind === 'new' ? ''
    : cursor ? 'scroll for more'
    : items.length ? '<span role="img" aria-label="end" title="end">◆</span>' : 'nothing here'
}

const loadStream = async (reset = false) => {
  const stream = state.stream
  if (!reset && (stream.loading || !stream.cursor)) return
  const token = ++stream.token
  stream.loading = true
  try {
    const page = state.view.kind === 'trash'
      ? await api.trash(reset ? null : stream.cursor)
      : await api.stream({ ...streamParams(), cursor: reset ? null : stream.cursor })
    if (token !== stream.token) return
    stream.items = reset ? page.items : stream.items.concat(page.items)
    stream.cursor = page.next_cursor
    stream.total = page.total ?? page.items.length
    stream.tags = page.stream_tags ?? []
    for (const e of page.items) remember(e)
    if (reset) {
      const keep = state.editing ? nodeOf(state.editing.id) : null
      for (const node of [...$('#stream').children]) if (node !== keep) node.remove()
    }
    renderStream()
  } finally {
    if (token === stream.token) stream.loading = false
  }
}

const openEntry = async id => {
  let origin = state.entries.get(id)
  if (!origin || origin.isNew) {
    try {
      origin = remember(await api.entry(id))
    } catch {
      flash('entry not found')
      return go('#')
    }
  }
  const tags = origin.tags.map(t => t.name)
  state.view = { kind: 'entry', id, tags, active: new Set(tags) }
  markSelected()
  await loadStream(true)
  for (let i = 0; i < 20 && !nodeOf(id) && state.stream.cursor; i++) await loadStream()
  const node = nodeOf(id)
  if (node === $('#stream .entry')) window.scrollTo(0, 0)
  else node?.scrollIntoView({ block: 'start' })
}

const showNew = async () => {
  state.view = { kind: 'new' }
  state.stream = { ...state.stream, items: [], cursor: null, total: 0, tags: [] }
  state.stream.token++
  $('#stream').replaceChildren()
  markSelected()
  renderStream()
  window.scrollTo(0, 0)
  await newEntry([])
}

const adoptNew = saved => {
  if (state.view.kind !== 'new') return
  history.replaceState(null, '', `#entry/${saved.id}`)
  state.viewKey = `entry/${saved.id}`
  const tags = saved.tags.map(t => t.name)
  state.view = { kind: 'entry', id: saved.id, tags, active: new Set(tags) }
  markSelected()
  state.adopting = loadStream(true)
}

const home = () => {
  const first = state.pinned.items.find(i => i.kind === 'entry') ?? state.sidebar.rows[0]
  if (!first) return showNew()
  history.replaceState(null, '', `#entry/${first.id}`)
  state.viewKey = `entry/${first.id}`
  return openEntry(first.id)
}

const route = async () => {
  await save({ stay: false, leaving: true })
  const [kind, ...rest] = location.hash.slice(1).split('/')
  const arg = decodeURIComponent(rest.join('/'))
  const key = `${kind}/${arg}`
  if (key !== state.viewKey) {
    clearFilters()
    showFilters(false)
  }
  state.viewKey = key
  for (const box of $$('.history')) box.hidden = true
  if (kind === 'entry' && arg) return openEntry(arg)
  if (kind === 'new') return showNew()
  if (kind === 'search' && arg) state.view = { kind: 'search', q: arg }
  else if (kind === 'trash') state.view = { kind: 'trash' }
  else return home()
  markSelected()
  await loadStream(true)
  window.scrollTo(0, 0)
}

const autosize = editor => {
  editor.style.height = 'auto'
  editor.style.height = `${editor.scrollHeight}px`
}

const setEditState = (node, text, kind = '') => {
  const label = node && $('.edited', node)
  if (!label) return
  clearTimeout(label.fade)
  label.textContent = text
  label.className = `edited ${kind}`.trim()
  label.hidden = !text
}

const showSaved = id => {
  const node = nodeOf(id)
  setEditState(node, 'saved', 'saved')
  const label = node && $('.edited', node)
  if (label) label.fade = setTimeout(() => { label.hidden = true }, 2500)
}

const markDirty = () => {
  const edit = state.editing
  if (!edit) return
  const node = nodeOf(edit.id)
  const editor = $('.editor', node)
  const e = state.entries.get(edit.id)
  const dirty = editor.value !== e.content
  if (dirty) edit.justSaved = false
  setEditState(node, dirty ? 'edited · ⌘S saves' : edit.justSaved ? 'saved · still editing' : 'editing',
    dirty ? 'dirty' : '')
  autosize(editor)
  if (dirty) {
    local.set(draftKey(edit.id), { content: editor.value, base: edit.base, isNew: edit.isNew, time: e.time, offset: e.offset })
  } else {
    local.drop(draftKey(edit.id))
  }
}

const exitEdit = () => {
  const edit = state.editing
  state.editing = null
  const node = edit && nodeOf(edit.id)
  if (!node) return
  $('.editor', node).hidden = true
  $('.body', node).hidden = false
  setEditState(node, '')
  $('.conflict', node)?.remove()
  const e = state.entries.get(edit.id)
  if (e) $('.body', node).innerHTML = e.content ? renderContent(e) : ''
}

const enterEdit = async (id, caret = null, text = null, base = null) => {
  if (state.editing && state.editing.id !== id) await save({ stay: false })
  if (state.editing?.id === id) return
  const e = state.entries.get(id)
  const node = nodeOf(id)
  if (!e || !node || e.deleted) return
  const editor = $('.editor', node)
  editor.value = text ?? e.content
  editor.hidden = false
  $('.body', node).hidden = true
  $('.draft', node)?.remove()
  state.editing = { id, base: base ?? e.version, isNew: !!e.isNew, saving: null, exitAfter: false }
  autosize(editor)
  editor.focus({ preventScroll: true })
  const at = caret ?? editor.value.length
  editor.setSelectionRange(at, at)
  markDirty()
}

const dropEntry = id => {
  if (state.editing?.id === id) state.editing = null
  nodeOf(id)?.remove()
  local.drop(draftKey(id))
  state.entries.delete(id)
}

const removeEntry = async id => {
  await api.remove(id)
  dropEntry(id)
  const stream = state.stream
  const left = stream.items.filter(e => e.id !== id)
  stream.total -= stream.items.length - left.length
  stream.items = left
  renderStream()
  refreshSidebar()
  if (state.view.kind === 'new') go('#')
}

const newEntryData = (id, extra = {}) => ({
  id,
  time: isoNow(),
  offset: offsetAt(Date.now()),
  content: '',
  format: 'markdown',
  tags: [],
  attachments: [],
  backlinks: [],
  status: { state: 'done' },
  place: null,
  location: null,
  version: 0,
  pinned: false,
  isNew: true,
  ...extra
})

const createPayload = (e, content) => ({
  id: e.id,
  content,
  format: 'markdown',
  tags: e.tags.filter(t => !t.auto).map(t => t.name),
  time: e.time,
  offset: e.offset,
  location: e.location,
  source: 'desktop'
})

const showConflict = (id, current, yours) => {
  remember(current)
  state.editing.base = current.version
  const node = nodeOf(id)
  $('.conflict', node)?.remove()
  $('.editor', node).insertAdjacentHTML('afterend', `
    <div class="conflict">
      changed elsewhere, and the changes couldn't be merged ·
      <a class="keep-mine">keep mine</a> · <a class="use-theirs">use the other version</a>
      <pre>${escape(current.content)}</pre>
    </div>`)
  flash('conflict: choose a version')
}

const showMerged = (editor, content) => {
  const { value, selectionStart } = editor
  const at = content.startsWith(value.slice(0, selectionStart))
    ? selectionStart
    : Math.max(0, content.length - (value.length - selectionStart))
  editor.value = content
  editor.setSelectionRange(at, at)
}

const save = async ({ stay, leaving = false }) => {
  const edit = state.editing
  if (!edit) return
  if (edit.saving) {
    if (!stay) edit.exitAfter = true
    return edit.saving
  }
  const node = nodeOf(edit.id)
  const editor = $('.editor', node)
  const e = state.entries.get(edit.id)
  const content = editor.value
  if (edit.isNew && !content.trim() && !e.attachments.length) {
    local.drop(draftKey(edit.id))
    if (leaving) dropEntry(edit.id)
    else if (!stay) exitEdit()
    return
  }
  if (!edit.isNew && content === e.content && !$('.conflict', node)) {
    local.drop(draftKey(edit.id))
    if (!stay) exitEdit()
    return
  }
  setEditState(node, 'saving…')
  edit.saving = (async () => {
    try {
      const saved = edit.isNew
        ? await api.create(createPayload(e, content))
        : await api.save(edit.id, content, edit.base)
      edit.isNew = false
      edit.base = saved.version
      local.drop(draftKey(edit.id))
      if (saved.merged) flash('merged with changes made elsewhere')
      if (!stay || edit.exitAfter) {
        if (state.editing === edit) exitEdit()
        replaceEntry(saved)
        showSaved(saved.id)
      } else {
        remember(saved)
        $('.conflict', node)?.remove()
        if (saved.merged) showMerged(editor, saved.content)
        edit.justSaved = true
        markDirty()
      }
      adoptNew(saved)
      refreshSidebar()
    } catch (err) {
      if (err.status === 409) {
        showConflict(edit.id, err.data.current, content)
      } else {
        flash(`save failed: ${escape(err.message)}`)
        setEditState(node, 'not saved · still editing', 'error')
      }
    } finally {
      edit.saving = null
    }
  })()
  return edit.saving
}

const deleteEntry = async id => {
  if (!confirm('Delete this entry?')) return
  const edit = state.editing?.id === id ? state.editing : null
  await edit?.saving
  const e = state.entries.get(id)
  const content = $('.editor', nodeOf(id)).value
  try {
    if (e.isNew && !content.trim()) {
      dropEntry(id)
      if (state.view.kind === 'new') go('#')
    } else {
      if (e.isNew) {
        if (edit) state.editing = null
        await api.create(createPayload(e, content))
      } else if (edit) {
        await save({ stay: false })
      }
      await removeEntry(id)
      flash(`deleted · <a data-undo="${id}">undo</a>`, 10000)
    }
  } catch (err) {
    if (edit && e.isNew) state.editing = edit
    flash(`delete failed: ${escape(err.message)}`)
  }
}

const newEntry = async tags => {
  if (state.editing?.isNew) return $('.editor', nodeOf(state.editing.id)).focus()
  await save({ stay: false, leaving: true })
  const e = newEntryData(newId(), { tags: tags.map(name => ({ name, auto: false })) })
  state.entries.set(e.id, e)
  $('#stream').prepend(entryNode(e))
  window.scrollTo(0, 0)
  await enterEdit(e.id)
  navigator.geolocation?.getCurrentPosition(
    p => { e.location = { lat: p.coords.latitude, lon: p.coords.longitude } },
    () => {},
    { timeout: 5000 })
}

const addToStream = () => {
  window.scrollTo(0, 0)
  return newEntry(streamTags())
}

const recoverNewDrafts = async () => {
  for (const key of local.keys('repa-draft-')) {
    const draft = local.get(key)
    if (!draft?.isNew) continue
    const id = key.slice('repa-draft-'.length)
    const exists = await api.entry(id).then(() => true, err => err.status !== 404)
    if (exists) {
      local.drop(key)
      continue
    }
    const e = newEntryData(id, { time: draft.time, offset: draft.offset })
    state.entries.set(id, e)
    $('#stream').prepend(entryNode(e))
    await enterEdit(id, null, draft.content)
    flash('recovered an unsaved new entry')
  }
}

const copyText = async text => {
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    const scratch = Object.assign(document.createElement('textarea'), { value: text })
    document.body.append(scratch)
    scratch.select()
    document.execCommand('copy')
    scratch.remove()
  }
}

const copyLink = async id => {
  await copyText(`repa/${id}`)
  flash(`copied repa/${id}`)
}

const tick = async box => {
  const node = box.closest('.entry')
  const e = state.entries.get(node.dataset.id)
  if (e.isNew || e.deleted) return
  const boxes = $$('input.task', $('.body', node))
  const content = setTask(e.content, boxes.indexOf(box), box.checked, boxes.length)
  if (content === null) {
    box.checked = !box.checked
    return flash("couldn't find that checkbox in the text, so edit it there")
  }
  try {
    replaceEntry(await api.save(e.id, content, e.version))
    refreshSidebar()
  } catch (err) {
    if (err.status === 409) {
      replaceEntry(await api.entry(e.id))
      flash('changed elsewhere, reloaded')
    } else {
      box.checked = !box.checked
      flash('could not save the tick')
    }
  }
}

const toggleHistory = async node => {
  const box = $('.history', node)
  if (!box.hidden) {
    box.hidden = true
    return
  }
  const e = state.entries.get(node.dataset.id)
  const { items } = await api.history(e.id)
  box.innerHTML = items.map(v => {
    const current = v.version === e.version
    const when = localTime({ time: v.time, offset: e.offset })
    return `<div class="version${current ? ' current' : ''}" data-v="${v.version}">v${v.version} · ${when}${current ? ' (current)' : ''}</div>` +
      (current ? '' : `<div class="vbody" data-v="${v.version}" hidden><pre>${escape(v.content)}</pre><a class="vrestore" data-v="${v.version}">restore this version</a></div>`)
  }).join('')
  box.versions = items
  box.hidden = false
}

const attachFiles = async (node, files) => {
  const id = node.dataset.id
  if (state.editing?.id === id) await save({ stay: false })
  const e = state.entries.get(id)
  if (!e) return
  if (e.isNew) {
    remember(await api.create(createPayload(e, '')))
    if (state.editing?.id === id) state.editing = null
  }
  try {
    const saved = replaceEntry(await api.attach(id, files))
    if (e.isNew && nodeOf(id)) adoptNew(saved)
  } catch (err) {
    if (e.isNew && state.editing?.id !== id && !state.entries.get(id)?.content) await removeEntry(id)
    return flash(`attach failed: ${escape(err.message)}`)
  }
  refreshSidebar()
  flash(`attached ${files.length} file${files.length === 1 ? '' : 's'}`)
}

const onStreamClick = async ev => {
  const target = ev.target
  const node = target.closest('.entry')
  if (!node) return
  const id = node.dataset.id
  const e = state.entries.get(id)
  if (target.matches('input.task')) return
  if (target.closest('.body') && !target.closest('a, input') && !getSelection().toString()) {
    return enterEdit(id, caretFromClick($('.body', node), e, ev.clientX, ev.clientY))
  }
  if (target.matches('.pin')) {
    replaceEntry(await api.patch(id, { pinned: !e.pinned }))
    return refreshSidebar()
  }
  if (target.closest('.tags') && !target.matches('.auto') && !e.deleted) {
    // Saving redraws the entry, which would remove the tag field
    await save({ stay: false })
    await state.adopting
    return editTags(nodeOf(id))
  }
  if (target.matches('.hist')) return toggleHistory(node)
  if (target.matches('.copy')) return copyLink(id)
  if (target.matches('.del')) return deleteEntry(id)
  if (target.matches('.undelete')) {
    await api.restore(id)
    node.remove()
    refreshSidebar()
    return flash('restored')
  }
  if (target.matches('.retry')) return replaceEntry(await api.reprocess(id))
  if (target.matches('.auto')) {
    const manual = e.tags.filter(t => !t.auto).map(t => t.name)
    return setTags(node, [...manual, target.dataset.tag])
  }
  if (target.matches('.draft-restore')) {
    const draft = local.get(draftKey(id))
    return enterEdit(id, null, draft.content, draft.base)
  }
  if (target.matches('.draft-discard')) {
    local.drop(draftKey(id))
    return $('.draft', node).remove()
  }
  if (target.matches('.version:not(.current)')) {
    const body = $(`.vbody[data-v="${target.dataset.v}"]`, node)
    body.hidden = !body.hidden
    return
  }
  if (target.matches('.vrestore')) {
    const version = $('.history', node).versions.find(v => String(v.version) === target.dataset.v)
    replaceEntry(await api.save(id, version.content, e.version))
    refreshSidebar()
    return flash(`restored v${version.version} as a new version`)
  }
  if (target.matches('.keep-mine')) {
    $('.conflict', node).remove()
    return save({ stay: false })
  }
  if (target.matches('.use-theirs')) {
    local.drop(draftKey(id))
    exitEdit()
    return replaceEntry(state.entries.get(id))
  }
}

const onStreamChange = async ev => {
  const target = ev.target
  const node = target.closest('.entry')
  if (!node) return
  const e = state.entries.get(node.dataset.id)
  if (target.matches('input.task')) return tick(target)
  if (target.matches('.date')) {
    const time = parseLocal(target.value, e.offset)
    if (!time) {
      target.value = localTime(e)
      return flash('dates look like 2026-11-24 09:30')
    }
    if (e.isNew) {
      const offset = offsetAt(time)
      return remember({ ...e, time: parseLocal(target.value, offset), offset })
    }
    const saved = await api.patch(e.id, { time })
    // the new date can be on the other side of a clock change
    replaceEntry(saved.offset === e.offset ? saved
      : await api.patch(e.id, { time: parseLocal(target.value, saved.offset) }))
    return refreshSidebar()
  }
}

const editTags = node => {
  const e = state.entries.get(node.dataset.id)
  const box = $('.tags', node)
  if ($('.tag-input', box)) return
  const manual = e.tags.filter(t => !t.auto).map(t => t.name).join(', ')
  box.innerHTML = `<input class="tag-input" spellcheck="false" placeholder="tags, comma separated" value="${escape(manual)}">`
  const input = $('.tag-input', box)
  input.focus()
  input.setSelectionRange(input.value.length, input.value.length)
}

const setTags = async (node, tags) => {
  const e = state.entries.get(node.dataset.id)
  const same = tags.join(',') === e.tags.filter(t => !t.auto).map(t => t.name).join(',')
  if (e.isNew) {
    const auto = e.tags.filter(t => t.auto && !tags.includes(t.name))
    const updated = remember({ ...e, tags: [...tags.map(name => ({ name, auto: false })), ...auto] })
    return renderTags(node, updated)
  }
  if (same) return renderTags(node, e)
  const saved = state.editing?.id === e.id ? remember(await api.patch(e.id, { tags })) : replaceEntry(await api.patch(e.id, { tags }))
  renderTags(node, saved)
  refreshSidebar()
  if (state.view.kind === 'entry' && state.view.id === e.id) {
    const names = saved.tags.map(t => t.name)
    state.view = { ...state.view, tags: names, active: new Set(names) }
    loadStream(true)
  }
}

const moveSelection = step => {
  const rows = $$('#sidebar .row[data-id]')
  if (!rows.length) return
  const at = rows.findIndex(r => r.classList.contains('selected'))
  const next = rows[Math.max(0, Math.min(rows.length - 1, at === -1 ? 0 : at + step))]
  next.scrollIntoView({ block: 'nearest' })
  go(`#entry/${next.dataset.id}`)
}

const typing = el => el.matches('input, textarea, select') || el.isContentEditable

const onKey = ev => {
  if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 's') {
    ev.preventDefault()
    return save({ stay: true })
  }
  if (ev.target.matches('.editor') && ev.key === 'Escape') return ev.target.blur()
  if (ev.target.matches('.tag-input, .date') && ev.key === 'Enter') return ev.target.blur()
  if (ev.target.id === 'search' && ev.key === 'Escape') {
    ev.target.value = ''
    state.sidebar.q = ''
    loadList(true)
    return ev.target.blur()
  }
  if (typing(ev.target) || ev.metaKey || ev.ctrlKey || ev.altKey) return
  if (ev.key === 'n') {
    ev.preventDefault()
    return ['entry', 'search'].includes(state.view.kind) ? addToStream() : go('#new')
  }
  if (ev.key === '/') {
    ev.preventDefault()
    return $('#search').focus()
  }
  if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
    ev.preventDefault()
    return moveSelection(ev.key === 'ArrowDown' ? 1 : -1)
  }
}

const unloadSave = () => {
  const edit = state.editing
  if (!edit) return
  const node = nodeOf(edit.id)
  const content = $('.editor', node).value
  const e = state.entries.get(edit.id)
  if (content === e.content || (edit.isNew && !content.trim())) return
  const request = edit.isNew
    ? ['/api/entries', 'POST', createPayload(e, content)]
    : [`/api/entries/${edit.id}/content`, 'PUT', { content, base_version: edit.base }]
  fetch(request[0], {
    method: request[1],
    keepalive: true,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request[2])
  })
}

let searchTimer
const searchNow = () => {
  state.sidebar.q = $('#search').value.trim()
  loadList(true)
}

let filterTimer
const filterNow = () => loadStream(true)

const wire = () => {
  window.addEventListener('hashchange', route)
  window.addEventListener('keydown', onKey)
  window.addEventListener('beforeunload', unloadSave)
  window.addEventListener('scroll', () => {
    if (innerHeight + scrollY > document.body.scrollHeight - 600) loadStream()
  })
  window.addEventListener('dragover', ev => ev.preventDefault())
  window.addEventListener('drop', ev => ev.preventDefault())

  $('#new').addEventListener('click', ev => {
    ev.preventDefault()
    go('#new')
  })
  $('#add').addEventListener('click', ev => {
    ev.preventDefault()
    addToStream()
  })
  $('#search').addEventListener('input', () => {
    clearTimeout(searchTimer)
    searchTimer = setTimeout(searchNow, 250)
  })
  $('#search').addEventListener('keydown', ev => {
    if (ev.key === 'Enter') searchNow()
  })

  const sidebar = $('#sidebar')
  sidebar.addEventListener('scroll', () => {
    if (sidebar.scrollTop + sidebar.clientHeight > sidebar.scrollHeight - 200) loadList()
  })
  sidebar.addEventListener('click', async ev => {
    const row = ev.target.closest('.row')
    if (ev.target.matches('.unpin') && row?.dataset.pin) {
      state.pinned = await api.unpin(row.dataset.pin)
      renderPinned()
      loadList(true)
      const e = row.dataset.id && state.entries.get(row.dataset.id)
      if (e) replaceEntry({ ...e, pinned: false })
      return
    }
    if (ev.target.matches('.pin-search')) {
      ev.preventDefault()
      return toggleSearchPin(ev.target.dataset.q)
    }
    if (ev.target.matches('.clear-search')) {
      ev.preventDefault()
      $('#search').value = ''
      state.sidebar.q = ''
      return loadList(true)
    }
    if (row?.dataset.q) return go(`#search/${encodeURIComponent(row.dataset.q)}`)
    if (row?.dataset.id) go(`#entry/${row.dataset.id}`)
  })

  const pinned = $('#pinned')
  let dragged = null
  pinned.addEventListener('dragstart', ev => {
    dragged = ev.target.closest('.row[data-pin]')
    ev.dataTransfer.effectAllowed = 'move'
  })
  pinned.addEventListener('dragover', ev => {
    const row = ev.target.closest('.row[data-pin]')
    if (!dragged || !row) return
    ev.preventDefault()
    ev.stopPropagation()
    const after = ev.clientY > row.getBoundingClientRect().top + row.offsetHeight / 2
    if (row !== dragged) after ? row.after(dragged) : row.before(dragged)
  })
  pinned.addEventListener('drop', async ev => {
    if (!dragged) return
    ev.preventDefault()
    ev.stopPropagation()
    dragged = null
    state.pinned = await api.reorderPins($$('.row[data-pin]', pinned).map(r => r.dataset.pin))
    renderPinned()
  })
  pinned.addEventListener('dragend', () => { dragged = null })

  $('#stream-head').addEventListener('click', async ev => {
    if (ev.target.matches('.pin-search')) {
      ev.preventDefault()
      return toggleSearchPin(ev.target.dataset.q)
    }
    if (!ev.target.matches('.chip')) return
    const view = state.view
    const tag = ev.target.dataset.tag
    if (view.active.has(tag) && view.active.size > 1) view.active.delete(tag)
    else view.active.add(tag)
    const { scrollLeft } = $('#stream-head .chips')
    await loadStream(true)
    $('#stream-head .chips').scrollLeft = scrollLeft
  })

  for (const day of $$('.day')) {
    const [picker, text] = $$('input', day)
    const setDay = () => {
      text.value = picker.value
      filterNow()
    }
    picker.addEventListener('change', () => {
      setDay()
      text.focus()
    })
    text.addEventListener('change', () => {
      const typed = text.value.trim()
      picker.value = typed
      if (picker.value !== typed) flash('dates look like 2026-12-30')
      setDay()
    })
    $('button', day).addEventListener('click', () => {
      picker.value = text.value
      // Safari closes the calendar only when the date field loses focus
      picker.focus()
      picker.showPicker()
    })
  }
  $('#f-place').addEventListener('change', filterNow)
  $('#f-source').addEventListener('change', filterNow)
  $('#f-text').addEventListener('input', () => {
    clearTimeout(filterTimer)
    filterTimer = setTimeout(filterNow, 300)
  })
  $('#f-toggle').addEventListener('click', () => showFilters($('#filters').hidden))
  $('#f-clear').addEventListener('click', ev => {
    ev.preventDefault()
    clearFilters()
    filterNow()
  })

  $('#flash').addEventListener('click', async ev => {
    const id = ev.target.dataset.undo
    if (!id) return
    await api.restore(id)
    flash('restored')
    refreshSidebar()
    loadStream(true)
  })

  const stream = $('#stream')
  stream.addEventListener('click', onStreamClick)
  stream.addEventListener('change', onStreamChange)
  stream.addEventListener('mousedown', ev => {
    if (ev.target.matches('.del')) ev.preventDefault()
  })
  stream.addEventListener('input', ev => {
    if (!ev.target.matches('.editor')) return
    autosize(ev.target)
    markDirty()
  })
  stream.addEventListener('focusout', ev => {
    if (ev.target.matches('.editor') && state.editing && !$('.conflict', nodeOf(state.editing.id))) {
      save({ stay: false })
    }
    if (ev.target.matches('.tag-input')) setTags(ev.target.closest('.entry'), parseTags(ev.target.value))
  })
  stream.addEventListener('dragover', ev => {
    const node = ev.target.closest('.entry')
    if (!node) return
    ev.preventDefault()
    node.classList.add('dropping')
  })
  stream.addEventListener('dragleave', ev => ev.target.closest('.entry')?.classList.remove('dropping'))
  stream.addEventListener('drop', ev => {
    const node = ev.target.closest('.entry')
    if (!node) return
    ev.preventDefault()
    node.classList.remove('dropping')
    if (ev.dataTransfer.files.length) attachFiles(node, ev.dataTransfer.files)
  })
}

const init = async () => {
  wire()
  state.places = (await api.places()).items
  $('#f-place').insertAdjacentHTML('beforeend',
    [...new Set(state.places.map(p => p.name))].map(name => `<option>${escape(name)}</option>`).join(''))
  await refreshSidebar()
  await route()
  recoverNewDrafts()
}

init().catch(err => {
  $('#stream-head').textContent = `couldn't load: ${err.message}`
  console.error(err)
})
