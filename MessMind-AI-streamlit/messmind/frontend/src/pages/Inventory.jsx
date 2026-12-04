import { useState } from 'react'
import { Boxes, IndianRupee, PackagePlus, Pencil, PiggyBank, Plus, Trash2, Utensils } from 'lucide-react'
import { api, useApi } from '../api.js'
import { useAuth } from '../auth.jsx'
import { Badge, Card, ErrorBox, Field, Loading, Modal, Notice, PageHead, Stat, Table, fmt, riskTone } from '../components/ui.jsx'

export default function Inventory() {
  const { user } = useAuth()
  const canEdit = ['admin', 'manager'].includes(user.role)
  const { data, loading, error, reload } = useApi('/inventory')
  const [edit, setEdit] = useState(null)
  const [stock, setStock] = useState(null)
  const [msg, setMsg] = useState(null)
  const run = async (fn, ok) => { setMsg(null); try { await fn(); setMsg({ t: 'ok', m: ok }); reload(); setEdit(null); setStock(null) } catch (e) { setMsg({ t: 'err', m: e.message }) } }
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} onRetry={reload} />
  return (
    <div className="space-y-6">
      <PageHead title="Inventory & cost" sub={`Stock, usage and production cost - last 30 days to ${data.as_of}`}>
        {canEdit && <button className="btn-primary" onClick={() => setEdit({ name: '', unit: 'kg', stock: 0, cost_per_unit: 0, reorder_level: 0 })}><Plus size={16} />New ingredient</button>}
      </PageHead>
      <Notice type={msg?.t === 'ok' ? 'ok' : 'err'}>{msg?.m}</Notice>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat icon={Boxes} label="Stock value" value={fmt.inr(data.stock_value)} />
        <Stat icon={Utensils} label="Production cost (30 d)" value={fmt.inr(data.production_cost_30d)} sub={`${fmt.inr(data.cost_per_meal_served)} per student-meal`} />
        <Stat icon={PiggyBank} label="Avoidable waste (30 d)" value={fmt.inr(data.avoidable_waste_cost_30d)} sub="Potential saving" tone="red" />
        <Stat icon={IndianRupee} label="Leftover / plate waste cost" value={`${fmt.inr(data.unserved_leftover_cost_30d)} / ${fmt.inr(data.plate_waste_cost_30d)}`} tone="amber" />
      </div>
      <Card title="Ingredients" pad={false}>
        <Table head={['Ingredient', 'Stock', 'Reorder level', 'Used (30 d)', 'Days of cover', 'Cost / unit', 'Value', 'Status', '']}>
          {data.items.map((i) => (
            <tr key={i.id}><td className="td font-semibold">{i.name}</td><td className="td">{fmt.n(i.stock, 1)} {i.unit}</td><td className="td">{fmt.n(i.reorder_level, 1)}</td><td className="td">{fmt.n(i.used_30d)} {i.unit}</td>
              <td className="td">{i.days_of_cover ?? '-'}</td><td className="td">{fmt.inr(i.cost_per_unit)}</td><td className="td">{fmt.inr(i.stock_value)}</td><td className="td"><Badge tone={riskTone(i.status)}>{i.status}</Badge></td>
              <td className="td whitespace-nowrap text-right">{canEdit && <>
                <button title="Restock" className="rounded-lg p-1.5 text-brand-700 hover:bg-brand-50" onClick={() => setStock({ id: i.id, name: i.name, qty: '', cost: '' })}><PackagePlus size={16} /></button>
                <button title="Edit" className="rounded-lg p-1.5 hover:bg-slate-100" onClick={() => setEdit(i)}><Pencil size={16} /></button>
                <button title="Delete" className="rounded-lg p-1.5 text-red-600 hover:bg-red-50" onClick={() => window.confirm(`Delete ${i.name}?`) && run(() => api(`/inventory/${i.id}`, { method: 'DELETE' }), 'Ingredient deleted.')}><Trash2 size={16} /></button></>}</td></tr>
          ))}
        </Table>
      </Card>
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? 'Edit ingredient' : 'New ingredient'}>
        {edit && <div className="space-y-3">
          <Field label="Name"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Unit"><select className="input" value={edit.unit} onChange={(e) => setEdit({ ...edit, unit: e.target.value })}>{['kg', 'L', 'g', 'pcs'].map((u) => <option key={u}>{u}</option>)}</select></Field>
            <Field label="Cost per unit (₹)"><input type="number" min="0" className="input" value={edit.cost_per_unit} onChange={(e) => setEdit({ ...edit, cost_per_unit: Number(e.target.value) })} /></Field>
            <Field label="Stock"><input type="number" min="0" className="input" value={edit.stock} onChange={(e) => setEdit({ ...edit, stock: Number(e.target.value) })} /></Field>
            <Field label="Reorder level"><input type="number" min="0" className="input" value={edit.reorder_level} onChange={(e) => setEdit({ ...edit, reorder_level: Number(e.target.value) })} /></Field>
          </div>
          <button className="btn-primary" onClick={() => run(() => api(edit.id ? `/inventory/${edit.id}` : '/inventory', { method: edit.id ? 'PUT' : 'POST', body: { name: edit.name, unit: edit.unit, stock: edit.stock, cost_per_unit: edit.cost_per_unit, reorder_level: edit.reorder_level } }), 'Ingredient saved.')}>Save</button>
        </div>}
      </Modal>
      <Modal open={!!stock} onClose={() => setStock(null)} title={`Restock ${stock?.name || ''}`}>
        {stock && <div className="space-y-3">
          <Field label="Quantity received"><input type="number" min="0" className="input" value={stock.qty} onChange={(e) => setStock({ ...stock, qty: e.target.value })} /></Field>
          <Field label="Total purchase cost (₹)"><input type="number" min="0" className="input" value={stock.cost} onChange={(e) => setStock({ ...stock, cost: e.target.value })} /></Field>
          <button className="btn-primary" disabled={!(Number(stock.qty) > 0)} onClick={() => run(() => api(`/inventory/${stock.id}/restock`, { method: 'POST', body: { qty: Number(stock.qty), cost: Number(stock.cost || 0) } }), 'Stock updated.')}>Add to stock</button>
        </div>}
      </Modal>
    </div>
  )
}
