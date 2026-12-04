import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth.jsx'
import { Loading } from './components/ui.jsx'
import Layout from './components/Layout.jsx'
import Landing from './pages/Landing.jsx'
import Login from './pages/Login.jsx'
import Dashboard from './pages/Dashboard.jsx'
import MenuPage from './pages/Menu.jsx'
import Planner from './pages/Planner.jsx'
import Forecast from './pages/Forecast.jsx'
import Waste from './pages/Waste.jsx'
import Inventory from './pages/Inventory.jsx'
import Feedback from './pages/Feedback.jsx'
import Reports from './pages/Reports.jsx'
import Admin from './pages/Admin.jsx'

const STAFF_UP = ['admin', 'manager', 'staff']
const MGR = ['admin', 'manager']

function Guard({ roles, children }) {
  const { user, ready } = useAuth()
  if (!ready) return <Loading />
  if (!user) return <Navigate to="/login" replace />
  if (roles && !roles.includes(user.role)) return <Navigate to="/app" replace />
  return children
}

function Home() {
  const { user } = useAuth()
  return <Navigate to={user.role === 'student' ? '/app/menu' : '/app/dashboard'} replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/app" element={<Guard><Layout /></Guard>}>
        <Route index element={<Home />} />
        <Route path="dashboard" element={<Guard roles={STAFF_UP}><Dashboard /></Guard>} />
        <Route path="menu" element={<MenuPage />} />
        <Route path="planner" element={<Guard roles={STAFF_UP}><Planner /></Guard>} />
        <Route path="forecast" element={<Guard roles={MGR}><Forecast /></Guard>} />
        <Route path="waste" element={<Guard roles={STAFF_UP}><Waste /></Guard>} />
        <Route path="inventory" element={<Guard roles={STAFF_UP}><Inventory /></Guard>} />
        <Route path="feedback" element={<Feedback />} />
        <Route path="reports" element={<Guard roles={MGR}><Reports /></Guard>} />
        <Route path="admin" element={<Guard roles={['admin']}><Admin /></Guard>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
