import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { get, post } from '../api'
import { CONTRACT_STATUS, ContractBadge, Empty, ErrorBox, ListFilter, Loading, Modal, PageHead, matches, useBusy } from '../components/ui'
import { clientLabel, fmtDate, won } from '../format'
import type { Client, Contract, ContractStatus } from '../types'
import { useLoad } from '../useLoad'

export default function Contracts() {
  const nav = useNavigate()
  const { data, error, loading } = useLoad(() => get<Contract[]>('/contracts'))
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [status, setStatus] = useState<'all' | ContractStatus>('all')
  const all = data ?? []
  const rows = all.filter((c) => (status === 'all' || c.status === status) && matches(q, c.title, c.client.name, c.client.company))
  const chips = [
    { key: 'all' as const, label: '전체', count: all.length },
    ...(['draft', 'sent', 'signed', 'cancelled'] as ContractStatus[]).map((s) => ({ key: s, label: CONTRACT_STATUS[s][0], count: all.filter((c) => c.status === s).length })),
  ]

  return (
    <>
      <PageHead title="계약서" desc="견적서에서 만들거나 직접 작성하세요. 서명 완료 후에는 잠깁니다.">
        <button className="btn btn-primary" onClick={() => setOpen(true)}>+ 빈 계약서</button>
      </PageHead>
      <ErrorBox msg={error} />
      {!!all.length && <ListFilter q={q} onQ={setQ} chips={chips} value={status} onChange={setStatus} placeholder="제목·거래처 검색" />}
      <div className="card">
        {loading && !data ? <Loading /> : !all.length ? (
          <Empty title="아직 계약서가 없어요" desc="견적서 화면의 '계약서 만들기'를 누르면 표준 조항이 채워진 계약서가 생성됩니다." />
        ) : !rows.length ? (
          <Empty title="조건에 맞는 계약서가 없어요" desc="검색어나 상태를 바꿔 보세요." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>제목</th><th>거래처</th><th>기간</th><th>상태</th><th className="num">계약 금액</th></tr></thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id} className="clickable" onClick={() => nav(`/contracts/${c.id}`)}>
                    <td><strong>{c.title}</strong>{c.parent && <div className="muted small">변경 계약 · 원계약 「{c.parent.title}」</div>}
                      {c.amendments.length > 0 && <div className="muted small">변경 계약 {c.amendments.length}건</div>}</td>
                    <td>{clientLabel(c.client)}</td>
                    <td className="small">{c.start_date || c.end_date ? `${fmtDate(c.start_date)} ~ ${fmtDate(c.end_date)}` : <span className="muted">—</span>}</td>
                    <td><ContractBadge s={c.status} />{c.signed_by && <div className="consent-mark">✓ 고객 서명</div>}</td>
                    <td className="num"><strong>{won(c.amount)}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {open && <NewContract onClose={() => setOpen(false)} onCreated={(c) => nav(`/contracts/${c.id}`)} />}
    </>
  )
}

function NewContract({ onClose, onCreated }: { onClose: () => void; onCreated: (c: Contract) => void }) {
  const { data: clients } = useLoad(() => get<Client[]>('/clients'))
  const [clientId, setClientId] = useState<number | ''>('')
  const [title, setTitle] = useState('')
  const [amount, setAmount] = useState(0)
  const { busy, err, run } = useBusy()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    run(async () => onCreated(await post<Contract>('/contracts', { client_id: clientId || clients?.[0]?.id, title, amount, body: '' })))
  }

  return (
    <Modal title="빈 계약서" onClose={onClose}>
      <form onSubmit={submit} style={{ display: 'grid', gap: 14 }}>
        <ErrorBox msg={err} />
        {clients && !clients.length && <div className="notice">먼저 거래처를 등록하세요.</div>}
        <div className="field"><label>거래처</label>
          <select className="input" value={clientId} onChange={(e) => setClientId(Number(e.target.value))}>
            {clients?.map((c) => <option key={c.id} value={c.id}>{clientLabel(c)}</option>)}
          </select>
        </div>
        <div className="field"><label>제목</label><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} required /></div>
        <div className="field"><label>계약 금액 (원)</label><input className="input" type="number" min={0} value={amount} onChange={(e) => setAmount(Number(e.target.value))} /></div>
        <div className="modal-actions">
          <button type="button" className="btn btn-ghost" onClick={onClose}>취소</button>
          <button className="btn btn-primary" disabled={!clients?.length || busy}>만들기</button>
        </div>
      </form>
    </Modal>
  )
}
