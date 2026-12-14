import { Link, useNavigate } from 'react-router-dom'
import { get, post } from '../api'
import { useAuth } from '../auth'
import { Empty, ErrorBox, InvoiceBadge, Loading, PageHead, fmtDateTime } from '../components/ui'
import { clientLabel, fmtDate, won } from '../format'
import type { Activity, Dashboard as D, Invoice, Reminder } from '../types'
import { useLoad } from '../useLoad'

export default function Dashboard() {
  const { user } = useAuth()
  const nav = useNavigate()
  const { data, error, loading } = useLoad(() => get<D>('/dashboard'))
  const { data: reminders, setData: setReminders } = useLoad(() => get<Reminder[]>('/dashboard/reminders'))
  const { data: activity } = useLoad(() => get<Activity[]>('/dashboard/activity'))

  /** 메일·복사를 눌렀다는 건 안내를 보냈다는 뜻: 기록해 두고 목록 아래로 내린다. */
  const markReminded = async (r: Reminder) => {
    try {
      const inv = await post<Invoice>(`/invoices/${r.invoice.id}/reminded`)
      setReminders((list) => list && list.map((x) => (x.invoice.id === inv.id ? { ...x, invoice: inv } : x)))
    } catch { /* 기록 실패해도 안내 자체는 막지 않는다 */ }
  }
  const copyReminder = async (r: Reminder) => {
    await navigator.clipboard.writeText(r.body)
    markReminded(r)
  }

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

      {!!reminders?.length && (
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="card-pad section-title" style={{ marginBottom: 0 }}>
            <h2>입금 안내 보낼 곳 <span className="badge b-red" style={{ marginLeft: 6 }}>{reminders.length}</span></h2>
            <span className="muted small">연체 · 기한 3일 이내 — 메일 앱에 내용을 채우거나, 카톡용 문구를 복사하세요</span>
          </div>
          {reminders.map((r) => (
            <div className="reminder" key={r.invoice.id}>
              <span className={`badge ${r.kind === 'overdue' ? 'b-red' : 'b-gold'}`}>
                {r.kind === 'overdue' ? `${r.days}일 연체` : r.kind === 'due_today' ? '오늘 기한' : `D-${r.days}`}
              </span>
              <Link to={`/invoices/${r.invoice.id}`}>{clientLabel(r.invoice.client)}</Link>
              <span className="muted small">{r.invoice.title}</span>
              <span className="spacer" />
              {r.invoice.reminded_at && <span className="muted small">마지막 안내 {fmtDateTime(r.invoice.reminded_at)}</span>}
              <strong>{won(r.invoice.balance)}</strong>
              {r.email ? (
                <a className="btn btn-ghost btn-sm" onClick={() => markReminded(r)}
                  href={`mailto:${encodeURIComponent(r.email)}?subject=${encodeURIComponent(r.subject)}&body=${encodeURIComponent(r.body)}`}>
                  메일 보내기
                </a>
              ) : (
                <button className="btn btn-ghost btn-sm" disabled title="거래처에 이메일이 없어요">메일 보내기</button>
              )}
              <button className="btn btn-ghost btn-sm" onClick={() => copyReminder(r)}>문구 복사</button>
            </div>
          ))}
        </div>
      )}

      {!!activity?.length && (
        <div className="card card-pad" style={{ marginBottom: 16 }}>
          <div className="section-title"><h2>고객 응답</h2><span className="muted small">최근 14일 · 공유 링크로 받은 승인·서명·수정 요청</span></div>
          <ul className="activity">
            {activity.map((a, i) => (
              <li key={i}>
                <span className={`badge ${a.kind === 'change_requested' ? 'b-gold' : 'b-green'}`}>
                  {a.kind === 'quote_accepted' ? '견적 승인' : a.kind === 'contract_signed' ? '계약 서명' : '수정 요청'}
                </span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div><strong>{a.by}</strong>님{a.client.company ? `(${a.client.company})` : a.by !== a.client.name ? `(${a.client.name})` : ''}이 <Link to={a.quote_id ? `/quotes/${a.quote_id}` : `/contracts/${a.contract_id}`}>{a.title}</Link>
                    {a.kind === 'quote_accepted' ? '을 승인했어요' : a.kind === 'contract_signed' ? '에 서명했어요' : '의 수정을 요청했어요'}
                    <span className="muted small"> · {fmtDateTime(a.at)}</span></div>
                  {a.message && <div className="msg">“{a.message}”</div>}
                </div>
                {a.kind === 'quote_accepted' && (a.contract_id || a.invoice_id
                  ? <>
                      {a.contract_id && <Link className="btn btn-ghost btn-sm" to={`/contracts/${a.contract_id}`}>계약서 보기</Link>}
                      {a.invoice_id ? <Link className="btn btn-ghost btn-sm" to={`/invoices/${a.invoice_id}`}>청구서 보기</Link>
                        : <Link className="btn btn-primary btn-sm" to={`/quotes/${a.quote_id}`}>청구서 만들기</Link>}
                    </>
                  : <Link className="btn btn-primary btn-sm" to={`/quotes/${a.quote_id}`}>계약서·청구서 만들기</Link>)}
                {a.kind === 'contract_signed' && (a.invoice_id
                  ? <Link className="btn btn-ghost btn-sm" to={`/invoices/${a.invoice_id}`}>청구서 보기</Link>
                  : a.quote_id ? <Link className="btn btn-primary btn-sm" to={`/quotes/${a.quote_id}`}>청구서 만들기</Link>
                  : <Link className="btn btn-ghost btn-sm" to={`/contracts/${a.contract_id}`}>계약서 보기</Link>)}
                {a.kind === 'change_requested' && <Link className="btn btn-primary btn-sm" to={`/quotes/${a.quote_id}/edit`}>견적서 고치기</Link>}
              </li>
            ))}
          </ul>
        </div>
      )}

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
