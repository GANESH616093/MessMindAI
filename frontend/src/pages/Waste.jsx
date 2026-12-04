import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ClipboardList, Lightbulb, Save, Sparkles } from 'lucide-react'
import { api, useApi } from '../api.js'
import { Badge, COLORS, Card, Empty, ErrorBox, Field, Loading, MEAL_LABEL, Notice, PageHead, SimBanner, Stat, Table, Tabs, fmt, iso } from '../components/ui.jsx'

const MEALS = ['breakfast', 'lunch', 'snacks', 'dinner']
const COLS = [['prepared_kg', 'Prepared'], ['served_kg', 'Served'], ['leftover_kg', 'Unserved leftover'], ['plate_waste_kg', 'Plate waste'], ['shortage_kg', 'Shortage'], ['discarded_kg', 'Discarded']]

export default function Waste() {
  const [tab, setTab] = useState('analytics')
  const [days, setDays] = useState(30)
  const w = useApi(`/waste/summary?days=${days}`, [])
  const rec = useApi('/records?limit=15')
  const meta = useApi('/meta')
  return (
    <div className="space-y-6">
      <PageHead title="Food waste monitoring" sub="Unserved leftovers (kitchen side) and plate waste (consumer side) are always shown separately">
        <Tabs tabs={[['analytics', 'Analytics'], ['enter', 'Enter record']]} value={tab} onChange={setTab} />
      </PageHead>
      <SimBanner status={meta.data?.data_status} />
      {tab === 'enter' ? <Entry onSaved={() => { rec.reload(); w.reload() }} /> : (
        <>
          <div className="flex gap-2">{[14, 30, 90].map((d) => <button key={d} onClick={() => setDays(d)} className={days === d ? 'btn-primary' : 'btn-ghost'}>{d} days</button>)}</div>
          {w.loading ? <Loading /> : w.error ? <ErrorBox error={w.error} onRetry={w.reload} /> : !w.data.by_dish.length ? <Empty text="No records yet. Use 'Enter record' to log a meal." /> : <Analytics w={w.data} />}
          <Card title="Recent records" pad={false}>
            {rec.data && (rec.data.length ? <Table head={['Date', 'Meal', 'Students', 'Prepared', 'Served', 'Unserved leftover', 'Plate waste', 'Shortage', 'Source']}>
              {rec.data.map((r) => <tr key={r.date + r.meal}><td className="td">{r.date}</td><td className="td">{MEAL_LABEL[r.meal]}</td><td className="td">{fmt.n(r.actual_attendance)}</td><td className="td">{r.prepared_kg} kg</td><td className="td">{r.served_kg} kg</td><td className="td">{r.leftover_kg} kg</td><td className="td">{r.plate_waste_kg} kg</td><td className="td">{r.shortage_kg} kg</td><td className="td">{r.is_synthetic ? <Badge tone="amber">simulated</Badge> : <Badge tone="green">real</Badge>}</td></tr>)}
            </Table> : <Empty />)}
          </Card>
        </>
      )}
    </div>
  )
}

