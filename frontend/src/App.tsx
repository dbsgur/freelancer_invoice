import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './auth'
import Layout from './components/Layout'
import { Loading } from './components/ui'
import AuthPage, { ForgotPasswordPage, ResetPasswordPage } from './pages/AuthPage'
import ClientDetail from './pages/ClientDetail'
import { PublicContractPage, PublicInvoicePage, PublicQuotePage } from './pages/PublicDoc'
import Clients from './pages/Clients'
import ContractDetail from './pages/ContractDetail'
import Contracts from './pages/Contracts'
import Dashboard from './pages/Dashboard'
import InvoiceDetail from './pages/InvoiceDetail'
import Invoices from './pages/Invoices'
import QuoteDetail from './pages/QuoteDetail'
import QuoteEdit from './pages/QuoteEdit'
import Quotes from './pages/Quotes'
import Settings from './pages/Settings'

export default function App() {
  const { user, loading } = useAuth()
  const { pathname } = useLocation()

  // 고객 공유 링크는 로그인과 무관하게 연다
  if (pathname.startsWith('/s/')) {
    return (
      <Routes>
        <Route path="/s/q/:token" element={<PublicQuotePage />} />
        <Route path="/s/c/:token" element={<PublicContractPage />} />
        <Route path="/s/i/:token" element={<PublicInvoicePage />} />
      </Routes>
    )
  }
  // 비밀번호 재설정 링크도 로그인 상태와 상관없이 연다
  if (pathname === '/reset-password') return <ResetPasswordPage />
  if (loading) return <Loading />

  if (!user) {
    return (
      <Routes>
        <Route path="/signup" element={<AuthPage mode="signup" />} />
        <Route path="/forgot" element={<ForgotPasswordPage />} />
        <Route path="*" element={<AuthPage mode="login" />} />
      </Routes>
    )
  }

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="clients" element={<Clients />} />
        <Route path="clients/:id" element={<ClientDetail />} />
        <Route path="quotes" element={<Quotes />} />
        <Route path="quotes/new" element={<QuoteEdit />} />
        <Route path="quotes/:id" element={<QuoteDetail />} />
        <Route path="quotes/:id/edit" element={<QuoteEdit />} />
        <Route path="contracts" element={<Contracts />} />
        <Route path="contracts/:id" element={<ContractDetail />} />
        <Route path="invoices" element={<Invoices />} />
        <Route path="invoices/:id" element={<InvoiceDetail />} />
        <Route path="settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
