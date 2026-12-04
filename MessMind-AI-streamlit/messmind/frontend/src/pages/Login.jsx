import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { api } from '../api.js'
import { useAuth } from '../auth.jsx'
import { Field, Logo, Notice } from '../components/ui.jsx'

const DEMO = [['admin', 'admin123'], ['manager', 'manager123'], ['staff', 'staff123'], ['student', 'student123']]

export default function Login() {
  const { user, login } = useAuth()
  const nav = useNavigate()
  const [mode, setMode] = useState('login')
  const [f, setF] = useState({ username: '', password: '', full_name: '' })
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const [busy, setBusy] = useState(false)
  if (user) return <Navigate to="/app" replace />
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    setErr(''); setOk(''); setBusy(true)
    try {
      if (mode === 'register') {
        await api('/auth/register', { method: 'POST', body: { username: f.username, full_name: f.full_name, password: f.password } })
        setOk('Account created. Sign in below.'); setMode('login')
      } else {
        await login(f.username, f.password)
        nav('/app', { replace: true })
      }
    } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-brand-900 p-10 text-brand-50 lg:flex">
        <Link to="/"><Logo light /></Link>
        <div><h2 className="text-4xl font-extrabold leading-tight">Less waste.<br />Better meals.<br />Smarter kitchens.</h2><p className="mt-4 max-w-md text-brand-100">Sign in to see today's forecast, cooking quantities and waste analytics.</p></div>
        <p className="text-xs text-brand-200">Demo data is simulated and labelled as such throughout the app.</p>
      </div>
      <div className="flex items-center justify-center bg-cream-50 p-6">
        <form onSubmit={submit} className="card w-full max-w-md space-y-4 p-7 animate-fadeUp">
          <div className="lg:hidden"><Logo /></div>
          <h1 className="text-2xl font-extrabold text-brand-900">{mode === 'login' ? 'Welcome back' : 'Create a student account'}</h1>
          <Notice type="err">{err}</Notice><Notice type="ok">{ok}</Notice>
          {mode === 'register' && <Field label="Full name"><input className="input" value={f.full_name} onChange={set('full_name')} required minLength={2} /></Field>}
          <Field label="Username"><input className="input" value={f.username} onChange={set('username')} required autoComplete="username" /></Field>
          <Field label="Password"><input className="input" type="password" value={f.password} onChange={set('password')} required minLength={mode === 'register' ? 6 : 1} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} /></Field>
          <button className="btn-primary w-full py-2.5" disabled={busy}>{busy && <Loader2 className="animate-spin" size={16} />}{mode === 'login' ? 'Sign in' : 'Register'}</button>
          <button type="button" className="w-full text-center text-sm font-semibold text-brand-700 hover:underline" onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setErr('') }}>
            {mode === 'login' ? 'New student? Create an account' : 'Have an account? Sign in'}
          </button>
          {mode === 'login' && (
            <div className="rounded-xl bg-brand-50 p-3">
              <p className="mb-2 text-xs font-bold text-brand-800">Demo accounts (click to fill)</p>
              <div className="flex flex-wrap gap-2">
                {DEMO.map(([u, p]) => <button type="button" key={u} onClick={() => setF({ ...f, username: u, password: p })} className="rounded-lg bg-white px-2.5 py-1 text-xs font-semibold text-brand-800 shadow-sm hover:bg-brand-100">{u}</button>)}
              </div>
            </div>
          )}
        </form>
      </div>
    </div>
  )
}
