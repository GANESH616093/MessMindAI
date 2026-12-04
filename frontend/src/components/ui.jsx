import { useEffect } from 'react'
import { AlertTriangle, Info, Loader2, X, Inbox, CheckCircle2 } from 'lucide-react'

export const fmt = {
  n: (v, d = 0) => (v === null || v === undefined || Number.isNaN(Number(v)) ? '-' : Number(v).toLocaleString('en-IN', { maximumFractionDigits: d })),
  inr: (v) => (v === null || v === undefined ? '-' : '₹' + Number(v).toLocaleString('en-IN', { maximumFractionDigits: 0 })),
  cap: (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : ''),
  date: (s) => (s ? new Date(s + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) : ''),
}
export const MEAL_LABEL = { breakfast: 'Breakfast', lunch: 'Lunch', snacks: 'Evening Snacks', dinner: 'Dinner' }
export const iso = (d = new Date()) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
export const addDays = (s, n) => { const d = new Date(s + 'T00:00:00'); d.setDate(d.getDate() + n); return iso(d) }

export function Logo({ size = 36, text = true, light = false }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg width={size} height={size} viewBox="0 0 64 64" aria-label="MessMind AI logo">
        <defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#22c55e" /><stop offset="1" stopColor="#14532d" /></linearGradient></defs>
        <rect width="64" height="64" rx="16" fill="url(#lg)" />
        <path d="M14 34h36a18 18 0 0 1-36 0z" fill="#fdfcf7" />
        <path d="M32 30C22 28 20 18 22 12c8 0 14 6 10 18z" fill="#bbf7d0" />
        <circle cx="42" cy="20" r="3" fill="#fdfcf7" /><circle cx="50" cy="28" r="2.4" fill="#fdfcf7" /><path d="M42 20l8 8" stroke="#fdfcf7" strokeWidth="1.6" />
      </svg>
      {text && <span className={`font-display text-xl font-extrabold tracking-tight ${light ? 'text-white' : 'text-brand-900'}`}>MessMind<span className="text-brand-500"> AI</span></span>}
    </div>
  )
}

export const Card = ({ title, action, children, className = '', pad = true }) => (
  <section className={`card animate-fadeUp ${className}`}>
    {(title || action) && (
      <header className="flex items-center justify-between gap-3 px-5 pt-4">
        <h3 className="font-bold text-slate-800">{title}</h3>{action}
      </header>
    )}
    <div className={pad ? 'p-5' : ''}>{children}</div>
  </section>
)

const TONES = { green: 'bg-brand-50 text-brand-700', amber: 'bg-amber-50 text-amber-700', red: 'bg-red-50 text-red-600', blue: 'bg-sky-50 text-sky-700' }
export function Stat({ icon: Icon, label, value, sub, tone = 'green' }) {
  return (
    <div className="card animate-fadeUp p-4 flex items-start gap-3">
      <div className={`rounded-xl p-2.5 ${TONES[tone]}`}>{Icon && <Icon size={20} />}</div>
      <div className="min-w-0">
        <p className="text-xs font-semibold text-slate-500">{label}</p>
        <p className="text-2xl font-extrabold font-display text-slate-900 leading-tight">{value}</p>
        {sub && <p className="text-xs text-slate-500 mt-0.5">{sub}</p>}
      </div>
    </div>
  )
}