function Analytics({ w }) {
  const t = w.totals
  const top = w.by_dish.slice(0, 10)
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label={`Unserved leftovers (${w.from} to ${w.to})`} value={`${fmt.n(t.leftover_kg)} kg`} sub={`${t.leftover_pct.toFixed(1)}% of prepared - ${fmt.inr(t.leftover_cost)}`} tone="amber" icon={ClipboardList} />
        <Stat label="Plate waste" value={`${fmt.n(t.plate_waste_kg)} kg`} sub={`${t.plate_pct.toFixed(1)}% of served - ${fmt.inr(t.plate_cost)}`} tone="amber" icon={ClipboardList} />
        <Stat label="Shortages (unmet demand)" value={`${fmt.n(t.shortage_kg)} kg`} sub="Under-production" tone="blue" icon={ClipboardList} />
        <Stat label="Avoidable over-production" value={fmt.inr(t.avoidable_cost)} sub={`${fmt.n(t.avoidable_kg)} kg above demand + 7%`} tone="red" icon={ClipboardList} />
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Most wasted dishes (kg)"><div className="h-72"><ResponsiveContainer><BarChart data={top} layout="vertical" margin={{ left: 30 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" /><XAxis type="number" tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 11 }} /><Tooltip /><Legend />
          <Bar dataKey="leftover_kg" name="Unserved leftover" stackId="a" fill={COLORS.amber} /><Bar dataKey="plate_waste_kg" name="Plate waste" stackId="a" fill={COLORS.red} />
        </BarChart></ResponsiveContainer></div></Card>
        <Card title="By day of week (kg)"><div className="h-72"><ResponsiveContainer><BarChart data={w.by_day}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" /><XAxis dataKey="day" tickFormatter={(d) => d.slice(0, 3)} tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} /><Tooltip /><Legend />
          <Bar dataKey="leftover_kg" name="Unserved leftover" fill={COLORS.amber} radius={[6, 6, 0, 0]} /><Bar dataKey="plate_waste_kg" name="Plate waste" fill={COLORS.red} radius={[6, 6, 0, 0]} />
        </BarChart></ResponsiveContainer></div></Card>
        <Card title="By meal (kg)"><div className="h-64"><ResponsiveContainer><BarChart data={w.by_meal.map((m) => ({ ...m, meal: MEAL_LABEL[m.meal] }))}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" /><XAxis dataKey="meal" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} /><Tooltip /><Legend />
          <Bar dataKey="leftover_kg" name="Unserved leftover" fill={COLORS.amber} radius={[6, 6, 0, 0]} /><Bar dataKey="plate_waste_kg" name="Plate waste" fill={COLORS.red} radius={[6, 6, 0, 0]} /><Bar dataKey="shortage_kg" name="Shortage" fill={COLORS.sky} radius={[6, 6, 0, 0]} />
        </BarChart></ResponsiveContainer></div></Card>
        <Card title="Recommendations">
          {w.recommendations.length ? <ul className="space-y-2">{w.recommendations.map((r, i) => <li key={i} className={`flex gap-2 rounded-xl px-3 py-2 text-sm ${r.severity === 'high' ? 'bg-red-50 text-red-800' : 'bg-amber-50 text-amber-900'}`}><Lightbulb size={16} className="mt-0.5 shrink-0" />{r.text}</li>)}</ul> : <p className="text-sm text-slate-500">No dish crosses the waste thresholds.</p>}
        </Card>
      </div>
      <Card title="Waste by dish" pad={false}>
        <Table head={['Dish', 'Services', 'Prepared', 'Unserved leftover', '% of prepared', 'Plate waste', '% of served', 'Shortage events', 'Discarded', 'Leftover cost']}>
          {w.by_dish.map((d) => <tr key={d.dish_id}><td className="td font-semibold">{d.name}</td><td className="td">{d.n}</td><td className="td">{fmt.n(d.prepared_kg)} kg</td><td className="td">{fmt.n(d.leftover_kg)} kg</td>
            <td className="td"><Badge tone={d.leftover_pct > 12 ? 'red' : d.leftover_pct > 7 ? 'amber' : 'green'}>{d.leftover_pct.toFixed(1)}%</Badge></td><td className="td">{fmt.n(d.plate_waste_kg)} kg</td><td className="td">{d.plate_pct.toFixed(1)}%</td><td className="td">{d.shortage_events}</td><td className="td">{fmt.n(d.discarded_kg)} kg</td><td className="td">{fmt.inr(d.leftover_cost)}</td></tr>)}
        </Table>
      </Card>
    </>
  )
}

