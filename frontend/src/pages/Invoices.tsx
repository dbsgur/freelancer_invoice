import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { del, download, get, post, put } from '../api'
import RecurringModal, { titleFor } from '../components/RecurringModal'
import { useAuth } from '../auth'
import { Empty, ErrorBox, InvoiceBadge, ListFilter, Loading, Modal, PageHead, Progress, matches, useBusy } from '../components/ui'
import { addDaysISO, clientLabel, fmtDate, todayISO, won } from '../format'
import type { Client, Invoice, InvoiceStatus, Recurring, TaxMode } from '../types'
import { useLoad } from '../useLoad'

type FilterKey = 'all' | InvoiceStatus | 'open' | 'no_tax_invoice' | 'tax_amend'
const FILTERS: { key: FilterKey; label: string; test: (i: Invoice) => boolean; hideEmpty?: boolean }[] = [
  { key: 'open', label: '받을 돈', test: (i) => i.status !== 'paid' && i.status !== 'cancelled' },
  { key: 'overdue', label: '연체', test: (i) => i.status === 'overdue' },
  { key: 'paid', label: '입금 완료', test: (i) => i.status === 'paid' },
  { key: 'no_tax_invoice', label: '세금계산서 미발행', test: (i) => i.tax_mode === 'vat' && !i.tax_invoice_issued_on && i.status !== 'cancelled', hideEmpty: true },
  { key: 'tax_amend', label: '수정세금계산서 필요', test: (i) => i.needs_tax_amend, hideEmpty: true },
  { key: 'cancelled', label: '취소', test: (i) => i.status === 'cancelled', hideEmpty: true },
  { key: 'all', label: '전체', test: () => true },
]

