import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { get } from '../api'
import { useAuth } from '../auth'
import type { Client, Plan } from '../types'
import { useLoad } from '../useLoad'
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
          <span className="brand-name">Lancer Note</span>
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
          {user?.plan === 'free' && <Usage />}
          <button onClick={logout}>로그아웃</button>
        </div>
      </aside>
      <main className="main">
        <Outlet />
      </main>
    </div>
  )
}

/** 무료 한도를 막히기 전에 보여준다: 거래처 2/3 — 1곳 남으면 금색 업그레이드 링크. */
function Usage() {
  const { pathname } = useLocation()
  const { data: clients } = useLoad(() => get<Client[]>('/clients'), [pathname])
  const { data: plans } = useLoad(() => get<Plan[]>('/billing/plans'))
  const limit = plans?.find((p) => p.id === 'free')?.client_limit
  if (!clients || !limit) return null
  const used = clients.length
  const left = limit - used
  return (
    <div className="usage">
      무료 · 거래처 {used}/{limit}
      <div className="bar"><span className={left <= 1 ? 'full' : ''} style={{ width: `${Math.min(used / limit, 1) * 100}%` }} /></div>
      {left <= 1 && <div style={{ marginTop: 6 }}>{left <= 0 ? '한도에 닿았어요' : '1곳 남았어요'} · <Link to="/settings">프로로 무제한 →</Link></div>}
    </div>
  )
}
