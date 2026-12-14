import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { del, get, patch, post } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, Loading, PageHead, QUOTE_STATUS, QuoteBadge } from '../components/ui'
import { fmtDate, won } from '../format'
import type { Contract, Invoice, Quote, QuoteStatus } from '../types'
import { useLoad } from '../useLoad'

export default function QuoteDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const { user } = useAuth()
  const { data: q, setData, error, loading } = useLoad(() => get<Quote>(`/quotes/${id}`), [id])
  const [actionErr, setActionErr] = useState<string | null>(null)

  const run = async (fn: () => Promise<void>) => {
    setActionErr(null)
    try { await fn() } catch (e) { setActionErr(e instanceof Error ? e.message : '실패') }
  }

  if (loading && !q) return <Loading />
  if (!q) return <ErrorBox msg={error} />

  const setStatus = (s: QuoteStatus) => run(async () => setData(await patch<Quote>(`/quotes/${q.id}/status`, { status: s })))
  const toContract = () => run(async () => { const c = await post<Contract>(`/quotes/${q.id}/contract`); nav(`/contracts/${c.id}`) })
  const toInvoice = () => run(async () => { const i = await post<Invoice>(`/quotes/${q.id}/invoice`); nav(`/invoices/${i.id}`) })
  const duplicate = () => run(async () => { const c = await post<Quote>(`/quotes/${q.id}/duplicate`); nav(`/quotes/${c.id}/edit`) })
  const remove = () => { if (confirm('이 견적서를 삭제할까요?')) run(async () => { await del(`/quotes/${q.id}`); nav('/quotes') }) }

  return (
    <>
      <PageHead title={q.title} desc={`${q.number}`}>
        <QuoteBadge s={q.status} />
        <select className="input" style={{ width: 120, height: 38 }} value={q.status} onChange={(e) => setStatus(e.target.value as QuoteStatus)} aria-label="상태 변경">
          {(Object.keys(QUOTE_STATUS) as QuoteStatus[]).map((s) => <option key={s} value={s}>{QUOTE_STATUS[s][0]}</option>)}
        </select>
        {q.status !== 'accepted' && <Link to={`/quotes/${q.id}/edit`} className="btn btn-ghost">수정</Link>}
        <button className="btn btn-ghost" onClick={duplicate}>복제</button>
        <button className="btn btn-ghost" onClick={() => window.print()}>PDF 저장·인쇄</button>
      </PageHead>

      <div className="card card-pad row no-print" style={{ marginBottom: 16 }}>
        <span><strong>다음 단계</strong> <span className="muted small">— 견적 내용으로 바로 만들어요</span></span>
        <span className="spacer" />
        <button className="btn btn-primary btn-sm" onClick={toContract}>계약서 만들기</button>
        <button className="btn btn-primary btn-sm" onClick={toInvoice}>청구서 만들기</button>
        <button className="btn btn-danger btn-sm" onClick={remove}>삭제</button>
      </div>
      <ErrorBox msg={actionErr} />

      <article className="doc" style={{ marginTop: actionErr ? 12 : 0 }}>
        <div className="doc-head">
          <div>
            <h1>견 적 서</h1>
            <div className="doc-no">No. {q.number}</div>
          </div>
          <div className="right small">
            <div>발행일 {fmtDate(q.issue_date)}</div>
            <div className="muted">유효기간 {fmtDate(q.valid_until)}</div>
          </div>
        </div>
        <div className="doc-parties">
          <div>
            <h3>수신</h3>
            <div className="name">{q.client.company || q.client.name} 귀하</div>
            {q.client.company && <div className="muted small">담당 {q.client.name}</div>}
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
          <span>아래와 같이 견적합니다. <span className="muted small">({q.apply_vat ? '부가세 포함' : '부가세 없음'})</span></span>
          <strong>{won(q.total)}</strong>
        </div>
        <table>
          <thead><tr><th style={{ width: 40 }}>#</th><th>내용</th><th className="num">수량</th><th className="num">단가</th><th className="num">금액</th></tr></thead>
          <tbody>
            {q.items.map((it, i) => (
              <tr key={it.id}><td className="muted">{i + 1}</td><td>{it.description}</td><td className="num">{it.quantity}</td><td className="num">{won(it.unit_price)}</td><td className="num">{won(it.quantity * it.unit_price)}</td></tr>
            ))}
          </tbody>
        </table>
        <div className="totals">
          <div><span className="muted">공급가액</span><span>{won(q.subtotal)}</span></div>
          <div><span className="muted">부가세</span><span>{won(q.vat)}</span></div>
          <div className="grand"><span>합계</span><span>{won(q.total)}</span></div>
        </div>
        {q.notes && <div style={{ marginTop: 28 }}><h3 style={{ marginBottom: 6 }}>비고</h3><div className="doc-body muted">{q.notes}</div></div>}
        {user?.bank_account && <div className="small muted" style={{ marginTop: 20 }}>입금 계좌: {user.bank_account}</div>}
      </article>
    </>
  )
}
