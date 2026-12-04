import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Download, FileSpreadsheet, FileText } from 'lucide-react'
import { download, useApi } from '../api.js'
import { COLORS, Card, ErrorBox, Loading, MEAL_LABEL, Notice, PageHead, Stat, Table, Tabs, fmt } from '../components/ui.jsx'

export default function Reports() {
  const [period, setPeriod] = useState('weekly')
  const [date, setDate] = useState('')
  const [err, setErr] = useState('')
  const { data: r, loading, error, reload } = useApi(`/reports?period=${period}${date ? `&date=${date}` : ''}`)
  const dl = async (fmt_) => { setErr(''); try { await download(`/reports/export?period=${period}&fmt=${fmt_}${date ? `&date=${date}` : ''}`, `messmind_${period}.${fmt_}`) } catch (e) { setErr(e.message) } }
  return (
    <div className="space-y-6">
      <PageHead title="Reports & analytics" sub="Daily, weekly and monthly reports with PDF and Excel export">
        <Tabs tabs={[['daily', 'Daily'], ['weekly', 'Weekly'], ['monthly', 'Monthly']]} value={period} onChange={setPeriod} />
        <input type="date" className="input !w-auto" value={date} onChange={(e) => setDate(e.target.value)} title="Report end date (blank = latest data)" />
        <button className="btn-primary" onClick={() => dl('pdf')}><FileText size={16} />PDF</button>
        <button className="btn-ghost" onClick={() => dl('xlsx')}><FileSpreadsheet size={16} />Excel</button>
      </PageHead>
      <Notice type="err">{err}</Notice>
      {loading ? <Loading /> : error ? <ErrorBox error={error} onRetry={reload} /> : (
        <>
          <Notice type={r.simulated_records ? 'warn' : 'ok'}><b>{r.from} to {r.to}.</b> {r.notice} ({r.simulated_records} of {r.meal_records} meal records simulated)</Notice>
          {r.waste.prepared_kg ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <Stat icon={Download} label="Prepared / served" value={`${fmt.n(r.waste.prepared_kg)} / ${fmt.n(r.waste.served_kg)} kg`} />
              <Stat icon={Download} label="Unserved leftover" value={`${fmt.n(r.waste.leftover_kg)} kg`} sub={`${r.waste.leftover_pct}% of prepared`} tone="amber" />
              <Stat icon={Download} label="Plate waste" value={`${fmt.n(r.waste.plate_waste_kg)} kg`} sub={`${r.waste.plate_pct}% of served`} tone="amber" />
              <Stat icon={Download} label="Production cost" value={fmt.inr(r.cost.production_cost)} sub={`${fmt.inr(r.cost.cost_per_student_meal)} / student-meal - avoidable ${fmt.inr(r.cost.avoidable_waste_cost)}`} tone="red" />
            </div>
          ) : <Notice type="warn">No records in this period.</Notice>}
          <Card title="Predicted vs actual attendance" pad={false}>
            <div className="max-h-96 overflow-auto"><Table head={['Date', 'Meal', 'Predicted', 'Actual', 'Error']}>
              {r.attendance.map((a) => <tr key={a.date + a.meal}><td className="td">{a.date}</td><td className="td">{MEAL_LABEL[a.meal]}</td><td className="td">{a.predicted == null ? '-' : fmt.n(a.predicted)}</td><td className="td">{fmt.n(a.actual)}</td><td className="td">{a.error == null ? '-' : fmt.n(a.error)}</td></tr>)}
            </Table></div>
          </Card>
          <div className="grid gap-6 xl:grid-cols-2">
            <Card title="Predicted vs actual food requirement (kg)"><div className="h-80"><ResponsiveContainer><BarChart data={r.requirements} layout="vertical" margin={{ left: 30 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" /><XAxis type="number" tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="dish" width={110} tick={{ fontSize: 10 }} /><Tooltip /><Legend />
              <Bar dataKey="predicted_kg" name="Predicted" fill={COLORS.lime} /><Bar dataKey="actual_demand_kg" name="Actual demand" fill={COLORS.dark} /><Bar dataKey="prepared_kg" name="Prepared" fill={COLORS.amber} />
            </BarChart></ResponsiveContainer></div><p className="mt-2 text-xs text-slate-500">Predicted values exist only where a forecast was stored (including hold-out back-tests).</p></Card>
            <Card title="Most wasted dishes" pad={false}><Table head={['Dish', 'Prepared kg', 'Leftover kg', 'Leftover %', 'Plate waste kg', 'Leftover cost']}>
              {r.most_wasted.map((d) => <tr key={d.name}><td className="td font-semibold">{d.name}</td><td className="td">{d.prepared_kg}</td><td className="td">{d.leftover_kg}</td><td className="td">{d.leftover_pct}%</td><td className="td">{d.plate_waste_kg}</td><td className="td">{fmt.inr(d.leftover_cost)}</td></tr>)}
            </Table></Card>
          </div>
          <Card title="Ingredient consumption and cost" pad={false}><Table head={['Ingredient', 'Used', 'Cost']}>
            {r.ingredients.map((i) => <tr key={i.name}><td className="td font-semibold">{i.name}</td><td className="td">{fmt.n(i.used, 1)} {i.unit}</td><td className="td">{fmt.inr(i.cost)}</td></tr>)}
          </Table></Card>
          <Card title="Model performance (hold-out)" pad={false}><Table head={['Target', 'Model', 'MAE', 'RMSE', 'R²', 'Selected']}>
            {Object.entries(r.models).flatMap(([t, ms]) => ms.map((m) => <tr key={t + m.model_name}><td className="td">{t}</td><td className="td font-semibold">{m.model_name}</td><td className="td">{fmt.n(m.mae, 2)}</td><td className="td">{fmt.n(m.rmse, 2)}</td><td className="td">{fmt.n(m.r2, 3)}</td><td className="td">{m.selected ? 'yes' : ''}</td></tr>))}
          </Table></Card>
        </>
      )}
    </div>
  )
}
