import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Star } from 'lucide-react'
import { api, useApi } from '../api.js'
import { useAuth } from '../auth.jsx'
import { COLORS, Card, ErrorBox, Field, Loading, Notice, PageHead, Table, fmt } from '../components/ui.jsx'

function Stars({ value, onChange }) {
  return <div className="flex gap-1">{[1, 2, 3, 4, 5].map((n) => <button type="button" key={n} onClick={() => onChange(n)} aria-label={`${n} stars`}><Star size={24} className={n <= value ? 'fill-amber-400 text-amber-400' : 'text-slate-300'} /></button>)}</div>
}

export default function Feedback() {
  const { user } = useAuth()
  const dishes = useApi('/dishes')
  const sum = useApi('/feedback/summary')
  const comments = useApi(['admin', 'manager'].includes(user.role) ? '/feedback/comments' : null)
  const [f, setF] = useState({ dish_id: '', rating: 4, quality: 4, portion: 'ok', satisfaction: 4, comment: '' })
  const [msg, setMsg] = useState(null)
  const submit = async (e) => {
    e.preventDefault(); setMsg(null)
    try {
      const r = await api('/feedback', { method: 'POST', body: { ...f, dish_id: Number(f.dish_id || dishes.data[0].id), comment: f.comment || null } })
      setMsg({ t: 'ok', m: r.message }); setF({ ...f, comment: '' }); sum.reload()
    } catch (x) { setMsg({ t: 'err', m: x.message }) }
  }
  if (dishes.loading || sum.loading) return <Loading />
  if (dishes.error || sum.error) return <ErrorBox error={dishes.error || sum.error} />
  const s = sum.data
  return (
    <div className="space-y-6">
      <PageHead title="Student feedback" sub="Optional and anonymous in reports. Feedback shows preferences - it is never used as attendance." />
      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="Rate a dish" className="lg:col-span-2">
          <form onSubmit={submit} className="space-y-4">
            <Notice type={msg?.t === 'ok' ? 'ok' : 'err'}>{msg?.m}</Notice>
            <Field label="Dish"><select className="input" value={f.dish_id || dishes.data[0]?.id} onChange={(e) => setF({ ...f, dish_id: e.target.value })}>{dishes.data.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
            <Field label="Favourite? (overall rating)"><Stars value={f.rating} onChange={(v) => setF({ ...f, rating: v })} /></Field>
            <Field label="Food quality"><Stars value={f.quality} onChange={(v) => setF({ ...f, quality: v })} /></Field>
            <Field label="Meal satisfaction"><Stars value={f.satisfaction} onChange={(v) => setF({ ...f, satisfaction: v })} /></Field>
            <Field label="Portion size"><div className="flex gap-2">{[['small', 'Too small'], ['ok', 'Just right'], ['large', 'Too large']].map(([k, l]) => <button type="button" key={k} onClick={() => setF({ ...f, portion: k })} className={f.portion === k ? 'btn-primary' : 'btn-ghost'}>{l}</button>)}</div></Field>
            <Field label="Comment (optional)"><textarea className="input h-20" maxLength={500} value={f.comment} onChange={(e) => setF({ ...f, comment: e.target.value })} /></Field>
            <button className="btn-primary w-full">Submit feedback</button>
          </form>
        </Card>
        <div className="space-y-6 lg:col-span-3">
          <Card title={`Average rating by dish (${fmt.n(s.overall.n)} responses${s.overall.simulated ? `, ${fmt.n(s.overall.simulated)} simulated` : ''})`}>
            <div className="h-80"><ResponsiveContainer><BarChart data={s.by_dish.slice(0, 15)} layout="vertical" margin={{ left: 30 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" /><XAxis type="number" domain={[0, 5]} tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 11 }} /><Tooltip />
              <Bar dataKey="rating" name="Rating" fill={COLORS.green} radius={[0, 6, 6, 0]} />
            </BarChart></ResponsiveContainer></div>
            <p className="mt-2 text-xs text-slate-500">{s.note}</p>
          </Card>
          <Card title="Portion feedback" pad={false}><Table head={['Dish', 'Responses', 'Rating', 'Quality', 'Satisfaction', 'Too small', 'Just right', 'Too large']}>
            {s.by_dish.map((d) => <tr key={d.dish_id}><td className="td font-semibold">{d.name}</td><td className="td">{d.n}</td><td className="td">{d.rating}</td><td className="td">{d.quality}</td><td className="td">{d.satisfaction}</td><td className="td">{d.small}</td><td className="td">{d.ok}</td><td className="td">{d.large}</td></tr>)}
          </Table></Card>
          {comments.data && comments.data.length > 0 && <Card title="Recent comments">{comments.data.slice(0, 8).map((c, i) => <p key={i} className="border-t border-slate-100 py-2 text-sm first:border-0"><b>{c.dish}</b> ({c.rating}★, {c.portion}) - {c.comment}</p>)}</Card>}
        </div>
      </div>
    </div>
  )
}
