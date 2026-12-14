import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { get, post } from '../api'
import { Empty, ErrorBox, InvoiceBadge, Loading, Modal, PageHead, Progress } from '../components/ui'
import { addDaysISO, clientLabel, fmtDate, todayISO, won } from '../format'
import type { Client, Invoice, InvoiceStatus } from '../types'
import { useLoad } from '../useLoad'

const FILTERS: { key: 'all' | InvoiceStatus | 'open'; label: string }[] = [
  { key: 'all', label: '전체' },
  { key: 'open', label: '받을 돈' },
  { key: 'overdue', label: '연체' },
  { key: 'paid', label: '입금 완료' },
]

export default function Invoices() {
  const nav = useNavigate()
  const { data, error, loading } = useLoad(() => get<Invoice[]>('/invoices'))
  const [filter, setFilter] = useState<(typeof FILTERS)[number]['key']>('open')
  const [open, setOpen] = useState(false)

  const rows = (data ?? []).filter((i) =>
    filter === 'all' ? true : filter === 'open' ? i.status !== 'paid' : i.status === filter,
  )

  return (
    <>
      <PageHead title="청구·입금" desc="청구서별로 입금을 기록하면 미수금과 연체가 자동으로 정리됩니다.">
        <button className="btn btn-primary" onClick={() => setOpen(true)}>+ 청구서</button>
      </PageHead>
      <div className="row" style={{ marginBottom: 14 }}>
        {FILTERS.map((f) => (
          <button key={f.key} className={`btn btn-sm ${filter === f.key ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setFilter(f.key)}>
            {f.label}
          </button>
        ))}
      </div>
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
                    <td><div><strong>{clientLabel(i.client)}</strong></div><div className="muted small">{i.title}</div></td>
                    <td>{fmtDate(i.due_date)}</td>
                    <td><InvoiceBadge s={i.status} /></td>
                    <td><Progress value={i.paid_amount} max={i.amount} /></td>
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
  const [err, setErr] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    try {
      onCreated(await post<Invoice>('/invoices', {
        client_id: clientId || clients?.[0]?.id, title, amount, issue_date: issue, due_date: due,
      }))
    } catch (e) { setErr(e instanceof Error ? e.message : '실패') }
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
        <div className="field"><label>청구 금액 (원, 부가세 포함)</label><input className="input" type="number" min={1} value={amount} onChange={(e) => setAmount(Number(e.target.value))} required /></div>
        <div className="form-grid">
          <div className="field"><label>발행일</label><input type="date" className="input" value={issue} onChange={(e) => setIssue(e.target.value)} /></div>
          <div className="field"><label>지급 기한</label><input type="date" className="input" value={due} onChange={(e) => setDue(e.target.value)} /></div>
        </div>
        <div className="modal-actions">
          <button type="button" className="btn btn-ghost" onClick={onClose}>취소</button>
          <button className="btn btn-primary" disabled={!clients?.length}>만들기</button>
        </div>
      </form>
    </Modal>
  )
}
