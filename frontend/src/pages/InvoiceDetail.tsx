import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { del, get, post, put } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, InvoiceBadge, Loading, PageHead, Progress, useBusy } from '../components/ui'
import { clientLabel, fmtDate, todayISO, won } from '../format'
import type { Invoice, TaxMode } from '../types'
import { useLoad } from '../useLoad'

const METHODS = ['계좌이체', '카드', '현금', '기타']

export default function InvoiceDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const { user } = useAuth()
  const { data: inv, setData, error, loading } = useLoad(() => get<Invoice>(`/invoices/${id}`), [id])
  const [amount, setAmount] = useState<number | ''>('')
  const [paidAt, setPaidAt] = useState(todayISO())
  const [method, setMethod] = useState(METHODS[0])
  const [memo, setMemo] = useState('')
  const { busy, err, run } = useBusy()

  if (loading && !inv) return <Loading />
  if (!inv) return <ErrorBox msg={error} />

  const addPayment = (e: FormEvent) => {
    e.preventDefault()
    run(async () => {
      setData(await post<Invoice>(`/invoices/${inv.id}/payments`, { amount: amount || inv.balance, paid_at: paidAt, method, memo }))
      setAmount('')
      setMemo('')
    })
  }

  const removePayment = (pid: number) => {
    if (!confirm('이 입금 기록을 삭제할까요?')) return
    run(async () => setData(await del<Invoice>(`/invoices/${inv.id}/payments/${pid}`)))
  }

  const removeInvoice = () => {
    if (!confirm('청구서와 입금 기록을 모두 삭제할까요?')) return
    run(async () => { await del(`/invoices/${inv.id}`); nav('/invoices') })
  }

  const setTaxMode = (tax_mode: TaxMode) => run(async () => setData(await put<Invoice>(`/invoices/${inv.id}`, {
    client_id: inv.client.id, quote_id: inv.quote_id, contract_id: inv.contract_id, title: inv.title, amount: inv.amount,
    issue_date: inv.issue_date, due_date: inv.due_date, memo: inv.memo, tax_mode,
  })))

  const reminder = `안녕하세요, ${user?.business_name || user?.name}입니다.\n'${inv.title}' 건 청구 금액 ${won(inv.balance)}의 지급 기한(${fmtDate(inv.due_date)})을 안내드립니다.\n입금 계좌: ${user?.bank_account || '(설정에서 계좌를 입력하세요)'}\n확인 부탁드립니다. 감사합니다.`

  return (
    <>
      <PageHead title={inv.title} desc={`${inv.number} · ${clientLabel(inv.client)}`}>
        <InvoiceBadge s={inv.status} />
        <select className="input no-print" style={{ width: 170, height: 38, borderColor: inv.tax_mode ? undefined : 'var(--red)' }}
          value={inv.tax_mode ?? ''} disabled={busy} aria-label="세금 방식" title="종합소득세 CSV에서 공급가액·부가세·원천징수를 나누는 기준"
          onChange={(e) => e.target.value && setTaxMode(e.target.value as TaxMode)}>
          {!inv.tax_mode && <option value="">세금 방식 미지정</option>}
          <option value="vat">부가세 포함</option>
          <option value="withholding">원천징수 3.3%</option>
          <option value="none">세금 없음</option>
        </select>
        <button className="btn btn-ghost" onClick={() => window.print()}>청구서 PDF·인쇄</button>
        <button className="btn btn-danger" onClick={removeInvoice} disabled={busy}>삭제</button>
      </PageHead>
      <div className="no-print">
      {err && <div style={{ marginBottom: 12 }}><ErrorBox msg={err} /></div>}

      <div className="stats" style={{ gridTemplateColumns: 'repeat(3, 1fr)' }}>
        <div className="card stat"><div className="stat-label">청구액</div><div className="stat-value">{won(inv.amount)}</div><div className="stat-sub">발행 {fmtDate(inv.issue_date)}</div></div>
        <div className="card stat"><div className="stat-label">받은 금액</div><div className="stat-value">{won(inv.paid_amount)}</div><div style={{ marginTop: 8 }}><Progress value={inv.paid_amount} max={inv.amount} /></div></div>
        <div className={`card stat ${inv.status === 'overdue' ? 'alert' : inv.status === 'paid' ? '' : 'primary'}`}>
          <div className="stat-label">남은 금액</div><div className="stat-value">{won(inv.balance)}</div><div className="stat-sub">기한 {fmtDate(inv.due_date)}</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-pad"><h2>입금 기록</h2></div>
          {inv.payments.length === 0 ? <div className="muted card-pad" style={{ paddingTop: 0 }}>아직 입금 기록이 없습니다.</div> : (
            <table>
              <thead><tr><th>입금일</th><th>방법</th><th>메모</th><th className="num">금액</th><th /></tr></thead>
              <tbody>
                {inv.payments.map((p) => (
                  <tr key={p.id}>
                    <td>{fmtDate(p.paid_at)}</td><td>{p.method}</td><td className="muted small">{p.memo}</td>
                    <td className="num"><strong>{won(p.amount)}</strong></td>
                    <td className="right"><button className="btn btn-link small" onClick={() => removePayment(p.id)} disabled={busy}>삭제</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {(inv.quote_id || inv.contract_id) && (
            <div className="card-pad small row">
              {inv.quote_id && <Link to={`/quotes/${inv.quote_id}`}>원본 견적서</Link>}
              {inv.contract_id && <Link to={`/contracts/${inv.contract_id}`}>관련 계약서</Link>}
            </div>
          )}
        </div>

        <div>
          {inv.balance > 0 ? (
            <form className="card card-pad" onSubmit={addPayment} style={{ display: 'grid', gap: 12 }}>
              <h2>입금 기록하기</h2>
              <div className="field"><label>금액 (비우면 남은 금액 전액)</label><input className="input" type="number" min={1} max={inv.balance} placeholder={String(inv.balance)} value={amount} onChange={(e) => setAmount(e.target.value ? Number(e.target.value) : '')} /></div>
              <div className="form-grid">
                <div className="field"><label>입금일</label><input type="date" className="input" max={todayISO()} value={paidAt} onChange={(e) => setPaidAt(e.target.value)} /></div>
                <div className="field"><label>방법</label><select className="input" value={method} onChange={(e) => setMethod(e.target.value)}>{METHODS.map((m) => <option key={m}>{m}</option>)}</select></div>
              </div>
              <div className="field"><label>메모</label><input className="input" value={memo} onChange={(e) => setMemo(e.target.value)} placeholder="예: 착수금" /></div>
              <button className="btn btn-primary" disabled={busy}>입금 기록</button>
            </form>
          ) : (
            <div className="card card-pad"><h2>입금 완료 🎉</h2><p className="muted">이 청구서는 모두 받았습니다.</p></div>
          )}
          {inv.balance > 0 && (
            <div className="card card-pad">
              <div className="section-title"><h3>입금 안내 문자</h3>
                <button className="btn btn-ghost btn-sm" onClick={() => navigator.clipboard.writeText(reminder)}>복사</button></div>
              <div className="doc-body small muted">{reminder}</div>
            </div>
          )}
        </div>
      </div>
      </div>

      <article className="doc print-only">
        <div className="doc-head">
          <div>
            <h1>청 구 서</h1>
            <div className="doc-no">No. {inv.number}</div>
          </div>
          <div className="right small">
            <div>발행일 {fmtDate(inv.issue_date)}</div>
            <div><strong>지급 기한 {fmtDate(inv.due_date)}</strong></div>
          </div>
        </div>
        <div className="doc-parties">
          <div>
            <h3>수신</h3>
            <div className="name">{inv.client.company || inv.client.name} 귀하</div>
            {inv.client.company && <div className="muted small">담당 {inv.client.name}</div>}
          </div>
          <div>
            <h3>공급자</h3>
            <div className="name">{user?.business_name || user?.name}</div>
            <div className="muted small">
              {user?.business_number && <>사업자번호 {user.business_number}<br /></>}
              {user?.phone} {user?.email}
            </div>
          </div>
        </div>
        <div className="doc-total">
          <span>{inv.title} — 아래 금액을 청구합니다.</span>
          <strong>{won(inv.balance)}</strong>
        </div>
        <table>
          <tbody>
            <tr><td>청구 금액</td><td className="num">{won(inv.amount)}</td></tr>
            {inv.payments.map((p) => (
              <tr key={p.id}><td className="muted">기입금 {fmtDate(p.paid_at)} {p.memo && `(${p.memo})`}</td><td className="num muted">−{won(p.amount)}</td></tr>
            ))}
            <tr><td><strong>남은 청구 금액</strong></td><td className="num"><strong>{won(inv.balance)}</strong></td></tr>
          </tbody>
        </table>
        <div style={{ marginTop: 28 }}>
          <h3 style={{ marginBottom: 6 }}>입금 계좌</h3>
          <div>{user?.bank_account || '—'}</div>
          {inv.memo && <div className="doc-body muted small" style={{ marginTop: 12 }}>{inv.memo}</div>}
        </div>
      </article>
    </>
  )
}
