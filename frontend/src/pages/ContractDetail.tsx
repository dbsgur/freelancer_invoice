import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { del, get, patch, post, put } from '../api'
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
    setDraft(d ? {
      ...d, share_token: c.share_token, status: c.status, shared_at: c.shared_at,
      share_expires_on: c.share_expires_on, share_has_pin: c.share_has_pin, share_locked_until: c.share_locked_until,
    } : c)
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
  const amend = () => run(async () => { const a = await post<Contract>(`/contracts/${c.id}/amend`); nav(`/contracts/${a.id}`) })
  const isAmendment = !!c.parent
  const openAmendment = c.amendments.find((a) => a.status === 'draft' || a.status === 'sent')

  return (
    <>
      <PageHead title={c.title} desc={isAmendment ? '변경 계약서' : c.quote_id ? `견적서 기반` : '직접 작성'}>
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
      {c.parent && (
        <div className="notice no-print" style={{ marginBottom: 16 }}>
          <Link to={`/contracts/${c.parent.id}`}>「{c.parent.title}」</Link>{c.parent.signed_at && ` (${fmtDate(c.parent.signed_at)} 서명)`}의 변경 계약서예요.
          바뀌는 부분만 적고, 고객에게 공유해 서명받으세요. 원계약은 그대로 잠겨 있어요.
        </div>
      )}
      {!isAmendment && (c.status === 'signed' || c.amendments.length > 0) && (
        <div className="card card-pad no-print">
          <div className="section-title" style={{ marginBottom: 0 }}>
            <h3>변경 계약 {c.amendments.length > 0 && <span className="muted small">{c.amendments.length}건</span>}</h3>
            {c.status === 'signed' && (openAmendment
              ? <Link to={`/contracts/${openAmendment.id}`} className="btn btn-ghost btn-sm">작성 중인 변경 계약서 열기</Link>
              : <button className="btn btn-primary btn-sm" onClick={amend} disabled={busy}
                  title="서명된 계약서는 고칠 수 없어요. 금액·범위·기간이 바뀌면 변경 계약서로 새로 서명받으세요">변경 계약서 만들기</button>)}
          </div>
          {c.amendments.length === 0
            ? <p className="muted small" style={{ margin: '6px 0 0' }}>금액·범위·기간이 바뀌었나요? 원계약은 그대로 두고 바뀐 내용만 변경 계약서로 서명받을 수 있어요.</p>
            : <div className="amend-list">
                {c.amendments.map((a) => (
                  <Link key={a.id} to={`/contracts/${a.id}`} className="row" style={{ gap: 8 }}>
                    <ContractBadge s={a.status} /><span>{a.title}</span><span className="spacer" />
                    <span className="muted small">{a.signed_at ? `${fmtDate(a.signed_at)} 서명 · ` : ''}{won(a.amount)}</span>
                  </Link>
                ))}
              </div>}
        </div>
      )}
      <ShareBox key={`contract-${c.id}`} kind="contract" id={c.id} title={c.title} token={c.share_token} share={c} doneBy={c.signed_by} doneAt={c.signed_at_time}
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
            <h1>{isAmendment ? '변 경 계 약 서' : '용 역 계 약 서'}</h1>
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