export default function Invoices() {
  const nav = useNavigate()
  const { data, error, loading } = useLoad(() => get<Invoice[]>('/invoices'))
  const [filter, setFilter] = useState<FilterKey>('open')
  const [q, setQ] = useState('')
  const [params, setParams] = useSearchParams()
  const showRecurring = params.get('view') === 'recurring'
  const { data: rules, reload: reloadRules } = useLoad(() => get<Recurring[]>('/recurring'))
  const [open, setOpen] = useState(false)
  const { user } = useAuth()
  const csv = useBusy()
  const year = Number(todayISO().slice(0, 4))
  const [report, setReport] = useState(`income-${year}`)
  const reports = [year, year - 1].flatMap((y) => [
    { id: `income-${y}`, label: `${y}년 입금 내역 (종합소득세)`, url: `/reports/income.csv?year=${y}`, file: `${y}_입금내역.csv` },
    { id: `vat2-${y}`, label: `${y}년 2기 부가세 (7~12월)`, url: `/reports/vat.csv?year=${y}&half=2`, file: `${y}_2기_부가세.csv` },
    { id: `vat1-${y}`, label: `${y}년 1기 부가세 (1~6월)`, url: `/reports/vat.csv?year=${y}&half=1`, file: `${y}_1기_부가세.csv` },
  ])

  const untagged = (data ?? []).filter((i) => !i.tax_mode)
  const all = data ?? []
  const rows = all.filter((i) => FILTERS.find((f) => f.key === filter)!.test(i) && matches(q, i.number, i.title, i.client.name, i.client.company))
  const chips = FILTERS.filter((f) => !f.hideEmpty || f.key === filter || all.some(f.test))
    .map((f) => ({ key: f.key, label: f.label, count: all.filter(f.test).length }))

  return (
    <>
      <PageHead title="청구·입금" desc="청구서별로 입금을 기록하면 미수금과 연체가 자동으로 정리됩니다.">
        {user?.plan === 'pro' ? (
          <div className="row" style={{ gap: 6 }} title="엑셀에서 바로 열려요 · 입금 내역은 입금일, 부가세는 발행일 기준">
            <select className="input" style={{ width: 240, height: 38 }} value={report} disabled={csv.busy} aria-label="세금 자료"
              onChange={(e) => setReport(e.target.value)}>
              {reports.map((r) => <option key={r.id} value={r.id}>{r.label}</option>)}
            </select>
            <button className="btn btn-ghost" disabled={csv.busy}
              onClick={() => { const r = reports.find((x) => x.id === report)!; csv.run(() => download(r.url, r.file)) }}>
              {csv.busy ? '만드는 중…' : 'CSV 받기'}
            </button>
          </div>
        ) : (
          <Link to="/settings" className="btn btn-ghost" title="프로 플랜 기능">
            종합소득세 자료 <span className="pro-chip">PRO</span>
          </Link>
        )}
        <button className="btn btn-primary" onClick={() => setOpen(true)}>+ 청구서</button>
      </PageHead>
      <ErrorBox msg={csv.err} />
      {user?.plan === 'pro' && untagged.length > 0 && (
        <div className="notice" style={{ marginBottom: 14 }}>
          세금 방식이 지정되지 않은 청구서가 {untagged.length}건 있어요. CSV에서 공급가액·원천징수 칸이 비게 됩니다 —{' '}
          {untagged.slice(0, 5).map((i, k) => <span key={i.id}>{k > 0 && ', '}<Link to={`/invoices/${i.id}`}>{i.number}</Link></span>)}
          {untagged.length > 5 && ` 외 ${untagged.length - 5}건`}
        </div>
      )}
      {!!rules?.length && (
        <div className="card recurring-strip">
          <strong>정기 청구 {rules.filter((r) => !r.paused).length}건</strong>
          <span className="muted small">{rules.filter((r) => !r.paused).map((r) => `${clientLabel(r.client)} 매달 ${won(r.amount)}`).slice(0, 3).join(' · ')}</span>
          <span className="spacer" />
          <button className="btn btn-ghost btn-sm" onClick={() => setParams(showRecurring ? {} : { view: 'recurring' })}>{showRecurring ? '닫기' : '관리'}</button>
        </div>
      )}
      {showRecurring && rules && <RecurringPanel rules={rules} isPro={user?.plan === 'pro'} onChange={reloadRules} />}
      <ListFilter q={q} onQ={setQ} chips={chips} value={filter} onChange={setFilter} placeholder="번호·제목·거래처 검색" />
      <ErrorBox msg={error} />
      <div className="card">
        {loading && !data ? <Loading /> : !rows.length ? (
          <Empty title="해당하는 청구서가 없어요" desc="견적서에서 '청구서 만들기'를 누르거나 직접 청구서를 추가하세요." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>번호</th><th>거래처 · 제목</th><th>지급 기한</th><th>상태</th><th>입금 진행</th><th className="num">청구액</th><th className="num">남은 금액</th></tr></thead>
              <tbody>
                {rows.map((i) => (
                  <tr key={i.id} className="clickable" onClick={() => nav(`/invoices/${i.id}`)}>
                    <td className="mono">{i.number}</td>
                    <td><div><strong>{clientLabel(i.client)}</strong></div><div className="muted small">{i.title}{i.recurring_id && ` · 정기 ${i.period ?? ''}`}{i.tax_mode === 'withholding' ? ' · 원천징수' : i.tax_mode === 'none' ? ' · 세금 없음' : !i.tax_mode ? ' · 세금 방식 미지정' : ''}</div></td>
                    <td>{fmtDate(i.due_date)}</td>
                    <td><InvoiceBadge s={i.status} />{i.pending_claim && <div className="attn-mark">입금 알림 · 확인 필요</div>}
                      {i.needs_tax_amend && <div className="attn-mark">수정세금계산서 필요</div>}</td>
                    <td>{i.status === 'cancelled' ? <span className="muted small">—</span> : <Progress value={i.paid_amount} max={i.amount} />}</td>
                    <td className="num">{won(i.amount)}</td>
                    <td className="num"><strong>{won(i.balance)}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {open && <NewInvoice onClose={() => setOpen(false)} onCreated={(i) => nav(`/invoices/${i.id}`)} />}
    </>
  )
}

function NewInvoice({ onClose, onCreated }: { onClose: () => void; onCreated: (i: Invoice) => void }) {
  const { data: clients } = useLoad(() => get<Client[]>('/clients'))
  const [clientId, setClientId] = useState<number | ''>('')
  const [title, setTitle] = useState('')
  const [amount, setAmount] = useState(0)
  const [issue, setIssue] = useState(todayISO())
  const [due, setDue] = useState(addDaysISO(todayISO(), 14))
  const [taxMode, setTaxMode] = useState<TaxMode>('vat')
  const { busy, err, run } = useBusy()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    run(async () => onCreated(await post<Invoice>('/invoices', {
      client_id: clientId || clients?.[0]?.id, title, amount, issue_date: issue, due_date: due, tax_mode: taxMode,
    })))
  }

  return (
    <Modal title="새 청구서" onClose={onClose}>
      <form onSubmit={submit} style={{ display: 'grid', gap: 14 }}>
        <ErrorBox msg={err} />
        {clients && !clients.length && <div className="notice">먼저 거래처를 등록하세요.</div>}
        <div className="field"><label>거래처</label>
          <select className="input" value={clientId} onChange={(e) => setClientId(Number(e.target.value))}>
            {clients?.map((c) => <option key={c.id} value={c.id}>{clientLabel(c)}</option>)}
          </select>
        </div>
        <div className="field"><label>제목</label><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="예: 착수금 (50%)" required /></div>
        <div className="form-grid">
          <div className="field"><label>세금 방식</label>
            <select className="input" value={taxMode} onChange={(e) => setTaxMode(e.target.value as TaxMode)}>
              <option value="vat">부가세 10% 포함</option>
              <option value="withholding">원천징수 3.3% 뗀 금액</option>
              <option value="none">세금 없음</option>
            </select>
          </div>
          <div className="field"><label>{taxMode === 'withholding' ? '실제 받을 금액 (원)' : taxMode === 'vat' ? '청구 금액 (원, 부가세 포함)' : '청구 금액 (원)'}</label>
            <input className="input" type="number" min={1} value={amount} onChange={(e) => setAmount(Number(e.target.value))} required /></div>
        </div>
        <p className="muted small" style={{ margin: 0 }}>세금 방식은 종합소득세 CSV에서 공급가액·부가세·원천징수세액을 나눠 적는 데 쓰여요.</p>
        <div className="form-grid">
          <div className="field"><label>발행일</label><input type="date" className="input" value={issue} onChange={(e) => setIssue(e.target.value)} /></div>
          <div className="field"><label>지급 기한</label><input type="date" className="input" min={issue} value={due} onChange={(e) => setDue(e.target.value)} /></div>
        </div>
        <div className="modal-actions">
          <button type="button" className="btn btn-ghost" onClick={onClose}>취소</button>
          <button className="btn btn-primary" disabled={!clients?.length || busy}>만들기</button>
        </div>
      </form>
    </Modal>
  )
}

function RecurringPanel({ rules, isPro, onChange }: { rules: Recurring[]; isPro: boolean; onChange: () => void }) {
  const [editing, setEditing] = useState<Recurring | null>(null)
  const { busy, err, run } = useBusy()
  const body = (r: Recurring) => ({
    client_id: r.client.id, title: r.title, amount: r.amount, tax_mode: r.tax_mode, memo: r.memo, day_of_month: r.day_of_month,
    due_days: r.due_days, start_month: r.start_month, end_month: r.end_month, paused: r.paused,
  })
  const togglePause = (r: Recurring) => run(async () => { await put(`/recurring/${r.id}`, { ...body(r), paused: !r.paused }); onChange() })
  const end = (r: Recurring) => {
    if (!confirm(`'${r.title}' 정기 청구를 끝낼까요? 이미 만든 청구서 ${r.invoice_count}장은 그대로 남아요.`)) return
    run(async () => { await del(`/recurring/${r.id}`); onChange() })
  }
  return (
    <div className="card" style={{ marginBottom: 14 }}>
      <ErrorBox msg={err} />
      {!isPro && <div className="notice" style={{ margin: 12 }}>무료 플랜에서는 새 회차가 만들어지지 않아요. 일시정지·종료만 할 수 있어요. <Link to="/settings">프로로 →</Link></div>}
      <table>
        <thead><tr><th>제목</th><th>거래처</th><th>주기</th><th>기간</th><th className="num">금액</th><th>만든 회차</th><th /></tr></thead>
        <tbody>
          {rules.map((r) => (
            <tr key={r.id} style={r.paused ? { opacity: 0.55 } : undefined}>
              <td><strong title={`원문: ${r.title}`}>{titleFor(r.title, todayISO().slice(0, 7))}</strong>
                {r.title.includes('{') && <span className="muted small"> (이번 달 기준)</span>}{r.paused && <span className="badge" style={{ marginLeft: 6 }}>일시정지</span>}</td>
              <td>{clientLabel(r.client)}</td>
              <td className="small">매월 {r.day_of_month >= 31 ? '말일' : `${r.day_of_month}일`} · 기한 +{r.due_days}일</td>
              <td className="small">{r.start_month} ~ {r.end_month ?? '계속'}</td>
              <td className="num">{won(r.amount)}</td>
              <td className="small">{r.invoice_count}장{r.last_period && <span className="muted"> · 최근 {r.last_period}</span>}
                {r.skipped_periods.map((p) => (
                  <div key={p} className="muted">건너뜀 {p} <button className="btn btn-link small" disabled={busy} title="이 달을 다시 '만들 차례'로"
                    onClick={() => run(async () => { await post(`/recurring/${r.id}/unskip`, { period: p }); onChange() })}>다시 만들기</button></div>
                ))}</td>
              <td className="right row-actions">
                {isPro && <button className="btn btn-link small" onClick={() => setEditing(r)} disabled={busy}>수정</button>}
                <button className="btn btn-link small" onClick={() => togglePause(r)} disabled={busy}>{r.paused ? '다시 시작' : '일시정지'}</button>
                <button className="btn btn-link small" onClick={() => end(r)} disabled={busy}>끝내기</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {editing && <RecurringModal rule={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onChange() }} />}
    </div>
  )
}
