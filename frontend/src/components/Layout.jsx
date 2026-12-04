import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { BarChart3, BrainCircuit, Calculator, ClipboardList, FileText, LogOut, Menu as MenuIcon, MessageSquareHeart, Package, Salad, ShieldCheck, Trash2, X } from 'lucide-react'
import { useAuth } from '../auth.jsx'
import { Badge, Logo } from './ui.jsx'

const ALL = ['admin', 'manager', 'staff', 'student']
const STAFF_UP = ['admin', 'manager', 'staff']
const MGR = ['admin', 'manager']
const NAV = [
  ['/app/dashboard', 'Dashboard', BarChart3, STAFF_UP],
  ['/app/menu', 'Menu', Salad, ALL],
  ['/app/planner', 'Planner & Calculator', Calculator, STAFF_UP],
  ['/app/forecast', 'Forecast & Models', BrainCircuit, MGR],
  ['/app/waste', 'Food Waste', Trash2, STAFF_UP],
  ['/app/inventory', 'Inventory & Cost', Package, STAFF_UP],
  ['/app/feedback', 'Feedback', MessageSquareHeart, ALL],
  ['/app/reports', 'Reports', FileText, MGR],
  ['/app/admin', 'Admin', ShieldCheck, ['admin']],
]
const ROLE_TONE = { admin: 'red', manager: 'green', staff: 'blue', student: 'amber' }

export default function Layout() {
  const { user, logout } = useAuth()
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const items = NAV.filter(([, , , roles]) => roles.includes(user.role))

  const side = (
    <div className="flex h-full flex-col bg-brand-900 text-brand-50">
      <div className="px-5 py-5"><Logo light /></div>
      <nav className="flex-1 space-y-1 overflow-y-auto px-3">
        {items.map(([to, label, Icon]) => (
          <NavLink key={to} to={to} onClick={() => setOpen(false)}
            className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold transition ${isActive ? 'bg-white text-brand-900 shadow' : 'text-brand-100 hover:bg-white/10'}`}>
            <Icon size={18} />{label}
          </NavLink>
        ))}
      </nav>
      <div className="m-3 rounded-2xl bg-white/10 p-3">
        <p className="truncate text-sm font-bold">{user.full_name}</p>
        <div className="mt-1 flex items-center justify-between">
          <Badge tone={ROLE_TONE[user.role]}>{user.role}</Badge>
          <button onClick={() => { logout(); nav('/login') }} className="flex items-center gap-1 text-xs font-semibold text-brand-100 hover:text-white"><LogOut size={14} />Sign out</button>
        </div>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen lg:pl-64">
      <aside className="fixed inset-y-0 left-0 hidden w-64 lg:block">{side}</aside>
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-brand-100 bg-cream-50/90 px-4 py-3 backdrop-blur lg:hidden">
        <Logo size={30} />
        <button onClick={() => setOpen(true)} aria-label="Open menu" className="rounded-lg p-2 hover:bg-brand-50"><MenuIcon /></button>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72 animate-fadeUp">{side}
            <button onClick={() => setOpen(false)} className="absolute right-3 top-4 text-white" aria-label="Close menu"><X /></button>
          </div>
        </div>
      )}
      <main className="mx-auto max-w-7xl space-y-6 p-4 sm:p-6 lg:p-8"><Outlet /></main>
    </div>
  )
}
