import { useState } from 'react'
import { CheckCircle2, Pencil, Plus, Trash2, Upload, X } from 'lucide-react'
import { api, useApi } from '../api.js'
import { useAuth } from '../auth.jsx'
import { Badge, Card, Empty, ErrorBox, Field, Loading, MEAL_LABEL, Modal, Notice, PageHead, Tabs, Table, fmt, iso } from '../components/ui.jsx'

const MEALS = ['breakfast', 'lunch', 'snacks', 'dinner']

function Chip({ dish, onRemove, canEdit }) {
  const flag = dish.status === 'needs_confirmation'
  return (
    <span title={flag ? 'Needs manual confirmation against the timetable' : dish.category}
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${flag ? 'bg-amber-100 text-amber-800 ring-1 ring-amber-300' : 'bg-brand-100 text-brand-800'}`}>
      {dish.name}{canEdit && onRemove && <button onClick={onRemove} aria-label={`Remove ${dish.name}`}><X size={12} /></button>}
    </span>
  )
}

export default function MenuPage() {
  const { user } = useAuth()
  const canEdit = ['admin', 'manager'].includes(user.role)
  const [tab, setTab] = useState('weekly')
  const [msg, setMsg] = useState(null)
  const weekly = useApi('/menu/weekly')
  const dishes = useApi('/dishes')
  const [date, setDate] = useState(iso())
  const day = useApi(`/menu/day?date=${date}`)
  const [add, setAdd] = useState(null)       // {dow, meal, dish_id}
  const [edit, setEdit] = useState(null)     // dish being edited / created
  const [ov, setOv] = useState({ date: iso(), meal: 'lunch', ids: [], note: '' })
  const [csv, setCsv] = useState('')

  const run = async (fn, ok) => {
    setMsg(null)
    try { await fn(); setMsg({ t: 'ok', m: ok }); weekly.reload(); dishes.reload(); day.reload() } catch (e) { setMsg({ t: 'err', m: e.message }) }
  }
  if (weekly.loading || dishes.loading) return <Loading />
  if (weekly.error || dishes.error) return <ErrorBox error={weekly.error || dishes.error} onRetry={() => { weekly.reload(); dishes.reload() }} />
  const w = weekly.data

  return (
    <div className="space-y-6">
      <PageHead title="Mess menu" sub="Weekly timetable, daily view, dishes and special-occasion changes">
        <Tabs tabs={[['weekly', 'Weekly'], ['daily', 'Daily'], ...(canEdit ? [['dishes', 'Dishes'], ['special', 'Special day'], ['import', 'Import']] : [])]} value={tab} onChange={setTab} />
      </PageHead>
      <Notice type={msg?.t === 'ok' ? 'ok' : 'err'}>{msg?.m}</Notice>
      {w.needs_confirmation > 0 && <Notice type="warn"><b>{w.needs_confirmation} dishes are flagged "needs confirmation".</b> Their names were blurry or cut off in the timetable photo - please verify them against the official timetable{canEdit ? ' (edit or confirm them under Dishes).' : '.'}</Notice>}

      {tab === 'weekly' && (
        <Card pad={false}>
          <div className="overflow-x-auto">
            <table className="min-w-[900px] w-full">
              <thead><tr><th className="th">Day</th>{MEALS.map((m) => <th key={m} className="th">{MEAL_LABEL[m]}</th>)}</tr></thead>
              <tbody>
                {w.days.map((dn, i) => (
                  <tr key={dn} className="align-top">
                    <td className="td font-bold text-brand-900">{dn}</td>
                    {MEALS.map((m) => (
                      <td key={m} className="td">
                        <div className="flex flex-wrap gap-1.5">
                          {(w.menu[i]?.[m] || []).map((x) => <Chip key={x.entry_id} dish={x} canEdit={canEdit} onRemove={() => run(() => api(`/menu/entry/${x.entry_id}`, { method: 'DELETE' }), 'Dish removed from slot.')} />)}
                          {canEdit && <button className="rounded-full border border-dashed border-brand-300 px-2 py-1 text-xs text-brand-700 hover:bg-brand-50" onClick={() => setAdd({ dow: i, meal: m, dish_id: dishes.data[0]?.id })}><Plus size={12} className="inline" /> add</button>}
                        </div>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === 'daily' && (
        <Card title="Menu for a date" action={<input type="date" className="input !w-auto" value={date} onChange={(e) => setDate(e.target.value)} />}>
          {day.loading ? <Loading /> : day.error ? <ErrorBox error={day.error} /> : (
            <div className="grid gap-4 md:grid-cols-2">
              <p className="md:col-span-2 text-sm font-semibold text-slate-500">{day.data.day}</p>
              {MEALS.map((m) => (
                <div key={m} className="rounded-2xl border border-brand-100 p-4">
                  <h4 className="font-bold">{MEAL_LABEL[m]} {day.data.menu[m][0]?.override && <Badge tone="blue">special menu</Badge>}</h4>
                  <div className="mt-2 flex flex-wrap gap-1.5">{day.data.menu[m].map((x) => <Chip key={x.id} dish={x} />)}{!day.data.menu[m].length && <span className="text-sm text-slate-400">No dishes</span>}</div>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {tab === 'dishes' && canEdit && (
        <Card title={`Dishes (${dishes.data.length})`} action={<button className="btn-primary" onClick={() => setEdit({ name: '', category: 'main', serving_g: 150, status: 'confirmed', recipe: [] })}><Plus size={16} />New dish</button>}>
          <Table head={['Dish', 'Category', 'Serving', 'Cost/serving', 'Recipe', 'Status', '']}>
            {dishes.data.map((d) => (
              <tr key={d.id}>
                <td className="td font-semibold">{d.name}</td><td className="td">{d.category}</td><td className="td">{d.serving_g} g</td><td className="td">{fmt.inr(d.cost_per_serving)}</td>
                <td className="td text-xs text-slate-500">{d.recipe.length ? d.recipe.map((r) => r.name).join(', ') : <Badge tone="amber">no recipe</Badge>}</td>
                <td className="td">{d.status === 'confirmed' ? <Badge tone="green">confirmed</Badge> : <Badge tone="amber">needs confirmation</Badge>}</td>
                <td className="td whitespace-nowrap text-right">
                  {d.status !== 'confirmed' && <button title="Mark confirmed" className="rounded-lg p-1.5 text-brand-700 hover:bg-brand-50" onClick={() => run(() => api(`/dishes/${d.id}`, { method: 'PUT', body: { name: d.name, category: d.category, serving_g: d.serving_g, status: 'confirmed' } }), `${d.name} confirmed.`)}><CheckCircle2 size={16} /></button>}
                  <button title="Edit" className="rounded-lg p-1.5 hover:bg-slate-100" onClick={() => setEdit({ ...d, recipe: d.recipe.map((r) => ({ ingredient_id: r.ingredient_id, qty_per_serving: r.qty_per_serving })) })}><Pencil size={16} /></button>
                  <button title="Delete" className="rounded-lg p-1.5 text-red-600 hover:bg-red-50" onClick={() => window.confirm(`Delete ${d.name}? Dishes with history are archived instead.`) && run(async () => { const r = await api(`/dishes/${d.id}`, { method: 'DELETE' }); setMsg({ t: 'ok', m: `Dish ${r.result}.` }) }, 'Done.')}><Trash2 size={16} /></button>
                </td>
              </tr>
            ))}
          </Table>
        </Card>
      )}

      {tab === 'special' && canEdit && (
        <Card title="Change the menu for a special occasion">
          <div className="grid gap-4 md:grid-cols-3">
            <Field label="Date"><input type="date" className="input" value={ov.date} onChange={(e) => setOv({ ...ov, date: e.target.value })} /></Field>
            <Field label="Meal"><select className="input" value={ov.meal} onChange={(e) => setOv({ ...ov, meal: e.target.value })}>{MEALS.map((m) => <option key={m} value={m}>{MEAL_LABEL[m]}</option>)}</select></Field>
            <Field label="Note"><input className="input" maxLength={200} value={ov.note} onChange={(e) => setOv({ ...ov, note: e.target.value })} placeholder="e.g. Diwali dinner" /></Field>
          </div>
          <p className="label mt-4">Dishes for this meal (tap to select)</p>
          <div className="flex flex-wrap gap-2">
            {dishes.data.map((d) => { const on = ov.ids.includes(d.id); return <button key={d.id} onClick={() => setOv({ ...ov, ids: on ? ov.ids.filter((x) => x !== d.id) : [...ov.ids, d.id] })} className={`rounded-full px-3 py-1 text-xs font-semibold ${on ? 'bg-brand-700 text-white' : 'bg-slate-100 text-slate-600 hover:bg-brand-100'}`}>{d.name}</button> })}
          </div>
          <div className="mt-5 flex gap-2">
            <button className="btn-primary" disabled={!ov.ids.length} onClick={() => run(() => api('/menu/override', { method: 'POST', body: { date: ov.date, meal: ov.meal, dish_ids: ov.ids, note: ov.note || null } }), 'Special menu saved.')}>Save special menu</button>
            <button className="btn-ghost" onClick={() => run(() => api(`/menu/override?date=${ov.date}&meal=${ov.meal}`, { method: 'DELETE' }), 'Reverted to the weekly menu.')}>Revert to weekly menu</button>
          </div>
        </Card>
      )}

      {tab === 'import' && canEdit && (
        <Card title="Import the timetable (CSV)">
          <p className="text-sm text-slate-600">Columns: <code className="rounded bg-slate-100 px-1">day,meal,dish,status</code>. Day = Sunday...Saturday, meal = breakfast / lunch / snacks / dinner. Use status <code className="rounded bg-slate-100 px-1">needs_confirmation</code> for any dish name you cannot read clearly. Unknown dishes are created flagged and without a recipe - nothing is invented. Importing replaces the weekly menu (all-or-nothing).</p>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <label className="btn-ghost cursor-pointer"><Upload size={16} />Choose file<input type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => { const f = e.target.files[0]; if (f) f.text().then(setCsv) }} /></label>
          </div>
          <textarea className="input mt-3 h-52 font-mono text-xs" value={csv} onChange={(e) => setCsv(e.target.value)} placeholder={'day,meal,dish,status\nMonday,breakfast,Aloo Paratha,confirmed'} />
          <button className="btn-primary mt-3" disabled={csv.length < 10} onClick={() => window.confirm('Replace the whole weekly menu with this CSV?') && run(async () => { const r = await api('/menu/import', { method: 'POST', body: { csv, replace: true } }); setMsg({ t: 'ok', m: `Imported ${r.entries} entries (${r.new_dishes_without_recipe} new dishes need recipes).` }) }, 'Imported.')}>Import and replace menu</button>
        </Card>
      )}

      <Modal open={!!add} onClose={() => setAdd(null)} title={add ? `Add dish - ${w.days[add.dow]} ${MEAL_LABEL[add.meal]}` : ''}>
        {add && <div className="space-y-4">
          <Field label="Dish"><select className="input" value={add.dish_id} onChange={(e) => setAdd({ ...add, dish_id: Number(e.target.value) })}>{dishes.data.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
          <button className="btn-primary" onClick={() => run(() => api('/menu', { method: 'POST', body: { day_of_week: add.dow, meal: add.meal, dish_id: add.dish_id } }), 'Dish added.').then(() => setAdd(null))}>Add to menu</button>
        </div>}
      </Modal>
      {edit && <DishEditor dish={edit} onClose={() => setEdit(null)} onSave={(d) => run(() => api(d.id ? `/dishes/${d.id}` : '/dishes', { method: d.id ? 'PUT' : 'POST', body: d }), 'Dish saved.').then(() => setEdit(null))} />}
    </div>
  )
}

function DishEditor({ dish, onClose, onSave }) {
  const meta = useApi('/meta')
  const [d, setD] = useState(dish)
  const rec = d.recipe || []
  const setRec = (i, patch) => setD({ ...d, recipe: rec.map((r, j) => (j === i ? { ...r, ...patch } : r)) })
  return (
    <Modal open onClose={onClose} title={d.id ? 'Edit dish' : 'New dish'} wide>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name (vegetarian only)"><input className="input" value={d.name} maxLength={60} onChange={(e) => setD({ ...d, name: e.target.value })} /></Field>
        <Field label="Category"><select className="input" value={d.category} onChange={(e) => setD({ ...d, category: e.target.value })}>{(meta.data?.categories || ['main']).map((c) => <option key={c}>{c}</option>)}</select></Field>
        <Field label="Serving size (g)"><input type="number" min="20" max="1500" className="input" value={d.serving_g} onChange={(e) => setD({ ...d, serving_g: Number(e.target.value) })} /></Field>
        <Field label="Status"><select className="input" value={d.status} onChange={(e) => setD({ ...d, status: e.target.value })}><option value="confirmed">confirmed</option><option value="needs_confirmation">needs confirmation</option></select></Field>
      </div>
      <p className="label mt-5">Recipe - ingredient quantity per serving (in the ingredient's unit, e.g. 0.07 kg)</p>
      {rec.map((r, i) => (
        <div key={i} className="mb-2 flex gap-2">
          <select className="input" value={r.ingredient_id} onChange={(e) => setRec(i, { ingredient_id: Number(e.target.value) })}>{(meta.data?.ingredients || []).map((x) => <option key={x.id} value={x.id}>{x.name} ({x.unit})</option>)}</select>
          <input type="number" step="0.001" min="0.001" className="input !w-32" value={r.qty_per_serving} onChange={(e) => setRec(i, { qty_per_serving: Number(e.target.value) })} />
          <button className="rounded-lg p-2 text-red-600 hover:bg-red-50" onClick={() => setD({ ...d, recipe: rec.filter((_, j) => j !== i) })} aria-label="Remove"><Trash2 size={16} /></button>
        </div>
      ))}
      <button className="btn-ghost" onClick={() => meta.data && setD({ ...d, recipe: [...rec, { ingredient_id: meta.data.ingredients[0].id, qty_per_serving: 0.01 }] })}><Plus size={16} />Add ingredient</button>
      <div className="mt-6 flex justify-end gap-2"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" onClick={() => onSave({ id: d.id, name: d.name, category: d.category, serving_g: d.serving_g, status: d.status, recipe: rec })}>Save dish</button></div>
    </Modal>
  )
}
