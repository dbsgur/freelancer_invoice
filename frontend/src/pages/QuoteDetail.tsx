import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { del, get, patch, post } from '../api'
import { useAuth } from '../auth'
import { ConsentRecord, ErrorBox, Loading, Modal, fmtDateTime, PageHead, QUOTE_NEXT, QUOTE_STATUS, QuoteBadge, useBusy } from '../components/ui'
import { fmtDate, won } from '../format'
import { taxNote } from '../tax'
import type { Contract, Invoice, Quote, QuoteStatus } from '../types'
import { useLoad } from '../useLoad'
import ShareBox from '../components/ShareBox'
import QuoteChanges from '../components/QuoteChanges'

export default function QuoteDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const { user } = useAuth()
  const { data: q, setData, error, loading } = useLoad(() => get<Quote>(`/quotes/${id}`), [id])
  const { busy, err, run } = useBusy()
  const [splitOpen, setSplitOpen] = useState(false)

  if (loading && !q) return <Loading />
  if (!q) return <ErrorBox msg={error} />

  const remaining = q.total - q.invoiced_amount
  const convertible = q.status !== 'rejected'
  const nextStatuses = QUOTE_NEXT[q.status]

  const setStatus = (s: QuoteStatus) => run(async () => setData(await patch<Quote>(`/quotes/${q.id}/status`, { status: s })))
  const toContract = () => run(async () => { const c = await post<Contract>(`/quotes/${q.id}/contract`); nav(`/contracts/${c.id}`) })
  const duplicate = () => run(async () => { const c = await post<Quote>(`/quotes/${q.id}/duplicate`); nav(`/quotes/${c.id}/edit`) })
  const remove = () => { if (confirm('이 견적서를 삭제할까요?')) run(async () => { await del(`/quotes/${q.id}`); nav('/quotes') }) }

  return (
    <>
      <PageHead title={q.title} desc={`${q.number}`}>
        <QuoteBadge s={q.status} />
        {nextStatuses.length > 0 && (
          <select className="input" style={{ width: 130, height: 38 }} value="" disabled={busy}
            onChange={(e) => e.target.value && setStatus(e.target.value as QuoteStatus)} aria-label="상태 변경">
            <option value="">상태 변경…</option>
            {nextStatuses.map((s) => <option key={s} value={s}>{QUOTE_STATUS[s][0]}</option>)}
          </select>
        )}
        {q.status !== 'accepted' && <Link to={`/quotes/${q.id}/edit`} className="btn btn-ghost">수정</Link>}
        <button className="btn btn-ghost" onClick={duplicate} disabled={busy}>복제</button>
        <button className="btn btn-ghost" onClick={() => window.print()}>PDF 저장·인쇄</button>
      </PageHead>

      <div className="card card-pad row no-print" style={{ marginBottom: 16 }}>
        <span>
          <strong>다음 단계</strong>{' '}
          <span className="muted small">
            {!convertible ? '— 거절된 견적서입니다. 작성 중으로 되돌리면 다시 진행할 수 있어요'
              : q.invoiced_amount > 0 ? `— 청구 ${won(q.invoiced_amount)} / 남은 금액 ${won(Math.max(remaining, 0))}`
              : '— 견적 내용으로 바로 만들어요'}
          </span>
        </span>
        <span className="spacer" />
        <button className="btn btn-primary btn-sm" onClick={toContract} disabled={busy || !convertible}>계약서 만들기</button>
        <button className="btn btn-primary btn-sm" onClick={() => setSplitOpen(true)} disabled={busy || !convertible || remaining <= 0}
          title={q.total <= 0 ? '금액이 0원인 견적서는 청구할 수 없어요' : undefined}>
          {q.total <= 0 ? '0원 견적서' : remaining <= 0 ? '전액 청구됨' : '청구서 만들기'}
        </button>
        {q.status !== 'accepted' && <button className="btn btn-danger btn-sm" onClick={remove} disabled={busy}>삭제</button>}
      </div>
      <ErrorBox msg={err} />
      {q.change_request && q.status !== 'accepted' && (
        <div className="notice row no-print" style={{ marginBottom: 16, alignItems: 'flex-start' }}>
          <div style={{ flex: 1 }}>
            <strong>{q.change_requested_by}님의 수정 요청</strong> <span className="muted small">· {fmtDateTime(q.change_requested_at)}</span>
            <div style={{ whiteSpace: 'pre-wrap', marginTop: 4 }}>{q.change_request}</div>
            <div className="muted small" style={{ marginTop: 4 }}>견적서를 고쳐 저장하면 요청이 처리된 것으로 바뀌고, 고객은 같은 링크에서 새 내용을 보게 됩니다.</div>
          </div>
          <Link to={`/quotes/${q.id}/edit`} className="btn btn-primary btn-sm">견적서 고치기</Link>
        </div>
      )}
      {q.changes && !q.change_request && <QuoteChanges changes={q.changes} viewer="owner" />}
      <ShareBox key={`quote-${q.id}`} kind="quote" id={q.id} title={q.title} token={q.share_token} share={q} doneBy={q.accepted_by} doneAt={q.accepted_at}
        disabled={q.status === 'rejected' ? '거절된 견적서는 공유할 수 없어요.' : undefined}
        onChange={(u) => setData(u as Quote)} />

      <article className="doc" style={{ marginTop: 16 }}>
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
          <span>아래와 같이 견적합니다. <span className="muted small">({taxNote(q.tax_mode)})</span></span>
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
          {q.tax_mode === 'vat' && <div><span className="muted">부가세</span><span>{won(q.vat)}</span></div>}
          {q.tax_mode === 'withholding' && <div><span className="muted">원천징수 3.3%</span><span>−{won(q.withholding)}</span></div>}
          <div className="grand"><span>{q.tax_mode === 'withholding' ? '실지급액' : '합계'}</span><span>{won(q.total)}</span></div>
        </div>
        {q.notes && <div style={{ marginTop: 28 }}><h3 style={{ marginBottom: 6 }}>비고</h3><div className="doc-body muted">{q.notes}</div></div>}
        {user?.bank_account && <div className="small muted" style={{ marginTop: 20 }}>입금 계좌: {user.bank_account}</div>}
        <ConsentRecord action="승인" by={q.accepted_by} at={q.accepted_at} ip={q.accepted_ip} version={q.accepted_version ?? q.version} />
      </article>

      {splitOpen && (
        <SplitModal quote={q} remaining={remaining} isPro={user?.plan === 'pro'}
          onClose={() => setSplitOpen(false)}
          onCreated={(invs) => nav(invs.length === 1 ? `/invoices/${invs[0].id}` : '/invoices')} />
      )}
    </>
  )
}

