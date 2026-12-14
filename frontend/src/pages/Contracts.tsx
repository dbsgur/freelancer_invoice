import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { get, post } from '../api'
import { ContractBadge, Empty, ErrorBox, Loading, Modal, PageHead } from '../components/ui'
import { clientLabel, fmtDate, won } from '../format'
import type { Client, Contract } from '../types'
import { useLoad } from '../useLoad'

export default function Contracts() {
  const nav = useNavigate()
  const { data, error, loading } = useLoad(() => get<Contract[]>('/contracts'))
  const [open, setOpen] = useState(false)

  return (
    <>
      <PageHead title="계약서" desc="견적서에서 만들거나 직접 작성하세요. 서명 완료 후에는 잠깁니다.">
        <button className="btn btn-primary" onClick={() => setOpen(true)}>+ 빈 계약서</button>
      </PageHead>
      <ErrorBox msg={error} />
      <div className="card">
        {loading && !data ? <Loading /> : !data?.length ? (
          <Empty title="아직 계약서가 없어요" desc="견적서 화면의 '계약서 만들기'를 누르면 표준 조항이 채워진 계약서가 생성됩니다." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>제목</th><th>거래처</th><th>기간</th><th>상태</th><th className="num">계약 금액</th></tr></thead>
              <tbody>
                {data.map((c) => (
                  <tr key={c.id} className="clickable" onClick={() => nav(`/contracts/${c.id}`)}>
                    <td><strong>{c.title}</strong></td>
                    <td>{clientLabel(c.client)}</td>
                    <td className="small">{c.start_date || c.end_date ? `${fmtDate(c.start_date)} ~ ${fmtDate(c.end_date)}` : <span className="muted">—</span>}</td>
                    <td><ContractBadge s={c.status} /></td>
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
  const [err, setErr] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    try {
      onCreated(await post<Contract>('/contracts', { client_id: clientId || clients?.[0]?.id, title, amount, body: '' }))
    } catch (e) {
      setErr(e instanceof Error ? e.message : '실패')
    }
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
          <button className="btn btn-primary" disabled={!clients?.length}>만들기</button>
        </div>
      </form>
    </Modal>
  )
}
