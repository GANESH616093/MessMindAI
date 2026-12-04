import { useCallback, useEffect, useState } from 'react'

const BASE = import.meta.env.VITE_API_URL || ''
let token = localStorage.getItem('mm_token')

export const setToken = (t) => {
  token = t
  if (t) localStorage.setItem('mm_token', t)
  else localStorage.removeItem('mm_token')
}
export const hasToken = () => !!token

function message(j, fallback) {
  if (!j) return fallback
  if (typeof j.detail === 'string') return j.detail
  if (Array.isArray(j.detail)) return j.detail.map((d) => `${(d.loc || []).slice(-1)[0]}: ${d.msg}`).join('; ')
  return fallback
}

export async function api(path, { method = 'GET', body, raw = false } = {}) {
  let res
  try {
    res = await fetch(`${BASE}/api${path}`, {
      method,
      headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new Error('Cannot reach the server. Check that the backend is running.')
  }
  if (res.status === 401 && token && !path.startsWith('/auth/login')) {
    setToken(null)
    window.dispatchEvent(new Event('mm-logout'))
  }
  if (!res.ok) {
    let j = null
    try { j = await res.json() } catch { /* not json */ }
    throw new Error(message(j, `Request failed (${res.status})`))
  }
  return raw ? res : res.json()
}

export async function download(path, filename) {
  const res = await api(path, { raw: true })
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

/** Data hook: const { data, loading, error, reload } = useApi('/dashboard') */
export function useApi(path, deps = []) {
  const [state, setState] = useState({ data: null, loading: true, error: null })
  const load = useCallback(async () => {
    if (!path) return
    setState((s) => ({ ...s, loading: true, error: null }))
    try {
      setState({ data: await api(path), loading: false, error: null })
    } catch (e) {
      setState({ data: null, loading: false, error: e.message })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps])
  useEffect(() => { load() }, [load])
  return { ...state, reload: load }
}
