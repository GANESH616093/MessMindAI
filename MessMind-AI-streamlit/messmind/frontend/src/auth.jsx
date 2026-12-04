import { createContext, useContext, useEffect, useState } from 'react'
import { api, hasToken, setToken } from './api.js'

const Ctx = createContext(null)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [ready, setReady] = useState(!hasToken())

  useEffect(() => {
    if (hasToken()) api('/auth/me').then(setUser).catch(() => setToken(null)).finally(() => setReady(true))
    const out = () => setUser(null)
    window.addEventListener('mm-logout', out)
    return () => window.removeEventListener('mm-logout', out)
  }, [])

  const login = async (username, password) => {
    const r = await api('/auth/login', { method: 'POST', body: { username, password } })
    setToken(r.token)
    setUser(r.user)
    return r.user
  }
  const logout = () => { setToken(null); setUser(null) }
  return <Ctx.Provider value={{ user, ready, login, logout }}>{children}</Ctx.Provider>
}
