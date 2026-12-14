import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { get, post, put } from '../api'
import { ErrorBox, Loading, PageHead } from '../components/ui'
import { addDaysISO, clientLabel, todayISO, won } from '../format'
import { computeTax, TAX_MODES } from '../tax'
import type { Client, Quote, QuoteItem, TaxMode } from '../types'

const emptyItem = (): QuoteItem => ({ description: '', quantity: 1, unit_price: 0 })

export default function QuoteEdit() {
  const { id } = useParams()
  const nav = useNavigate()
  const [clients, setClients] = useState<Client[] | null>(null)
  const [clientId, setClientId] = useState<number | ''>('')
  const [title, setTitle] = useState('')
  const [issueDate, setIssueDate] = useState(todayISO())
  const [validUntil, setValidUntil] = useState(addDaysISO(todayISO(), 14))
  const [taxMode, setTaxMode] = useState<TaxMode>('vat')
  const [notes, setNotes] = useState('')
  const [items, setItems] = useState<QuoteItem[]>([emptyItem()])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    get<Client[]>('/clients').then((cs) => {
      setClients(cs)
      if (!id && cs.length) setClientId((v) => v || cs[0].id)
    }).catch((e) => setError(e.message))
    if (id) {
      get<Quote>(`/quotes/${id}`).then((q) => {
        setClientId(q.client.id)
        setTitle(q.title)
        setIssueDate(q.issue_date)
        setValidUntil(q.valid_until ?? '')
        setTaxMode(q.tax_mode)
        setNotes(q.notes)
        setItems(q.items.map(({ description, quantity, unit_price }) => ({ description, quantity, unit_price })))
      }).catch((e) => setError(e.message))
    }
  }, [id])

  const subtotal = items.reduce((s, i) => s + (i.quantity || 0) * (i.unit_price || 0), 0)
  const t = computeTax(subtotal, taxMode)

  const setItem = (idx: number, patch: Partial<QuoteItem>) =>
    setItems((arr) => arr.map((it, i) => (i === idx ? { ...it, ...patch } : it)))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const body = {
        client_id: clientId, title, issue_date: issueDate, valid_until: validUntil || null,
        tax_mode: taxMode, notes, items: items.filter((i) => i.description.trim()),
      }
      const q = id ? await put<Quote>(`/quotes/${id}`, body) : await post<Quote>('/quotes', body)
      nav(`/quotes/${q.id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : '저장 실패')
    } finally {
      setBusy(false)
    }
  }

  if (!clients) return error ? <ErrorBox msg={error} /> : <Loading />
  if (!clients.length) {
    return (
      <>
        <PageHead title="새 견적서" />
        <div className="notice">먼저 거래처를 등록해야 견적서를 만들 수 있어요. <Link to="/clients">거래처 등록하기 →</Link></div>
      </>
    )
  }

  return (
    <form onSubmit={submit}>
      <PageHead title={id ? '견적서 수정' : '새 견적서'}>
        <button type="button" className="btn btn-ghost" onClick={() => nav(-1)}>취소</button>
        <button className="btn btn-primary" disabled={busy}>{busy ? '저장 중…' : '저장'}</button>
      </PageHead>
      <ErrorBox msg={error} />
      <div className="card card-pad" style={{ marginTop: error ? 12 : 0 }}>
        <div className="form-grid">
          <div className="field full"><label>견적 제목 *</label><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="예: 브랜드 랜딩페이지 디자인·퍼블리싱" required /></div>
          <div className="field">
            <label>거래처 *</label>
            <select className="input" value={clientId} onChange={(e) => setClientId(Number(e.target.value))} required>
              {clients.map((c) => <option key={c.id} value={c.id}>{clientLabel(c)}</option>)}
            </select>
          </div>
          <div className="field">
            <label>세금</label>
            <select className="input" value={taxMode} onChange={(e) => setTaxMode(e.target.value as TaxMode)}>
              {TAX_MODES.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
            </select>
            <span className="muted small">{TAX_MODES.find((m) => m.id === taxMode)?.hint}</span>
          </div>
          <div className="field"><label>발행일</label><input type="date" className="input" value={issueDate} onChange={(e) => setIssueDate(e.target.value)} required /></div>
          <div className="field"><label>유효기간</label><input type="date" className="input" value={validUntil} onChange={(e) => setValidUntil(e.target.value)} /></div>
        </div>
      </div>

      <div className="card card-pad">
        <div className="section-title"><h2>품목</h2></div>
        <table className="items-table">
          <thead><tr><th style={{ width: '50%' }}>내용</th><th style={{ width: 90 }}>수량</th><th>단가 (원)</th><th className="num">금액</th><th /></tr></thead>
          <tbody>
            {items.map((it, idx) => (
              <tr key={idx}>
                <td><input className="input" value={it.description} onChange={(e) => setItem(idx, { description: e.target.value })} placeholder="예: 메인 페이지 디자인" /></td>
                <td><input className="input" type="number" min={1} value={it.quantity} onChange={(e) => setItem(idx, { quantity: Number(e.target.value) })} /></td>
                <td><input className="input" type="number" min={0} step={1000} value={it.unit_price} onChange={(e) => setItem(idx, { unit_price: Number(e.target.value) })} /></td>
                <td className="num">{won(it.quantity * it.unit_price)}</td>
                <td>{items.length > 1 && <button type="button" className="btn btn-link" onClick={() => setItems((a) => a.filter((_, i) => i !== idx))}>삭제</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <button type="button" className="btn btn-ghost btn-sm" style={{ marginTop: 10 }} onClick={() => setItems((a) => [...a, emptyItem()])}>+ 품목 추가</button>
        <div className="totals">
          <div><span className="muted">공급가액</span><span>{won(subtotal)}</span></div>
          {taxMode === 'vat' && <div><span className="muted">부가세</span><span>{won(t.vat)}</span></div>}
          {taxMode === 'withholding' && <div><span className="muted">원천징수 3.3%</span><span>−{won(t.withholding)}</span></div>}
          <div className="grand"><span>{taxMode === 'withholding' ? '실수령액' : '합계'}</span><span>{won(t.total)}</span></div>
        </div>
      </div>

      <div className="card card-pad">
        <div className="field"><label>비고 (견적서 하단에 표시)</label><textarea className="input" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="예: 착수금 50% / 잔금 50%, 수정 2회 포함" /></div>
      </div>
    </form>
  )
}
