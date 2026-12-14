import { Link, useNavigate } from 'react-router-dom'
import { get } from '../api'
import { useAuth } from '../auth'
import { Empty, ErrorBox, InvoiceBadge, Loading, PageHead } from '../components/ui'
import { clientLabel, fmtDate, won } from '../format'
import type { Dashboard as D } from '../types'
import { useLoad } from '../useLoad'

export default function Dashboard() {
  const { user } = useAuth()
  const nav = useNavigate()
  const { data, error, loading } = useLoad(() => get<D>('/dashboard'))

  if (loading && !data) return <Loading />
  if (!data) return <ErrorBox msg={error} />

  const max = Math.max(...data.monthly.map((m) => m.received), 1)

  return (
    <>
      <PageHead title={`안녕하세요, ${user?.name}님`} desc="받을 돈과 들어온 돈을 한눈에 확인하세요.">
        <Link to="/quotes/new" className="btn btn-primary">+ 새 견적서</Link>
      </PageHead>

      <div className="stats">
        <div className="card stat primary">
          <div className="stat-label">받을 금액 (미수금)</div>
          <div className="stat-value">{won(data.outstanding)}</div>
          <div className="stat-sub">입금 완료 전 청구서 합계</div>
        </div>
        <div className={`card stat ${data.overdue_count ? 'alert' : ''}`}>
          <div className="stat-label">연체</div>
          <div className="stat-value">{won(data.overdue_amount)}</div>
          <div className="stat-sub">{data.overdue_count}건 · 지급 기한 지남</div>
        </div>
        <div className="card stat">
          <div className="stat-label">이번 달 입금</div>
          <div className="stat-value">{won(data.received_this_month)}</div>
          <div className="stat-sub">{data.monthly.at(-1)?.month}</div>
        </div>
        <div className="card stat">
          <div className="stat-label">진행 중 견적</div>
          <div className="stat-value">{data.open_quotes}건</div>
          <div className="stat-sub">{won(data.open_quotes_amount)}</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-pad section-title" style={{ marginBottom: 0 }}>
            <h2>입금 예정</h2>
            <Link to="/invoices" className="small">전체 보기</Link>
          </div>
          {data.upcoming.length === 0 ? (
            <Empty title="받을 돈이 없어요" desc="청구서를 만들면 지급 기한 순으로 여기에 표시됩니다." />
          ) : (
            <table>
              <thead><tr><th>거래처</th><th>지급 기한</th><th>상태</th><th className="num">남은 금액</th></tr></thead>
              <tbody>
                {data.upcoming.map((i) => (
                  <tr key={i.id} className="clickable" onClick={() => nav(`/invoices/${i.id}`)}>
                    <td><div>{clientLabel(i.client)}</div><div className="muted small">{i.title}</div></td>
                    <td>{fmtDate(i.due_date)}</td>
                    <td><InvoiceBadge s={i.status} /></td>
                    <td className="num"><strong>{won(i.balance)}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card card-pad">
          <div className="section-title"><h2>월별 입금</h2><span className="muted small">최근 6개월</span></div>
          <div className="bars">
            {data.monthly.map((m, idx) => (
              <div className="bar-col" key={m.month}>
                <span className="bar-val">{m.received ? `${Math.round(m.received / 10000).toLocaleString()}만` : ''}</span>
                <div
                  className={`bar ${idx === data.monthly.length - 1 ? 'current' : ''}`}
                  style={{ height: `${(m.received / max) * 100}%` }}
                  title={won(m.received)}
                />
                <span className="bar-label">{Number(m.month.slice(5))}월</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  )
}
