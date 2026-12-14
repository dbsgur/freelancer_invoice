import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { del, get, patch, put } from '../api'
import { useAuth } from '../auth'
import { CONTRACT_STATUS, ContractBadge, ErrorBox, Loading, PageHead } from '../components/ui'
import { fmtDate, won } from '../format'
import type { Contract, ContractStatus } from '../types'
import { useLoad } from '../useLoad'

export default function ContractDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const { user } = useAuth()
  const { data: c, setData, error, loading } = useLoad(() => get<Contract>(`/contracts/${id}`), [id])
  const [draft, setDraft] = useState<Contract | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => { if (c) setDraft(c) }, [c])

  if (loading && !c) return <Loading />
  if (!c || !draft) return <ErrorBox msg={error} />

  const locked = c.status === 'signed'
  const dirty = JSON.stringify(c) !== JSON.stringify(draft)

  const save = async () => {
    setErr(null)
    try {
      const saved = await put<Contract>(`/contracts/${c.id}`, {
        client_id: draft.client.id, quote_id: draft.quote_id, title: draft.title, body: draft.body,
        amount: draft.amount, start_date: draft.start_date || null, end_date: draft.end_date || null,
      })
      setData(saved)
      setMsg('저장했습니다.')
      setTimeout(() => setMsg(null), 2000)
    } catch (e) { setErr(e instanceof Error ? e.message : '실패') }
  }

  const setStatus = async (s: ContractStatus) => {
    if (dirty && !confirm('저장하지 않은 변경이 있어요. 버리고 상태를 바꿀까요?')) return
    setErr(null)
    try { setData(await patch<Contract>(`/contracts/${c.id}/status`, { status: s })) } catch (e) { setErr(e instanceof Error ? e.message : '실패') }
  }

  const remove = async () => {
    if (!confirm('이 계약서를 삭제할까요?')) return
    await del(`/contracts/${c.id}`)
    nav('/contracts')
  }

  const upd = (patch: Partial<Contract>) => setDraft((d) => (d ? { ...d, ...patch } : d))

  return (
    <>
      <PageHead title={c.title} desc={c.quote_id ? `견적서 기반` : '직접 작성'}>
        <ContractBadge s={c.status} />
        <select className="input" style={{ width: 120, height: 38 }} value={c.status} onChange={(e) => setStatus(e.target.value as ContractStatus)} aria-label="상태 변경">
          {(Object.keys(CONTRACT_STATUS) as ContractStatus[]).map((s) => <option key={s} value={s}>{CONTRACT_STATUS[s][0]}</option>)}
        </select>
        {!locked && <button className="btn btn-primary" onClick={save} disabled={!dirty}>저장</button>}
        <button className="btn btn-ghost" onClick={() => window.print()}>PDF 저장·인쇄</button>
      </PageHead>
      {msg && <div className="notice no-print" style={{ marginBottom: 12 }}>{msg}</div>}
      <ErrorBox msg={err} />
      {c.quote_id && <p className="no-print small"><Link to={`/quotes/${c.quote_id}`}>← 원본 견적서 보기</Link></p>}

      {!locked && (
        <div className="card card-pad no-print">
          <div className="form-grid">
            <div className="field full"><label>제목</label><input className="input" value={draft.title} onChange={(e) => upd({ title: e.target.value })} /></div>
            <div className="field"><label>계약 금액 (원)</label><input className="input" type="number" min={0} value={draft.amount} onChange={(e) => upd({ amount: Number(e.target.value) })} /></div>
            <div className="row" style={{ gap: 14 }}>
              <div className="field" style={{ flex: 1 }}><label>시작일</label><input type="date" className="input" value={draft.start_date ?? ''} onChange={(e) => upd({ start_date: e.target.value })} /></div>
              <div className="field" style={{ flex: 1 }}><label>종료일</label><input type="date" className="input" value={draft.end_date ?? ''} onChange={(e) => upd({ end_date: e.target.value })} /></div>
            </div>
            <div className="field full"><label>계약 조항</label><textarea className="input" rows={18} value={draft.body} onChange={(e) => upd({ body: e.target.value })} /></div>
          </div>
        </div>
      )}

      <article className="doc" style={{ marginTop: 16 }}>
        <div className="doc-head">
          <div>
            <h1>용 역 계 약 서</h1>
            <div className="doc-no">{draft.title}</div>
          </div>
          <div className="right small">
            {(draft.start_date || draft.end_date) && <div>계약 기간 {fmtDate(draft.start_date)} ~ {fmtDate(draft.end_date)}</div>}
            {c.signed_at && <div className="muted">서명일 {fmtDate(c.signed_at)}</div>}
          </div>
        </div>
        <div className="doc-total"><span>계약 금액</span><strong>{won(draft.amount)}</strong></div>
        <div className="doc-body">{draft.body || <span className="muted">계약 조항을 입력하세요.</span>}</div>
        <div className="doc-sign">
          <div><strong>갑</strong> {c.client.company || c.client.name}<br />(서명 또는 인)</div>
          <div><strong>을</strong> {user?.business_name || user?.name}<br />(서명 또는 인)</div>
        </div>
      </article>
      {!locked && <div className="no-print" style={{ marginTop: 16 }}><button className="btn btn-danger btn-sm" onClick={remove}>계약서 삭제</button></div>}
    </>
  )
}
