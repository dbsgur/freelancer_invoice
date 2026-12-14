import { NavLink, Outlet } from 'react-router-dom'
import { useAuth } from '../auth'
import { IconContract, IconHome, IconQuote, IconSettings, IconUsers, IconWallet } from './Icons'

const NAV = [
  { to: '/', label: '대시보드', icon: IconHome, end: true },
  { to: '/clients', label: '거래처', icon: IconUsers },
  { to: '/quotes', label: '견적서', icon: IconQuote },
  { to: '/contracts', label: '계약서', icon: IconContract },
  { to: '/invoices', label: '청구·입금', icon: IconWallet },
  { to: '/settings', label: '설정·요금제', icon: IconSettings },
]

export default function Layout() {
  const { user, logout } = useAuth()
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark" />
          랜서노트
        </div>
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
            <Icon />
            {label}
          </NavLink>
        ))}
        <div className="sidebar-foot">
          <div className="row">
            <span className="who">{user?.name}</span>
            {user?.plan === 'pro' && <span className="pro-chip">PRO</span>}
          </div>
          <div className="muted small">{user?.email}</div>
          <button onClick={logout}>로그아웃</button>
        </div>
      </aside>
      <main className="main">
        <Outlet />
      </main>
    </div>
  )
}
