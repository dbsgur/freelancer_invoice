import { Link, useNavigate, useParams } from 'react-router-dom'
import { get } from '../api'
import { ContractBadge, Empty, ErrorBox, InvoiceBadge, Loading, PageHead, Progress, QuoteBadge } from '../components/ui'
import { fmtDate, won } from '../format'
import type { ClientSummary } from '../types'
import { useLoad } from '../useLoad'

export default function ClientDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const { data: s, error, loading } = useLoad(() => get<ClientSummary>(`/clients/${id}/summary`), [id])
  if (loading && !s) return <Loading />
  if (!s) return <ErrorBox msg={error} />
  const c = s.client

  return (
    <>
      <PageHead title={c.company || c.name} desc={[c.company && `담당 ${c.name}`, c.business_number && `사업자 ${c.business_number}`, c.email, c.phone].filter(Boolean).join(' · ')}>
        <Link to="/clients" className="btn btn-ghost">← 거래처 목록</Link>
        <Link to={`/quotes/new?client=${c.id}`} className="btn btn-primary">+ 이 거래처 견적서</Link>
      </PageHead>
      {c.memo && <div className="notice" style={{ marginBottom: 16 }}>{c.memo}</div>}

      <div className="stats">
        <div className="card stat"><div className="stat-label">누적 청구</div><div className="stat-value">{won(s.invoiced)}</div><div className="stat-sub">청구서 {s.invoices.length}건</div></div>
        <div className="card stat"><div className="stat-label">받은 금액</div><div className="stat-value">{won(s.received)}</div><div style={{ marginTop: 8 }}><Progress value={s.received} max={s.invoiced} /></div></div>
        <div className={`card stat ${s.outstanding ? 'primary' : ''}`}><div className="stat-label">받을 금액</div><div className="stat-value">{won(s.outstanding)}</div></div>
        <div className="card stat"><div className="stat-label">평균 입금 소요</div><div className="stat-value">{s.avg_days_to_pay == null ? '—' : `${s.avg_days_to_pay}일`}</div><div className="stat-sub">발행일 → 완납일{s.avg_days_late != null && <> · 기한 {s.avg_days_late > 0 ? <strong style={{ color: 'var(--red)' }}>{s.avg_days_late}일 늦게</strong> : s.avg_days_late < 0 ? `${-s.avg_days_late}일 일찍` : '당일'}</>}</div></div>
      </div>

      <div className="card">
        <div className="card-pad"><h2>청구서</h2></div>
        {s.invoices.length === 0 ? <Empty title="청구서가 없어요" desc="견적서에서 청구서를 만들 수 있어요." /> : (
          <table><thead><tr><th>번호</th><th>제목</th><th>지급 기한</th><th>상태</th><th className="num">청구액</th><th className="num">남은 금액</th></tr></thead>
            <tbody>{s.invoices.map((i) => (
              <tr key={i.id} className="clickable" onClick={() => nav(`/invoices/${i.id}`)}>
                <td className="mono">{i.number}</td><td>{i.title}</td><td>{fmtDate(i.due_date)}</td><td><InvoiceBadge s={i.status} /></td>
                <td className="num">{won(i.amount)}</td><td className="num"><strong>{won(i.balance)}</strong></td>
              </tr>))}</tbody></table>
        )}
      </div>

      <div className="grid-2" style={{ marginTop: 16 }}>
        <div className="card">
          <div className="card-pad"><h2>견적서</h2></div>
          {s.quotes.length === 0 ? <div className="card-pad muted" style={{ paddingTop: 0 }}>없음</div> : (
            <table><tbody>{s.quotes.map((q) => (
              <tr key={q.id} className="clickable" onClick={() => nav(`/quotes/${q.id}`)}>
                <td><div>{q.title}</div><div className="muted small">{q.number} · {fmtDate(q.issue_date)}</div></td>
                <td><QuoteBadge s={q.status} /></td><td className="num">{won(q.total)}</td>
              </tr>))}</tbody></table>
          )}
        </div>
        <div className="card">
          <div className="card-pad"><h2>계약서</h2></div>
          {s.contracts.length === 0 ? <div className="card-pad muted" style={{ paddingTop: 0 }}>없음</div> : (
            <table><tbody>{s.contracts.map((ct) => (
              <tr key={ct.id} className="clickable" onClick={() => nav(`/contracts/${ct.id}`)}>
                <td>{ct.title}</td><td><ContractBadge s={ct.status} /></td><td className="num">{won(ct.amount)}</td>
              </tr>))}</tbody></table>
          )}
        </div>
      </div>
    </>
  )
}
