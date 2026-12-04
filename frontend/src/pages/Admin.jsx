import { useState } from 'react'
import { DatabaseZap, Plus, Trash2, Upload } from 'lucide-react'
import { api, useApi } from '../api.js'
import { useAuth } from '../auth.jsx'
import { Badge, Card, ErrorBox, Field, Loading, Modal, Notice, PageHead, Table } from '../components/ui.jsx'

const ROLES = ['admin', 'manager', 'staff', 'student']

export default function Admin() {
  const { user } = useAuth()
  const { data, loading, error, reload } = useApi('/users')
  const [form, setForm] = useState(null)
  const [csv, setCsv] = useState('')
  const [msg, setMsg] = useState(null)
  const run = async (fn, ok) => { setMsg(null); try { const r = await fn(); setMsg({ t: 'ok', m: typeof ok === 'function' ? ok(r) : ok }); reload(); setForm(null) } catch (e) { setMsg({ t: 'err', m: e.message }) } }
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} onRetry={reload} />
  return (
    <div className="space-y-6">
      <PageHead title="Administration" sub="User accounts, role-based access and data management">
        <button className="btn-primary" onClick={() => setForm({ username: '', full_name: '', password: '', role: 'staff' })}><Plus size={16} />New user</button>
      </PageHead>
      <Notice type={msg?.t === 'ok' ? 'ok' : 'err'}>{msg?.m}</Notice>
      <Card title="Users" pad={false}>
        <Table head={['Username', 'Name', 'Role', 'Created', '']}>
          {data.map((u) => (
            <tr key={u.id}><td className="td font-semibold">{u.username}</td><td className="td">{u.full_name}</td>
              <td className="td"><select className="input !w-auto !py-1" value={u.role} disabled={u.id === user.id} onChange={(e) => run(() => api(`/users/${u.id}`, { method: 'PUT', body: { role: e.target.value } }), 'Role updated.')}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select></td>
              <td className="td text-xs text-slate-500">{u.created_at}</td>
              <td className="td text-right">{u.id !== user.id && <button className="rounded-lg p-1.5 text-red-600 hover:bg-red-50" aria-label="Delete user" onClick={() => window.confirm(`Delete ${u.username}?`) && run(() => api(`/users/${u.id}`, { method: 'DELETE' }), 'User deleted.')}><Trash2 size={16} /></button>}</td></tr>
          ))}
        </Table>
      </Card>
      <Card title="Move from simulated to real data">
        <p className="text-sm text-slate-600">Import real historical records (CSV columns: <code className="rounded bg-slate-100 px-1">date,meal,actual_attendance,dish,prepared_kg,served_kg,leftover_kg,plate_waste_kg,shortage_kg,discarded_kg</code>; one row per dish, dish names must already exist). Then remove the simulated records and retrain.</p>
        <label className="btn-ghost mt-3 cursor-pointer"><Upload size={16} />Choose CSV<input type="file" accept=".csv" className="hidden" onChange={(e) => e.target.files[0]?.text().then(setCsv)} /></label>
        <textarea className="input mt-3 h-32 font-mono text-xs" value={csv} onChange={(e) => setCsv(e.target.value)} placeholder="date,meal,actual_attendance,dish,prepared_kg,served_kg,leftover_kg" />
        <div className="mt-3 flex flex-wrap gap-2">
          <button className="btn-primary" disabled={csv.length < 10} onClick={() => run(() => api('/records/import', { method: 'POST', body: { csv } }), (r) => `Saved ${r.meal_records_saved} meal records.${r.errors.length ? ' Issues: ' + r.errors.join(' | ') : ''}`)}>Import records</button>
          <button className="btn-danger" onClick={() => window.confirm('Delete ALL simulated records, feedback and back-tests? This cannot be undone.') && run(() => api('/admin/synthetic', { method: 'DELETE' }), (r) => r.message)}><DatabaseZap size={16} />Remove simulated data</button>
        </div>
      </Card>
      <Modal open={!!form} onClose={() => setForm(null)} title="New user">
        {form && <div className="space-y-3">
          <Field label="Full name"><input className="input" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></Field>
          <Field label="Username"><input className="input" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} /></Field>
          <Field label="Password (min 6)"><input type="password" className="input" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
          <Field label="Role"><select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select></Field>
          <button className="btn-primary" onClick={() => run(() => api('/users', { method: 'POST', body: form }), 'User created.')}>Create user</button>
        </div>}
      </Modal>
    </div>
  )
}
