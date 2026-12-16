import { Link, useNavigate } from 'react-router-dom'
import { get, post } from '../api'
import { useAuth } from '../auth'
import { useState } from 'react'
import { Empty, ErrorBox, InvoiceBadge, Loading, PageHead, fmtDateTime, useBusy } from '../components/ui'
import { clientLabel, fmtDate, won } from '../format'
import type { Activity, Dashboard as D, Followup, Invoice, Quote, RecurringDue, Reminder } from '../types'
import { useLoad } from '../useLoad'

export default function Dashboard() {
  const { user } = useAuth()
  const nav = useNavigate()
  const { data, error, loading, reload } = useLoad(() => get<D>('/dashboard'))
  const { data: reminders, setData: setReminders, reload: reloadReminders } = useLoad(() => get<Reminder[]>('/dashboard/reminders'))
  const { data: activity, reload: reloadActivity } = useLoad(() => get<Activity[]>('/dashboard/activity'))
  const { data: followups, setData: setFollowups } = useLoad(() => get<Followup[]>('/dashboard/followups'))
  const { data: due, reload: reloadDue } = useLoad(() => get<RecurringDue[]>('/recurring/due'))
  const op = useBusy()
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const cut = <T,>(k: string, list: T[]) => (open[k] ? list : list.slice(0, 3))
  const More = ({ k, n }: { k: string; n: number }) => n > 3
    ? <div className="card-pad" style={{ paddingTop: 8, paddingBottom: 12 }}>
        <button className="btn btn-link small" onClick={() => setOpen((o) => ({ ...o, [k]: !o[k] }))}>{open[k] ? '접기' : `${n - 3}건 더 보기`}</button>
      </div>
    : null
  const [done, setDone] = useState<string | null>(null)
  const flash = (m: string) => { setDone(m); setTimeout(() => setDone(null), 4000) }

  const confirmClaim = (a: Activity) => op.run(async () => {
    await post(`/invoices/${a.invoice_id}/claims/${a.claim_id}/confirm`)
    flash(`${a.by}님 입금 ${a.message?.split(' · ')[0] ?? ''}을 기록했어요.`)
    reload(); reloadActivity(); reloadReminders()
  })
  const generate = () => op.run(async () => {
    const made = await post<Invoice[]>('/recurring/generate', { items: due!.map((d) => ({ recurring_id: d.recurring_id, period: d.period })) })
    flash(`정기 청구서 ${made.length}장을 만들었어요.`)
    reloadDue(); reload(); reloadReminders()
  })
  const markFollowed = async (f: Followup) => {
    try {
      const q = await post<Quote>(`/quotes/${f.quote.id}/followed-up`)
      setFollowups((list) => list && list.map((x) => (x.quote.id === q.id ? { ...x, quote: q } : x)))
    } catch { /* 기록 실패해도 연락은 막지 않는다 */ }
  }
  const extend = (f: Followup) => op.run(async () => {
    const q = await post<Quote>(`/quotes/${f.quote.id}/extend`, { days: 14 })
    setFollowups((list) => list && list.filter((x) => x.quote.id !== q.id))
    flash(`'${q.title}' 유효기간을 ${fmtDate(q.valid_until)}까지 늘렸어요.`)
  })

  /** 메일·복사를 눌렀다는 건 안내를 보냈다는 뜻: 기록해 두고 목록 아래로 내린다. */
  const markReminded = async (r: Reminder) => {
    try {
      const inv = await post<Invoice>(`/invoices/${r.invoice.id}/reminded`)
      setReminders((list) => list && list.map((x) => (x.invoice.id === inv.id ? { ...x, invoice: inv } : x)))
    } catch { /* 기록 실패해도 안내 자체는 막지 않는다 */ }
  }
  /** 청구서를 공유해 뒀으면 안내에 링크를 붙인다 — 고객이 계좌 복사·"입금했어요"를 바로 할 수 있게. */
  const bodyOf = (r: Reminder) => r.invoice.share_token ? `${r.body}\n\n청구서 보기·입금 알림: ${location.origin}/s/i/${r.invoice.share_token}` : r.body
  const copyReminder = async (r: Reminder) => {
    await navigator.clipboard.writeText(bodyOf(r))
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

      {done && <div className="notice-ok" style={{ marginBottom: 12 }}>{done}</div>}
      <ErrorBox msg={op.err} />

      {!!activity?.length && (
        <div className="card card-pad" style={{ marginBottom: 16 }}>
          <div className="section-title"><h2>고객 응답</h2><span className="muted small">최근 14일 · 공유 링크로 받은 승인·서명·수정 요청</span></div>
          <ul className="activity">
            {cut('act', activity).map((a, i) => (
              <li key={i}>
                <span className={`badge ${a.kind === 'change_requested' ? 'b-amber' : a.kind === 'payment_claimed' ? 'b-blue' : 'b-green'}`}>
                  {{ quote_accepted: '견적 승인', contract_signed: '계약 서명', change_requested: '수정 요청', payment_claimed: '입금 알림' }[a.kind]}
                </span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div><strong>{a.by}</strong>님{a.client.company ? `(${a.client.company})` : a.by !== a.client.name ? `(${a.client.name})` : ''}이 <Link to={a.kind === 'payment_claimed' ? `/invoices/${a.invoice_id}` : a.quote_id ? `/quotes/${a.quote_id}` : `/contracts/${a.contract_id}`}>{a.title}</Link>
                    {{ quote_accepted: '을 승인했어요', contract_signed: '에 서명했어요', change_requested: '의 수정을 요청했어요', payment_claimed: '을 입금했다고 알려왔어요' }[a.kind]}
                    <span className="muted small"> · {fmtDateTime(a.at)}</span></div>
                  {a.message && <div className="msg">{a.kind === 'payment_claimed' ? a.message : `“${a.message}”`}</div>}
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
                {a.kind === 'payment_claimed' && (a.claim_status === 'pending'
                  ? <>
                      <Link className="btn btn-ghost btn-sm" to={`/invoices/${a.invoice_id}`}>청구서 보기</Link>
                      <button className="btn btn-primary btn-sm" onClick={() => confirmClaim(a)} disabled={op.busy} title="통장에서 확인했다면 바로 입금으로 기록">확인하고 기록</button>
                    </>
                  : <span className="muted small">{{ confirmed: '입금 기록함', dismissed: '확인 안 됨으로 닫음', closed: '직접 기록한 입금으로 정리됨' }[a.claim_status ?? ''] ?? ''}</span>)}
              </li>
            ))}
          </ul>
          <More k="act" n={activity.length} />
        </div>
      )}

      {!!due?.length && (
        <div className="card card-pad row" style={{ marginBottom: 16 }}>
          <div style={{ flex: 1 }}>
            <h2 style={{ margin: 0 }}>이번 달 정기 청구서 <span className="badge b-blue" style={{ marginLeft: 6 }}>{due.length}</span></h2>
            <div className="muted small" style={{ marginTop: 4 }}>
              {due.slice(0, 4).map((d) => `${d.title} (${clientLabel(d.client)}) ${won(d.amount)}`).join(' · ')}{due.length > 4 && ` 외 ${due.length - 4}건`}
            </div>
          </div>
          <Link to="/invoices?view=recurring" className="btn btn-ghost btn-sm">설정 보기</Link>
          <button className="btn btn-primary btn-sm" onClick={generate} disabled={op.busy}>{due.length}장 만들기</button>
        </div>
      )}

      {!!reminders?.length && (
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="card-pad section-title" style={{ marginBottom: 0 }}>
            <h2>입금 안내 보낼 곳 <span className="badge b-red" style={{ marginLeft: 6 }}>{reminders.length}</span></h2>
            <span className="muted small">연체 · 기한 3일 이내 — 메일 앱에 내용을 채우거나, 카톡용 문구를 복사하세요</span>
          </div>
          {cut('rem', reminders).map((r) => (
            <div className="reminder" key={r.invoice.id}>
              <span className={`badge ${r.kind === 'overdue' ? 'b-red' : 'b-amber'}`}>
                {r.kind === 'overdue' ? `${r.days}일 연체` : r.kind === 'due_today' ? '오늘 기한' : `D-${r.days}`}
              </span>
              <Link to={`/invoices/${r.invoice.id}`}>{clientLabel(r.invoice.client)}</Link>
              <span className="muted small">{r.invoice.title}</span>
              <span className="spacer" />
              {r.invoice.reminded_at && <span className="muted small">마지막 안내 {fmtDateTime(r.invoice.reminded_at)}</span>}
              <strong>{won(r.invoice.balance)}</strong>
              {r.email ? (
                <a className="btn btn-ghost btn-sm" onClick={() => markReminded(r)}
                  href={`mailto:${encodeURIComponent(r.email)}?subject=${encodeURIComponent(r.subject)}&body=${encodeURIComponent(bodyOf(r))}`}>
                  메일 보내기
                </a>
              ) : (
                <button className="btn btn-ghost btn-sm" disabled title="거래처에 이메일이 없어요">메일 보내기</button>
              )}
              <button className="btn btn-ghost btn-sm" onClick={() => copyReminder(r)}>문구 복사</button>
            </div>
          ))}
          <More k="rem" n={reminders.length} />
        </div>
      )}

      {!!followups?.length && (
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="card-pad section-title" style={{ marginBottom: 0 }}>
            <h2>답 기다리는 견적 <span className="badge b-amber" style={{ marginLeft: 6 }}>{followups.length}</span></h2>
            <span className="muted small">보낸 지 7일 넘게 답이 없거나 유효기간이 3일 안으로 남은 견적</span>
          </div>
          {cut('fol', followups).map((f) => (
            <div className="reminder" key={f.quote.id}>
              <span className={`badge ${f.kind === 'expired' ? 'b-red' : f.kind === 'expiring' ? 'b-amber' : 'b-blue'}`}>
                {f.kind === 'no_reply' ? `${f.days}일째 답 없음` : f.kind === 'expiring' ? (f.days === 0 ? '오늘 만료' : `만료 D-${f.days}`) : `만료 ${f.days}일 지남`}
              </span>
              <Link to={`/quotes/${f.quote.id}`}>{clientLabel(f.quote.client)}</Link>
              <span className="muted small">{f.quote.title}</span>
              <span className="spacer" />
              {f.quote.followed_up_at && <span className="muted small">마지막 연락 {fmtDateTime(f.quote.followed_up_at)}</span>}
              <strong>{won(f.quote.total)}</strong>
              {f.kind !== 'no_reply' && <button className="btn btn-ghost btn-sm" onClick={() => extend(f)} disabled={op.busy}>14일 연장</button>}
              {f.email
                ? <a className="btn btn-ghost btn-sm" onClick={() => markFollowed(f)}
                    href={`mailto:${encodeURIComponent(f.email)}?subject=${encodeURIComponent(f.subject)}&body=${encodeURIComponent(f.body)}`}>메일 보내기</a>
                : <button className="btn btn-ghost btn-sm" disabled title="거래처에 이메일이 없어요">메일 보내기</button>}
              <button className="btn btn-ghost btn-sm" onClick={async () => { await navigator.clipboard.writeText(f.body); markFollowed(f) }}>문구 복사</button>
            </div>
          ))}
          <More k="fol" n={followups.length} />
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
