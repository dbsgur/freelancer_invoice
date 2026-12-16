import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { del, get, patch, put } from '../api'
import { useAuth } from '../auth'
import { CONTRACT_NEXT, CONTRACT_STATUS, ConsentRecord, ContractBadge, ErrorBox, fmtDateTime, Loading, PageHead, useBusy } from '../components/ui'
import { fmtDate, won } from '../format'
import type { Contract, ContractStatus } from '../types'
import { useLoad } from '../useLoad'
import ShareBox from '../components/ShareBox'

export default function ContractDetail() {
  const { id } = useParams()
  const nav = useNavigate()
  const { user } = useAuth()
  const { data: c, setData, error, loading } = useLoad(() => get<Contract>(`/contracts/${id}`), [id])
  const [draft, setDraft] = useState<Contract | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const { busy, err, run } = useBusy()

  // 공유 링크를 만들거나 끊어도 저장 안 한 초안은 지킨다 (공유 관련 필드만 갱신)
  const keepDraft = useRef<Contract | null>(null)
  useEffect(() => {
    if (!c) return
    const d = keepDraft.current
    keepDraft.current = null
    setDraft(d ? { ...d, share_token: c.share_token, status: c.status, shared_at: c.shared_at } : c)
  }, [c])

  if (loading && !c) return <Loading />
  if (!c || !draft) return <ErrorBox msg={error} />

  // 한 번이라도 서명했거나 해지된 계약서는 잠김 (백엔드와 동일)
  const locked = !!c.signed_at || c.status === 'signed' || c.status === 'cancelled'
  const dirty = JSON.stringify(c) !== JSON.stringify(draft)

  const save = () => run(async () => {
      const saved = await put<Contract>(`/contracts/${c.id}`, {
        client_id: draft.client.id, quote_id: draft.quote_id, title: draft.title, body: draft.body,
        amount: draft.amount, start_date: draft.start_date || null, end_date: draft.end_date || null,
      })
      setData(saved)
      setMsg('저장했습니다.')
      setTimeout(() => setMsg(null), 2000)
  })

  const setStatus = (s: ContractStatus) => {
    if (dirty && !confirm('저장하지 않은 변경이 있어요. 버리고 상태를 바꿀까요?')) return
    if (s === 'signed' && !confirm('서명 완료로 바꾸면 계약서를 더 이상 수정·삭제할 수 없습니다. 계속할까요?')) return
    run(async () => setData(await patch<Contract>(`/contracts/${c.id}/status`, { status: s })))
  }

  const remove = () => {
    if (!confirm('이 계약서를 삭제할까요?')) return
    run(async () => { await del(`/contracts/${c.id}`); nav('/contracts') })
  }

  const upd = (patch: Partial<Contract>) => setDraft((d) => (d ? { ...d, ...patch } : d))

  return (
    <>
      <PageHead title={c.title} desc={c.quote_id ? `견적서 기반` : '직접 작성'}>
        <ContractBadge s={c.status} />
        {CONTRACT_NEXT[c.status].length > 0 && (
          <select className="input" style={{ width: 130, height: 38 }} value="" disabled={busy}
            onChange={(e) => e.target.value && setStatus(e.target.value as ContractStatus)} aria-label="상태 변경">
            <option value="">상태 변경…</option>
            {CONTRACT_NEXT[c.status].map((s) => <option key={s} value={s}>{CONTRACT_STATUS[s][0]}</option>)}
          </select>
        )}
        {!locked && <button className="btn btn-primary" onClick={save} disabled={!dirty || busy}>저장</button>}
        <button className="btn btn-ghost" onClick={() => window.print()} disabled={dirty}
          title={dirty ? '저장하지 않은 내용은 인쇄할 수 없어요. 먼저 저장하세요.' : undefined}>PDF 저장·인쇄</button>
      </PageHead>
      {msg && <div className="notice no-print" style={{ marginBottom: 12 }}>{msg}</div>}
      <ErrorBox msg={err} />
      {c.quote_id && <p className="no-print small"><Link to={`/quotes/${c.quote_id}`}>← 원본 견적서 보기</Link></p>}
      <ShareBox kind="contract" id={c.id} title={c.title} token={c.share_token} doneBy={c.signed_by} doneAt={c.signed_at_time}
        disabled={c.status === 'cancelled' ? '해지된 계약서는 공유할 수 없어요.' : dirty ? '저장하지 않은 변경이 있어요. 먼저 저장한 뒤 공유하세요.' : undefined}
        onChange={(u) => { if (dirty) keepDraft.current = draft; setData(u as Contract) }} />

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
        <div className="doc-parties">
          <div>
            <h3>갑 (의뢰인)</h3>
            <div className="name">{c.client.company || c.client.name}</div>
            <div className="muted small">
              {c.client.company && <>담당 {c.client.name}<br /></>}
              {c.client.business_number && <>사업자번호 {c.client.business_number}</>}
            </div>
          </div>
          <div>
            <h3>을 (수급인)</h3>
            <div className="name">{user?.business_name || user?.name}</div>
            <div className="muted small">
              {user?.business_number && <>사업자번호 {user.business_number}<br /></>}
              {user?.phone} {user?.email}
            </div>
          </div>
        </div>
        <div className="doc-total"><span>계약 금액</span><strong>{won(draft.amount)}</strong></div>
        <div className="doc-body">{draft.body || <span className="muted">계약 조항을 입력하세요.</span>}</div>
        <div className="doc-sign">
          <div><strong>갑</strong> {c.client.company || c.client.name}<br />{c.signed_by ? `${c.signed_by} (전자 동의)` : '(서명 또는 인)'}</div>
          <div><strong>을</strong> {user?.business_name || user?.name}<br />{c.shared_at ? `(공유 시 동의 · ${fmtDateTime(c.shared_at)})` : '(서명 또는 인)'}</div>
        </div>
        <ConsentRecord action="서명" by={c.signed_by} at={c.signed_at_time} ip={c.signer_ip} version={c.signed_version ?? c.version}
          providerName={user?.business_name || user?.name} sharedAt={c.shared_at} />
      </article>
      {!locked && <div className="no-print" style={{ marginTop: 16 }}><button className="btn btn-danger btn-sm" onClick={remove} disabled={busy}>계약서 삭제</button></div>}
    </>
  )
}
