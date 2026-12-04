import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AlertTriangle, Info, PiggyBank, Scale, Trash2, Users, UtensilsCrossed, Wheat } from 'lucide-react'
import { useApi } from '../api.js'
import { Badge, COLORS, Card, ErrorBox, Loading, MEAL_LABEL, PageHead, SimBanner, Stat, fmt } from '../components/ui.jsx'

const chartBox = 'h-64 w-full'
const tick = { fontSize: 11 }

export default function Dashboard() {
  const { data: d, loading, error, reload } = useApi('/dashboard')
  if (loading) return <Loading text="Computing today's forecast..." />
  if (error) return <ErrorBox error={error} onRetry={reload} />
  const k = d.kpis || {}
  return (
    <div className="space-y-6">
      <PageHead title="Dashboard" sub={`Today: ${d.today} - analytics as of ${d.as_of} (last 30 days)`} />
      <SimBanner status={d.data_status} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat icon={Users} label="Expected students (peak meal)" value={fmt.n(d.peak_meal_attendance)} sub={`${fmt.n(d.expected_students_today)} meal servings across 4 meals`} />
        <Stat icon={Wheat} label="Recommended food today" value={`${fmt.n(d.recommended_kg_today)} kg`} sub={`Tomorrow: ${fmt.n(d.tomorrow_total_kg)} kg`} />
        <Stat icon={UtensilsCrossed} label="Food prepared (30 d)" value={`${fmt.n(k.prepared_kg)} kg`} sub={`Served ${fmt.n(k.served_kg)} kg`} />
        <Stat icon={Scale} label="Unserved leftovers (30 d)" value={`${fmt.n(k.leftover_kg)} kg`} sub={`${k.leftover_pct}% of prepared`} tone="amber" />
        <Stat icon={Trash2} label="Plate waste (30 d)" value={`${fmt.n(k.plate_waste_kg)} kg`} sub="Reported separately from leftovers" tone="amber" />
        <Stat icon={Trash2} label="Waste cost (30 d)" value={fmt.inr(k.waste_cost)} sub="Leftovers + plate waste, by ingredient cost" tone="red" />
        <Stat icon={PiggyBank} label="Potential savings (30 d)" value={fmt.inr(k.potential_savings)} sub="Avoidable over-production vs demand + 7%" />
        <Stat icon={AlertTriangle} label="Shortage (30 d)" value={`${fmt.n(k.shortage_kg)} kg`} sub="Unmet demand" tone="blue" />
      </div>

      <Card title="Today's menu and forecast">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {d.meals.map((m) => (
            <div key={m.meal} className="rounded-2xl border border-brand-100 bg-brand-50/40 p-4">
              <div className="flex items-center justify-between"><h4 className="font-bold">{MEAL_LABEL[m.meal]}</h4><Badge tone={m.mode === 'ml' ? 'green' : 'amber'}>{m.mode === 'ml' ? 'ML' : m.mode}</Badge></div>
              <p className="mt-1 text-xs text-slate-500">{m.dishes.length ? m.dishes.slice(0, 6).join(' - ') + (m.dishes.length > 6 ? ` +${m.dishes.length - 6} more` : '') : 'No menu set'}</p>
              <p className="mt-3 text-2xl font-extrabold font-display text-brand-800">{fmt.n(m.predicted_attendance)}</p>
              <p className="text-xs text-slate-500">expected students ({fmt.n(m.low)}-{fmt.n(m.high)})</p>
              <p className="mt-2 text-sm font-semibold">Cook ~{fmt.n(m.recommended_kg)} kg</p>
              <p className="mt-1 text-xs text-slate-500">{m.actual_attendance != null ? `Actual: ${fmt.n(m.actual_attendance)} students, prepared ${fmt.n(m.prepared_kg)} kg, left ${fmt.n(m.leftover_kg)} kg` : 'Actual not recorded yet'}</p>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Food prepared, served and left over (kg/day)">
          <div className={chartBox}><ResponsiveContainer><AreaChart data={d.daily}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" /><XAxis dataKey="date" tick={tick} tickFormatter={fmt.date} minTickGap={24} /><YAxis tick={tick} /><Tooltip /><Legend />
            <Area dataKey="prepared_kg" name="Prepared" stroke={COLORS.dark} fill={COLORS.dark} fillOpacity={0.12} />
            <Area dataKey="served_kg" name="Served" stroke={COLORS.green} fill={COLORS.green} fillOpacity={0.2} />
            <Area dataKey="leftover_kg" name="Unserved leftover" stroke={COLORS.amber} fill={COLORS.amber} fillOpacity={0.3} />
          </AreaChart></ResponsiveContainer></div>
        </Card>
        <Card title="Predicted vs actual attendance (all meals, per day)">
          {d.pred_vs_actual.length ? <div className={chartBox}><ResponsiveContainer><LineChart data={d.pred_vs_actual}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" /><XAxis dataKey="date" tick={tick} tickFormatter={fmt.date} minTickGap={24} /><YAxis tick={tick} domain={['auto', 'auto']} /><Tooltip /><Legend />
            <Line dataKey="actual" name="Actual" stroke={COLORS.dark} strokeWidth={2} dot={false} />
            <Line dataKey="predicted" name="Predicted" stroke={COLORS.lime} strokeWidth={2} strokeDasharray="5 4" dot={false} />
          </LineChart></ResponsiveContainer></div> : <p className="py-10 text-center text-sm text-slate-400">Comparison appears once predictions and actuals exist for the same dates.</p>}
        </Card>
        <Card title="Weekly waste cost (INR)">
          <div className={chartBox}><ResponsiveContainer><BarChart data={d.weekly}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" /><XAxis dataKey="k" tick={tick} tickFormatter={fmt.date} /><YAxis tick={tick} /><Tooltip formatter={(v) => fmt.inr(v)} /><Legend />
            <Bar dataKey="waste_cost" name="Waste cost" fill={COLORS.amber} radius={[6, 6, 0, 0]} /><Bar dataKey="avoidable_cost" name="Avoidable" fill={COLORS.green} radius={[6, 6, 0, 0]} />
          </BarChart></ResponsiveContainer></div>
        </Card>
        <Card title="Monthly food prepared vs served (kg)">
          <div className={chartBox}><ResponsiveContainer><BarChart data={d.monthly}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" /><XAxis dataKey="k" tick={tick} /><YAxis tick={tick} /><Tooltip /><Legend />
            <Bar dataKey="prepared" name="Prepared" fill={COLORS.dark} radius={[6, 6, 0, 0]} /><Bar dataKey="served" name="Served" fill={COLORS.green} radius={[6, 6, 0, 0]} />
          </BarChart></ResponsiveContainer></div>
        </Card>
      </div>

      <Card title="Alerts">
        {d.alerts.length === 0 ? <p className="text-sm text-slate-500">No alerts - all clear.</p> : (
          <ul className="space-y-2">
            {d.alerts.map((a, i) => (
              <li key={i} className={`flex items-start gap-2 rounded-xl px-3 py-2 text-sm ${a.level === 'high' ? 'bg-red-50 text-red-700' : a.level === 'medium' ? 'bg-amber-50 text-amber-800' : 'bg-sky-50 text-sky-800'}`}>
                {a.level === 'info' ? <Info size={16} className="mt-0.5 shrink-0" /> : <AlertTriangle size={16} className="mt-0.5 shrink-0" />}{a.text}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