function Entry({ onSaved }) {
  const [date, setDate] = useState(iso())
  const [meal, setMeal] = useState('lunch')
  const [att, setAtt] = useState('')
  const [rows, setRows] = useState([])
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setMsg(null)
    api(`/menu/day?date=${date}`).then((r) => setRows(r.menu[meal].map((d) => ({ dish_id: d.id, name: d.name, prepared_kg: '', served_kg: '', leftover_kg: '', plate_waste_kg: '', shortage_kg: '', discarded_kg: '' })))).catch((e) => setMsg({ t: 'err', m: e.message }))
  }, [date, meal])

  const set = (i, k, v) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)))
  const prefill = async () => {
    try {
      const p = await api('/plan', { method: 'POST', body: { date, meal } })
      const m = p.meals.find((x) => x.meal === meal)
      setRows(rows.map((r) => ({ ...r, prepared_kg: (m.dishes.find((d) => d.dish_id === r.dish_id)?.recommended_kg ?? '') })))
      setMsg({ t: 'ok', m: 'Prepared quantities prefilled with the recommendation - edit them to what was actually cooked.' })
    } catch (e) { setMsg({ t: 'err', m: e.message }) }
  }
  const num = (v) => (v === '' ? 0 : Number(v))
  const save = async () => {
    setMsg(null)
    for (const r of rows) {
      if (r.prepared_kg === '' || r.served_kg === '' || r.leftover_kg === '') return setMsg({ t: 'err', m: `${r.name}: prepared, served and unserved leftover are required.` })
      if (num(r.served_kg) + num(r.leftover_kg) > num(r.prepared_kg) * 1.05 + 0.2) return setMsg({ t: 'err', m: `${r.name}: served + leftover is more than prepared.` })
      if (num(r.plate_waste_kg) > num(r.served_kg)) return setMsg({ t: 'err', m: `${r.name}: plate waste cannot exceed served.` })
    }
    if (att === '') return setMsg({ t: 'err', m: 'Enter the actual attendance.' })
    setBusy(true)
    try {
      await api('/records', { method: 'POST', body: { date, meal, actual_attendance: Number(att), dishes: rows.map((r) => ({ dish_id: r.dish_id, prepared_kg: num(r.prepared_kg), served_kg: num(r.served_kg), leftover_kg: num(r.leftover_kg), plate_waste_kg: num(r.plate_waste_kg), shortage_kg: num(r.shortage_kg), discarded_kg: num(r.discarded_kg) })) } })
      setMsg({ t: 'ok', m: 'Record saved. Inventory stock was updated.' }); onSaved()
    } catch (e) { setMsg({ t: 'err', m: e.message }) } finally { setBusy(false) }
  }
  return (
    <Card title="Enter a meal record">
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Date"><input type="date" max={iso()} className="input" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
        <Field label="Meal"><select className="input" value={meal} onChange={(e) => setMeal(e.target.value)}>{MEALS.map((m) => <option key={m} value={m}>{MEAL_LABEL[m]}</option>)}</select></Field>
        <Field label="Actual attendance (students)"><input type="number" min="0" className="input" value={att} onChange={(e) => setAtt(e.target.value)} /></Field>
      </div>
      <div className="mt-4"><Notice type={msg?.t === 'ok' ? 'ok' : 'err'}>{msg?.m}</Notice></div>
      <div className="mt-4 overflow-x-auto"><table className="min-w-[860px] w-full">
        <thead><tr><th className="th">Dish</th>{COLS.map(([, l]) => <th key={l} className="th">{l} (kg)</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={r.dish_id}><td className="td font-semibold">{r.name}</td>
          {COLS.map(([k]) => <td key={k} className="td"><input type="number" min="0" step="0.1" className="input !py-1.5" value={r[k]} onChange={(e) => set(i, k, e.target.value)} aria-label={`${r.name} ${k}`} /></td>)}</tr>)}</tbody>
      </table>{!rows.length && <Empty text="No dishes on the menu for this date and meal." />}</div>
      <p className="mt-2 text-xs text-slate-500">Unserved leftover = cooked but never served. Plate waste = served but not eaten (leave blank if not measured). Shortage = estimated unmet demand. Discarded = leftovers thrown away.</p>
      <div className="mt-4 flex gap-2"><button className="btn-ghost" onClick={prefill} disabled={!rows.length}><Sparkles size={16} />Prefill prepared from AI</button><button className="btn-primary" onClick={save} disabled={busy || !rows.length}><Save size={16} />Save record</button></div>
    </Card>
  )
}