type Row = { title: string; percent: number; due_in_days: number }
const PRESETS: { label: string; rows: Row[]; pro?: boolean }[] = [
  { label: '한 번에', rows: [{ title: '', percent: 100, due_in_days: 14 }] },
  { label: '착수금 50 · 잔금 50', rows: [{ title: '착수금', percent: 50, due_in_days: 3 }, { title: '잔금', percent: 50, due_in_days: 30 }] },
  { label: '착수 30 · 중도 30 · 잔금 40', pro: true, rows: [
    { title: '착수금', percent: 30, due_in_days: 3 }, { title: '중도금', percent: 30, due_in_days: 21 }, { title: '잔금', percent: 40, due_in_days: 45 }] },
]

function SplitModal({ quote, remaining, isPro, onClose, onCreated }: {
  quote: Quote; remaining: number; isPro: boolean; onClose: () => void; onCreated: (i: Invoice[]) => void
}) {
  // 무료 플랜 분할 한도(견적서당 2회)는 이미 만든 청구서까지 센다 — 백엔드와 동일
  const FREE_LIMIT = 2
  const [rows, setRows] = useState<Row[]>(quote.invoice_count > 0 ? PRESETS[0].rows : PRESETS[1].rows)
  const { busy, err, run } = useBusy()
  const sum = rows.reduce((s, r) => s + r.percent, 0)
  const single = rows.length === 1
  const needsPro = !isPro && quote.invoice_count + rows.length > FREE_LIMIT
  // 백엔드와 같은 배분: 원 단위 절사, 차액은 마지막 회차
  const amounts = rows.map((r, i) => i < rows.length - 1 ? Math.floor((remaining * r.percent) / 100) : 0)
  amounts[amounts.length - 1] = remaining - amounts.slice(0, -1).reduce((a, b) => a + b, 0)

  const upd = (i: number, p: Partial<Row>) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...p } : r)))

  const submit = (e: FormEvent) => {
    e.preventDefault()
    run(async () => {
      const body = single ? {} : { splits: rows }
      onCreated(await post<Invoice[]>(`/quotes/${quote.id}/invoice`, body))
    })
  }

  return (
    <Modal title="청구서 만들기" onClose={onClose}>
      <form onSubmit={submit} style={{ display: 'grid', gap: 14 }}>
        <div className="muted small">청구할 금액 <strong style={{ color: 'var(--ink)' }}>{won(remaining)}</strong>{quote.invoiced_amount > 0 && ` (이미 ${won(quote.invoiced_amount)} 청구됨)`}</div>
        <div className="row">
          {PRESETS.map((p) => (
            <button type="button" key={p.label} className="btn btn-ghost btn-sm" onClick={() => setRows(p.rows)}>
              {p.label} {p.pro && !isPro && <span className="pro-chip">PRO</span>}
            </button>
          ))}
        </div>
        {!single && (
          <table className="items-table">
            <thead><tr><th>회차 이름</th><th style={{ width: 80 }}>비율 %</th><th style={{ width: 90 }}>기한 (일 후)</th><th className="num">금액</th></tr></thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td><input className="input" value={r.title} onChange={(e) => upd(i, { title: e.target.value })} required /></td>
                  <td><input className="input" type="number" min={1} max={100} value={r.percent} onChange={(e) => upd(i, { percent: Number(e.target.value) })} /></td>
                  <td><input className="input" type="number" min={0} max={365} value={r.due_in_days} onChange={(e) => upd(i, { due_in_days: Number(e.target.value) })} /></td>
                  <td className="num">{won(Math.max(amounts[i], 0))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {single && <div className="muted small">남은 금액 전액을 14일 기한으로 청구합니다.</div>}
        {!single && sum !== 100 && <div className="error">비율 합계가 {sum}%입니다. 100%로 맞춰주세요.</div>}
        {needsPro && <div className="notice">무료 플랜은 견적서 하나당 {FREE_LIMIT}회까지 청구할 수 있어요{quote.invoice_count > 0 && ` (이미 ${quote.invoice_count}회 청구)`}. <strong>프로</strong>는 최대 12회. <Link to="/settings">업그레이드 →</Link></div>}
        <ErrorBox msg={err} />
        <div className="modal-actions">
          <button type="button" className="btn btn-ghost" onClick={onClose}>취소</button>
          <button className="btn btn-primary" disabled={busy || (!single && sum !== 100) || needsPro}>
            {busy ? '만드는 중…' : single ? '청구서 1장 만들기' : `청구서 ${rows.length}장 만들기`}
          </button>
        </div>
      </form>
    </Modal>
  )
}
