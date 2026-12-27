const call = async (method, path, body) => {
  const options = { method, headers: {} }
  if (body instanceof FormData) {
    options.body = body
  } else if (body !== undefined) {
    options.headers['Content-Type'] = 'application/json'
    options.body = JSON.stringify(body)
  }
  const response = await fetch(`/api${path}`, options)
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw Object.assign(new Error(data.detail || response.statusText),
      { status: response.status, data })
  }
  return data
}

const query = params => {
  const pairs = Object.entries(params).filter(([, v]) => v != null && v !== '')
  return pairs.length ? `?${new URLSearchParams(pairs)}` : ''
}

export const api = {
  recent: cursor => call('GET', `/entries${query({ cursor })}`),
  pinned: () => call('GET', '/pinned'),
  search: (q, cursor) => call('GET', `/entries/search${query({ q, cursor })}`),
  stream: params => call('GET', `/stream${query(params)}`),
  entry: id => call('GET', `/entries/${id}`),
  create: data => call('POST', '/entries', data),
  save: (id, content, base_version) =>
    call('PUT', `/entries/${id}/content`, { content, base_version }),
  patch: (id, data) => call('PATCH', `/entries/${id}`, data),
  tick: (id, index, checked, base_version) =>
    call('POST', `/entries/${id}/checklist`, { index, checked, base_version }),
  remove: id => call('DELETE', `/entries/${id}`),
  restore: id => call('POST', `/entries/${id}/restore`),
  trash: () => call('GET', '/trash'),
  history: id => call('GET', `/entries/${id}/history`),
  reprocess: id => call('POST', `/entries/${id}/reprocess`),
  attach: (id, files) => {
    const form = new FormData()
    for (const file of files) form.append('files', file)
    return call('POST', `/entries/${id}/attachments`, form)
  },
  places: () => call('GET', '/places'),
  pinSearch: q => call('POST', '/pinned-searches', { q }),
  unpin: id => call('DELETE', `/pins/${id}`),
  reorderPins: ids => call('PUT', '/pins/order', { ids })
}

export const attachmentUrl = id => `/api/attachments/${id}`
