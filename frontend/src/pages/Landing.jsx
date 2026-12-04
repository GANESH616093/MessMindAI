import { Link } from 'react-router-dom'
import { ArrowRight, BrainCircuit, Calculator, FileText, LineChart, Package, Recycle, ShieldCheck, Sprout } from 'lucide-react'
import { Logo } from '../components/ui.jsx'

const FEATURES = [
  [BrainCircuit, 'Demand forecasting', 'Linear Regression, Random Forest and Gradient Boosting are compared against a historical-average baseline using time-based validation.'],
  [Calculator, 'Smart quantity calculator', 'Predicted attendance, serving size, recipes, safety buffer, stock and past leftovers become a cooking quantity for every dish.'],
  [Recycle, 'Waste monitoring', 'Unserved leftovers, plate waste, shortages and discards are recorded and reported separately - never merged.'],
  [Package, 'Inventory & cost', 'Ingredient requirements, purchase suggestions and the rupee impact of avoidable waste.'],
  [LineChart, 'Predicted vs actual', 'Every forecast is stored and compared with what really happened, so model quality is monitored continuously.'],
  [FileText, 'Reports', 'Daily, weekly and monthly reports exported as PDF or Excel.'],
]

export default function Landing() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-cream-100 via-cream-50 to-white">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
        <Logo />
        <Link to="/login" className="btn-primary">Sign in <ArrowRight size={16} /></Link>
      </header>
      <section className="mx-auto grid max-w-6xl items-center gap-10 px-5 pb-16 pt-8 lg:grid-cols-2">
        <div className="animate-fadeUp">
          <span className="inline-flex items-center gap-2 rounded-full bg-brand-100 px-3 py-1 text-xs font-bold text-brand-800"><Sprout size={14} />Vegetarian mess intelligence</span>
          <h1 className="mt-4 text-4xl font-extrabold leading-tight text-brand-900 sm:text-5xl">Cook what students will actually eat.</h1>
          <p className="mt-4 max-w-xl text-lg text-slate-600">MessMind AI predicts attendance and dish-wise demand for every meal, turns it into cooking and purchase quantities, and shows exactly where food and money are being wasted.</p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/login" className="btn-primary px-6 py-3 text-base">Open the demo <ArrowRight size={18} /></Link>
            <a href="#how" className="btn-ghost px-6 py-3 text-base">How it works</a>
          </div>
          <p className="mt-4 flex items-center gap-2 text-xs text-slate-500"><ShieldCheck size={14} />The demo uses clearly labelled simulated data - not real university results.</p>
        </div>
        <div className="card animate-fadeUp p-6">
          <p className="text-xs font-bold uppercase tracking-wide text-slate-400">Lunch - recommended preparation</p>
          {[['Steamed Rice', 78, '150 kg'], ['Dal Tadka', 64, '96 kg'], ['Roti', 90, '68 kg'], ['Mixed Veg Curry', 42, '84 kg']].map(([n, w, k]) => (
            <div key={n} className="mt-4">
              <div className="flex justify-between text-sm font-semibold"><span>{n}</span><span className="text-brand-700">{k}</span></div>
              <div className="mt-1 h-2.5 rounded-full bg-brand-50"><div className="h-2.5 rounded-full bg-gradient-to-r from-brand-400 to-brand-700" style={{ width: `${w}%` }} /></div>
            </div>
          ))}
          <p className="mt-5 rounded-xl bg-brand-50 p-3 text-xs text-brand-800">Illustration of the planner output. Live numbers come from your own records.</p>
        </div>
      </section>
      <section className="mx-auto max-w-6xl px-5 pb-16">
        <h2 className="text-center text-3xl font-extrabold text-brand-900">Everything a mess manager needs</h2>
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(([I, t, d]) => (
            <div key={t} className="card p-5 transition hover:-translate-y-1"><div className="inline-flex rounded-xl bg-brand-50 p-2.5 text-brand-700"><I size={22} /></div><h3 className="mt-3 font-bold">{t}</h3><p className="mt-1 text-sm text-slate-600">{d}</p></div>
          ))}
        </div>
      </section>
      <section id="how" className="bg-brand-900 py-14 text-brand-50">
        <div className="mx-auto grid max-w-6xl gap-6 px-5 sm:grid-cols-4">
          {[['1', 'Record', 'Staff log attendance, prepared, served and leftover food after each meal.'], ['2', 'Learn', 'Models retrain on the records and are validated on unseen later dates.'], ['3', 'Plan', 'Tomorrow\'s menu becomes dish-wise quantities, ingredient needs and alerts.'], ['4', 'Improve', 'Reports show the savings and how forecasts compared with reality.']].map(([n, t, d]) => (
            <div key={n}><div className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-500 font-extrabold text-brand-900">{n}</div><h3 className="mt-3 font-bold">{t}</h3><p className="mt-1 text-sm text-brand-100">{d}</p></div>
          ))}
        </div>
      </section>
      <footer className="py-8 text-center text-xs text-slate-400">MessMind AI - University major project - Intelligent mess demand forecasting and waste reduction</footer>
    </div>
  )
}
