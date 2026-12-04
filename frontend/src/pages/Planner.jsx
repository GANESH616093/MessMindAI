import { useEffect, useState } from 'react'
import { Loader2, RotateCcw, Sparkles } from 'lucide-react'
import { api } from '../api.js'
import { Badge, Card, ErrorBox, Field, MEAL_LABEL, Notice, PageHead, SimBanner, Table, Tabs, fmt, iso, addDays, riskTone } from '../components/ui.jsx'

const MEALS = ['breakfast', 'lunch', 'snacks', 'dinner']
const BLANK = { attendance_override: '', buffer: '', temp_c: '', rain_mm: '', is_holiday: false, is_event: false, is_exam: false, is_break: false }

export default function Planner() {
  const [date, setDate] = useState(addDays(iso(), 1))
  const [meal, setMeal] = useState('lunch')
  const [w, setW] = useState(BLANK)
  const [plan, setPlan] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const run = async () => {
    setBusy(true); setErr('')
    const body = { date, meal }
    if (w.attendance_override !== '') body.attendance_override = Number(w.attendance_override)
    if (w.buffer !== '') body.buffer = Number(w.buffer) / 100
    if (w.temp_c !== '') body.temp_c = Number(w.temp_c)
    if (w.rain_mm !== '') body.rain_mm = Number(w.rain_mm)
    ;['is_holiday', 'is_event', 'is_exam', 'is_break'].forEach((k) => { if (w[k]) body[k] = true })
    try { setPlan(await api('/plan', { method: 'POST', body })) } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  useEffect(() => { run() /* eslint-disable-next-line */ }, [date])

  const p = plan?.meals.find((m) => m.meal === meal)
  const whatIf = Object.entries(w).some(([k, v]) => (typeof v === 'boolean' ? v : v !== ''))

  return (
    <div className="space-y-6">
      <PageHead title="Planner & food quantity calculator" sub="Dish-wise cooking quantities from predicted attendance, recipes, buffer, stock and history. Change inputs to simulate scenarios.">
        <input type="date" className="input !w-auto" value={date} onChange={(e) => setDate(e.target.value)} />
      </PageHead>
      {plan && <SimBanner status={plan.data_status} />}

      <Card title="Scenario (what-if) controls" action={whatIf && <Badge tone="blue">what-if active - forecasts not stored</Badge>}>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Override attendance (selected meal)" hint="Leave blank to use the AI prediction"><input type="number" min="1" max="20000" className="input" value={w.attendance_override} onChange={(e) => setW({ ...w, attendance_override: e.target.value })} /></Field>
          <Field label="Safety buffer %" hint="Blank = default 7%"><input type="number" min="0" max="50" className="input" value={w.buffer} onChange={(e) => setW({ ...w, buffer: e.target.value })} /></Field>
          <Field label="Temperature °C" hint="Blank = seasonal average"><input type="number" min="-10" max="55" className="input" value={w.temp_c} onChange={(e) => setW({ ...w, temp_c: e.target.value })} /></Field>
          <Field label="Rain mm" hint="Blank = seasonal average"><input type="number" min="0" max="500" className="input" value={w.rain_mm} onChange={(e) => setW({ ...w, rain_mm: e.target.value })} /></Field>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-4">
          {[['is_holiday', 'Holiday'], ['is_event', 'Campus event'], ['is_exam', 'Exam period'], ['is_break', 'Semester break']].map(([k, l]) => (
            <label key={k} className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" className="h-4 w-4 accent-green-700" checked={w[k]} onChange={(e) => setW({ ...w, [k]: e.target.checked })} />{l}</label>
          ))}
          <div className="ml-auto flex gap-2">
            <button className="btn-ghost" onClick={() => { setW(BLANK); setTimeout(run, 0) }}><RotateCcw size={16} />Reset</button>
            <button className="btn-primary" onClick={run} disabled={busy}>{busy ? <Loader2 className="animate-spin" size={16} /> : <Sparkles size={16} />}Calculate</button>
          </div>
        </div>
      </Card>
      {err && <ErrorBox error={err} onRetry={run} />}
      {plan && (
        <>
          <Tabs tabs={MEALS.map((m) => [m, MEAL_LABEL[m]])} value={meal} onChange={setMeal} />
          {p && (
            <>
              <div className="grid gap-4 md:grid-cols-4">
                <Card><p className="label">Students expected</p><p className="font-display text-3xl font-extrabold text-brand-800">{fmt.n(p.attendance.used)}</p>
                  <p className="text-xs text-slate-500">{p.attendance.overridden ? `Manual (AI said ${fmt.n(p.attendance.predicted)})` : `Range ${fmt.n(p.attendance.low)}-${fmt.n(p.attendance.high)} (80%)`}</p></Card>
                <Card><p className="label">Model</p><p className="font-bold">{p.attendance.model}</p><Badge tone={p.attendance.mode === 'ml' ? 'green' : 'amber'}>{p.attendance.mode}</Badge></Card>
                <Card><p className="label">Total to cook</p><p className="font-display text-3xl font-extrabold text-brand-800">{fmt.n(p.total_recommended_kg)} kg</p></Card>
                <Card><p className="label">Context</p><p className="text-sm">{fmt.n(p.context.temp_c, 1)}°C - {fmt.n(p.context.rain_mm, 1)} mm rain</p>
                  <div className="mt-1 flex flex-wrap gap-1">{['holiday', 'event', 'exam', 'break'].filter((k) => p.context['is_' + k]).map((k) => <Badge key={k} tone="blue">{k}</Badge>)}{p.menu_override && <Badge tone="blue">special menu</Badge>}</div></Card>
              </div>
              {p.warnings.slice(0, 4).map((x, i) => <Notice key={i} type="warn">{x}</Notice>)}
              <Card title={`${MEAL_LABEL[meal]} - cooking recommendation per dish`} pad={false}>
                <Table head={['Dish', 'g / student', 'Predicted demand', 'Buffer', 'Cook (kg)', 'Servings', 'Waste risk', 'Past practice', 'Potential saving']}>
                  {p.dishes.map((d) => (
                    <tr key={d.dish_id}>
                      <td className="td font-semibold">{d.name}{d.needs_confirmation && <span className="ml-1 text-amber-600" title="Needs confirmation">*</span>}</td>
                      <td className="td">{fmt.n(d.grams_per_student, 0)}</td><td className="td">{fmt.n(d.predicted_demand_kg, 1)} kg</td>
                      <td className="td" title={d.buffer_reason}>{d.buffer_pct}%</td>
                      <td className="td font-extrabold text-brand-800">{fmt.n(d.recommended_kg, 1)}</td><td className="td">{fmt.n(d.servings)}</td>
                      <td className="td"><Badge tone={riskTone(d.waste_risk)}>{d.waste_risk}{d.waste_risk !== 'unknown' && ` (${d.avg_leftover_pct}%)`}</Badge></td>
                      <td className="td">{d.historical_practice_kg ? `${fmt.n(d.historical_practice_kg, 1)} kg` : '-'}</td>
                      <td className="td">{d.potential_saving_inr ? `${fmt.inr(d.potential_saving_inr)} (${fmt.n(d.potential_saving_kg, 1)} kg)` : '-'}</td>
                    </tr>
                  ))}
                </Table>
                {!p.dishes.length && <p className="p-6 text-center text-sm text-slate-400">No dishes on the menu for this meal.</p>}
              </Card>
              <Card title={`Ingredients for ${MEAL_LABEL[meal]}`} pad={false}><IngTable rows={p.ingredients} /></Card>
            </>
          )}
          <Card title={`Whole day (${plan.day}) - ingredient requirement vs stock, purchase list`} pad={false}><IngTable rows={plan.ingredients} /></Card>
        </>
      )}
    </div>
  )
}

function IngTable({ rows }) {
  return (
    <Table head={['Ingredient', 'Required', 'In stock', 'Shortfall', 'Buy (incl. reorder level)', 'Purchase cost', 'Status']}>
      {rows.map((i) => (
        <tr key={i.ingredient_id}><td className="td font-semibold">{i.name}</td><td className="td">{fmt.n(i.required, 1)} {i.unit}</td><td className="td">{fmt.n(i.stock, 1)} {i.unit}</td>
          <td className="td">{i.shortfall ? <b className="text-red-600">{fmt.n(i.shortfall, 1)} {i.unit}</b> : '-'}</td><td className="td">{i.purchase_qty ? `${i.purchase_qty} ${i.unit}` : '-'}</td>
          <td className="td">{i.purchase_cost ? fmt.inr(i.purchase_cost) : '-'}</td><td className="td"><Badge tone={riskTone(i.status)}>{i.status}</Badge></td></tr>
      ))}
    </Table>
  )
}