const BADGE = { gray: 'bg-slate-100 text-slate-600', green: 'bg-brand-100 text-brand-800', amber: 'bg-amber-100 text-amber-800', red: 'bg-red-100 text-red-700', blue: 'bg-sky-100 text-sky-700' }
export const Badge = ({ tone = 'gray', children }) => <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${BADGE[tone]}`}>{children}</span>
export const riskTone = (r) => ({ high: 'red', medium: 'amber', low: 'green', unknown: 'gray', short: 'red', low_stock: 'amber', ok: 'green', watch: 'amber' }[r] || 'gray')

export const Loading = ({ text = 'Loading...' }) => (
  <div className="flex items-center justify-center gap-2 py-16 text-slate-500"><Loader2 className="animate-spin" size={18} />{text}</div>
)
export const ErrorBox = ({ error, onRetry }) => (
  <div className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 flex items-start gap-3">
    <AlertTriangle size={18} className="mt-0.5 shrink-0" />
    <div className="flex-1"><p className="font-semibold">Something went wrong</p><p>{error}</p></div>
    {onRetry && <button className="btn-ghost" onClick={onRetry}>Retry</button>}
  </div>
)
export const Empty = ({ text = 'Nothing here yet.' }) => (
  <div className="flex flex-col items-center gap-2 py-10 text-slate-400"><Inbox size={28} /><p className="text-sm">{text}</p></div>
)
export const Notice = ({ type = 'info', children }) => {
  if (!children) return null
  const s = { info: 'bg-sky-50 border-sky-200 text-sky-800', ok: 'bg-brand-50 border-brand-200 text-brand-800', err: 'bg-red-50 border-red-200 text-red-700', warn: 'bg-amber-50 border-amber-200 text-amber-800' }[type]
  const I = type === 'ok' ? CheckCircle2 : type === 'info' ? Info : AlertTriangle
  return <div className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-sm ${s}`}><I size={16} className="mt-0.5 shrink-0" /><div>{children}</div></div>
}

export function SimBanner({ status }) {
  if (!status || !status.warning) return null
  return (
    <div className="flex items-start gap-3 rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
      <AlertTriangle size={18} className="mt-0.5 shrink-0" />
      <div>
        <p className="font-bold">Simulated data in use</p>
        <p>{status.warning} Real records: {status.real_records} of {status.min_real_required} needed before models train on real data only.</p>
      </div>
    </div>
  )
}

export function Modal({ open, onClose, title, children, wide }) {
  useEffect(() => {
    const k = (e) => e.key === 'Escape' && onClose()
    if (open) window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/40 p-0 sm:p-4" onMouseDown={onClose}>
      <div className={`bg-white w-full ${wide ? 'sm:max-w-3xl' : 'sm:max-w-lg'} max-h-[92vh] overflow-auto rounded-t-3xl sm:rounded-2xl shadow-2xl animate-fadeUp`} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3 sticky top-0 bg-white">
          <h3 className="font-bold">{title}</h3>
          <button onClick={onClose} className="rounded-lg p-1 hover:bg-slate-100" aria-label="Close"><X size={18} /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  )
}

export const Tabs = ({ tabs, value, onChange }) => (
  <div className="inline-flex flex-wrap gap-1 rounded-2xl bg-brand-50 p-1">
    {tabs.map(([k, label]) => (
      <button key={k} onClick={() => onChange(k)} className={`rounded-xl px-3.5 py-1.5 text-sm font-semibold transition ${value === k ? 'bg-white text-brand-800 shadow-sm' : 'text-slate-500 hover:text-brand-700'}`}>{label}</button>
    ))}
  </div>
)

export const Field = ({ label, children, hint }) => (
  <label className="block"><span className="label">{label}</span>{children}{hint && <span className="text-[11px] text-slate-400">{hint}</span>}</label>
)

export const Table = ({ head, children, empty }) => (
  <div className="overflow-x-auto rounded-xl border border-slate-100">
    <table className="min-w-full"><thead><tr>{head.map((h) => <th key={h} className="th whitespace-nowrap">{h}</th>)}</tr></thead><tbody>{children}</tbody></table>
    {empty}
  </div>
)

export const PageHead = ({ title, sub, children }) => (
  <div className="flex flex-wrap items-end justify-between gap-3">
    <div><h1 className="text-2xl sm:text-3xl font-extrabold text-brand-900">{title}</h1>{sub && <p className="text-sm text-slate-500 mt-1">{sub}</p>}</div>
    <div className="flex flex-wrap items-center gap-2">{children}</div>
  </div>
)

export const COLORS = { green: '#16a34a', dark: '#14532d', lime: '#84cc16', amber: '#f59e0b', red: '#ef4444', sky: '#0ea5e9', cream: '#e7dfc0' }
