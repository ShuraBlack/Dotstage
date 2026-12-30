// Thin fetch wrapper. Errors become readable messages (pydantic 422 lists included).
import { t } from './i18n.js'
import { session } from './state.svelte.js'

export async function api(path, { method = 'GET', body, form, signal } = {}) {
  const opts = { method, headers: {}, signal }
  if (form) opts.body = form
  else if (body !== undefined) {
    opts.headers['content-type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }
  const res = await fetch('/api' + path, opts)
  const isJson = res.headers.get('content-type')?.includes('json')
  const data = isJson ? await res.json() : await res.text()
  if (res.status === 401 && path !== '/login' && path !== '/password') session.loggedIn = false
  if (!res.ok) throw new Error(formatError(data, res.status))
  return data
}

function formatError(data, status) {
  const detail = data?.detail ?? data
  if (Array.isArray(detail)) {
    return detail.map((e) => `${(e.loc || []).filter((p) => p !== 'body').join('.')}: ${e.msg}`).join('\n')
  }
  return typeof detail === 'string' && detail ? detail : t('Error {status}', { status })
}
