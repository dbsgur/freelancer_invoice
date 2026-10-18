import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { useParams } from 'react-router-dom'
import { ApiError, api } from '../api'
import QuoteChanges from '../components/QuoteChanges'
import { ConsentRecord, ErrorBox, Loading, fmtDateTime, useBusy } from '../components/ui'
import { fmtDate, todayISO, won } from '../format'
import { taxNote } from '../tax'
import type { Provider, PublicContract, PublicInvoice, PublicQuote } from '../types'
import { useLoad } from '../useLoad'

/* 비밀번호가 걸린 링크: 입력한 비밀번호는 이 탭에서만 기억한다 (sessionStorage) */
const pinKey = (token: string) => `share_pin:${token}`
const pinHeaders = (token: string): Record<string, string> => {
  const pin = sessionStorage.getItem(pinKey(token))
  return pin ? { 'X-Share-Pin': pin } : {}
}
const PIN_LOST = 'share-pin-lost'
/** 보는 동안 비밀번호가 바뀌면 403 → 저장한 비밀번호를 지우고 문서를 다시 불러 입력 화면으로 */
const pubPost = async <T,>(path: string, token: string, json: unknown) => {
  try {
    return await api<T>(path, { method: 'POST', json, headers: pinHeaders(token) })
  } catch (e) {
    if (e instanceof ApiError && e.status === 403) {
      sessionStorage.removeItem(pinKey(token))
      window.dispatchEvent(new CustomEvent(PIN_LOST, { detail: token }))
    }
    throw e
  }
}

/** 공개 문서 불러오기. 403이면 비밀번호 입력 화면으로. */
function usePublic<T>(path: string, token: string) {
  const [needPin, setNeedPin] = useState(false)
  const load = useLoad(async () => {
    const tried = !!sessionStorage.getItem(pinKey(token))
    try {
      const data = await api<T>(path, { headers: pinHeaders(token) })
      setNeedPin(false)
      return data
    } catch (e) {
      if (e instanceof ApiError && e.status === 403) {
        if (tried) sessionStorage.removeItem(pinKey(token))  // 틀린 비밀번호로 새로고침마다 실패가 쌓이지 않게
        setNeedPin(true)
      }
      throw e
    }
  }, [path, token])
  const { reload } = load
  useEffect(() => {
    const onLost = (e: Event) => { if ((e as CustomEvent).detail === token) reload() }
    window.addEventListener(PIN_LOST, onLost)
    return () => window.removeEventListener(PIN_LOST, onLost)
  }, [token, reload])
  return { ...load, needPin }
}

function PinForm({ token, message, onSubmit }: { token: string; message: string | null; onSubmit: () => void }) {
  const [pin, setPin] = useState('')
  return (
    <form className="card card-pad sign-form" style={{ maxWidth: 420, margin: '40px auto' }}
      onSubmit={(e) => { e.preventDefault(); sessionStorage.setItem(pinKey(token), pin.trim()); onSubmit() }}>
      <h2>🔒 비밀번호 확인</h2>
      <p className={message?.includes('맞지') ? 'error' : 'muted small'}>{message ?? '받으신 비밀번호를 입력해 주세요.'}</p>
      <div className="row" style={{ alignItems: 'flex-end' }}>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor="share-pin">비밀번호</label>
          <input id="share-pin" className="input" value={pin} onChange={(e) => setPin(e.target.value)} autoFocus autoComplete="off" maxLength={12} required />
        </div>
        <button className="btn btn-primary" disabled={pin.trim().length < 4}>열기</button>
      </div>
      <p className="muted small" style={{ marginBottom: 0 }}>비밀번호를 모르면 문서를 보내신 분께 문의해 주세요.</p>
    </form>
  )
}

/** 고객용 공개 페이지 — 로그인 없이 공유 링크로 연다. */
function Shell({ provider, children }: { provider?: Provider; children: ReactNode }) {
  return (
    <div className="public">
      <div className="public-bar no-print">
        {provider ? (
          <div>
            <div className="public-provider">{provider.name}</div>
            <div className="public-from">Lancer Note로 보낸 문서</div>
          </div>
        ) : <><span className="brand-mark" /> <span className="brand-name">Lancer Note</span></>}
        <span className="spacer" />
        <button className="btn btn-ghost btn-sm" onClick={() => window.print()}>PDF 저장·인쇄</button>
      </div>
      <main className="public-main">{children}</main>
    </div>
  )
}

function ProviderBox({ p }: { p: Provider }) {
  return (
    <div>
      <h3>공급자</h3>
      <div className="name">{p.name}</div>
      <div className="muted small">
        {p.business_number && <>사업자번호 {p.business_number}<br /></>}
        {p.phone} {p.email}
        {p.bank_account && <><br />입금 계좌 {p.bank_account}</>}
      </div>
    </div>
  )
}

/** 고객이 보는 동안 공급자가 문서를 고치면 서버가 409로 거절한다 → 새 내용을 다시 불러와 보여준다. */
function SignForm({ action, onSubmit, onStale }: { action: string; onSubmit: (name: string) => Promise<void>; onStale: () => void }) {
  const [name, setName] = useState('')
  const [agree, setAgree] = useState(false)
  const [stale, setStale] = useState(false)
  const { busy, err, run } = useBusy()
  const submit = (e: FormEvent) => {
    e.preventDefault()
    run(async () => {
      try {
        await onSubmit(name)
      } catch (x) {
        if (x instanceof ApiError && x.status === 409 && x.message.includes('바뀌었')) {
          setStale(true); setAgree(false); onStale(); return
        }
        throw x
      }
    })
  }
  return (
    <form className="card card-pad no-print sign-form" onSubmit={submit}>
      <h2>{action}하기</h2>
      <p className="muted small">아래 내용을 확인했다면 이름을 입력하고 {action}해 주세요. {action} 시각과 접속 정보가 기록됩니다.</p>
      <div className="row" style={{ alignItems: 'flex-end' }}>
        <div className="field" style={{ flex: 1, minWidth: 200 }}>
          <label htmlFor="signer">이름 (담당자)</label>
          <input id="signer" className="input" value={name} onChange={(e) => setName(e.target.value)} required maxLength={100} />
        </div>
        <button className="btn btn-gold" disabled={busy || !agree || !name.trim()}>{busy ? '처리 중…' : `${action}합니다`}</button>
      </div>
      <label className="check" style={{ marginTop: 12 }}>
        <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} /> 위 내용을 모두 확인했고 이에 동의합니다.
      </label>
      {stale && <div className="error" style={{ marginTop: 12 }}>보시는 동안 공급자가 내용을 수정했습니다. 위의 바뀐 내용을 다시 확인한 뒤 {action}해 주세요.</div>}
      <ErrorBox msg={err} />
    </form>
  )
}

function ChangeRequest({ token, requestedAt, onSent }: { token: string; requestedAt: string | null; onSent: (q: PublicQuote) => void }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [message, setMessage] = useState('')
  const { busy, err, run } = useBusy()
  if (!open) {
    return (
      <div className="row no-print" style={{ marginTop: 12 }}>
        <span className="muted small">{requestedAt ? `${fmtDateTime(requestedAt)}에 수정 요청을 보냈습니다. 공급자가 고치면 이 링크에서 바로 볼 수 있어요.` : '금액이나 범위를 조정하고 싶으신가요?'}</span>
        <span className="spacer" />
        <button className="btn btn-ghost btn-sm" onClick={() => setOpen(true)}>{requestedAt ? '다시 요청하기' : '수정 요청하기'}</button>
      </div>
    )
  }
  return (
    <form className="card card-pad no-print" style={{ marginTop: 12 }}
      onSubmit={(e) => { e.preventDefault(); run(async () => { onSent(await pubPost<PublicQuote>(`/public/quotes/${token}/request-change`, token, { name, message })); setOpen(false); setMessage('') }) }}>
      <h2>수정 요청</h2>
      <div className="field"><label htmlFor="rq-name">이름</label><input id="rq-name" className="input" value={name} onChange={(e) => setName(e.target.value)} required maxLength={100} /></div>
      <div className="field"><label htmlFor="rq-msg">요청 내용</label><textarea id="rq-msg" className="input" rows={4} value={message} onChange={(e) => setMessage(e.target.value)} required maxLength={2000} placeholder="예) 2차 수정은 빼고 다시 견적 부탁드립니다." /></div>
      <div className="row"><span className="spacer" /><button type="button" className="btn btn-ghost btn-sm" onClick={() => setOpen(false)}>취소</button>
        <button className="btn btn-primary btn-sm" disabled={busy || !name.trim() || !message.trim()}>{busy ? '보내는 중…' : '요청 보내기'}</button></div>
      <ErrorBox msg={err} />
    </form>
  )
}

export function PublicQuotePage() {
  const token = useParams().token!
  const { data: q, setData, error, loading, reload, needPin } = usePublic<PublicQuote>(`/public/quotes/${token}`, token)
  if (needPin) return <Shell><PinForm token={token} message={error} onSubmit={reload} /></Shell>
  if (loading && !q) return <Shell><Loading /></Shell>
  if (!q) return <Shell><ErrorBox msg={error} /></Shell>
  const expired = !!q.valid_until && q.valid_until < todayISO()
  return (
    <Shell provider={q.provider}>
      {q.status === 'accepted' && (
        <div className="notice-ok no-print" style={{ marginBottom: 16 }}>
          ✓ {q.accepted_by ? `${q.accepted_by}님이 ${fmtDateTime(q.accepted_at)}에 승인했습니다.` : '승인된 견적서입니다.'}
        </div>
      )}
      {q.changes && <QuoteChanges changes={q.changes} viewer="client" />}
      <article className="doc">
        <div className="doc-head">
          <div><h1>견 적 서</h1><div className="doc-no">No. {q.number}</div></div>
          <div className="right small"><div>발행일 {fmtDate(q.issue_date)}</div><div className="muted">유효기간 {fmtDate(q.valid_until)}</div></div>
        </div>
        <div className="doc-parties">
          <div><h3>수신</h3><div className="name">{q.client.company || q.client.name} 귀하</div></div>
          <ProviderBox p={q.provider} />
        </div>
        <div className="doc-total"><span>{q.title} <span className="muted small">({taxNote(q.tax_mode)})</span></span><strong>{won(q.total)}</strong></div>
        <table>
          <thead><tr><th>내용</th><th className="num">수량</th><th className="num">단가</th><th className="num">금액</th></tr></thead>
          <tbody>{q.items.map((it, i) => <tr key={i}><td>{it.description}</td><td className="num">{it.quantity}</td><td className="num">{won(it.unit_price)}</td><td className="num">{won(it.quantity * it.unit_price)}</td></tr>)}</tbody>
        </table>
        <div className="totals">
          <div><span className="muted">공급가액</span><span>{won(q.subtotal)}</span></div>
          {q.tax_mode === 'vat' && <div><span className="muted">부가세</span><span>{won(q.vat)}</span></div>}
          {q.tax_mode === 'withholding' && <div><span className="muted">원천징수 3.3%</span><span>−{won(q.withholding)}</span></div>}
          <div className="grand"><span>{q.tax_mode === 'withholding' ? '실지급액' : '합계'}</span><span>{won(q.total)}</span></div>
        </div>
        {q.notes && <div style={{ marginTop: 24 }}><h3 style={{ marginBottom: 6 }}>비고</h3><div className="doc-body muted">{q.notes}</div></div>}
        <ConsentRecord action="승인" by={q.accepted_by} at={q.accepted_at} ip={q.accepted_ip} version={q.accepted_version ?? q.version} />
      </article>
      {q.status !== 'accepted' && q.status !== 'rejected' && (
        expired
          ? <div className="error" style={{ marginTop: 16 }}>유효기간이 지난 견적서입니다. 공급자에게 다시 요청해 주세요.</div>
          : <>
              <SignForm action="승인" onStale={reload}
                onSubmit={async (name) => setData(await pubPost<PublicQuote>(`/public/quotes/${token}/accept`, token, { name, agree: true, version: q.version }))} />
              <ChangeRequest token={token} requestedAt={q.change_requested_at} onSent={setData} />
            </>
      )}
    </Shell>
  )
}

export function PublicContractPage() {
  const token = useParams().token!
  const { data: c, setData, error, loading, reload, needPin } = usePublic<PublicContract>(`/public/contracts/${token}`, token)
  if (needPin) return <Shell><PinForm token={token} message={error} onSubmit={reload} /></Shell>
  if (loading && !c) return <Shell><Loading /></Shell>
  if (!c) return <Shell><ErrorBox msg={error} /></Shell>
  return (
    <Shell provider={c.provider}>
      {c.status === 'signed' && (
        <div className="notice-ok no-print" style={{ marginBottom: 16 }}>
          ✓ {c.signed_by ? `${c.signed_by}님이 ${fmtDateTime(c.signed_at_time)}에 서명했습니다.` : '서명이 완료된 계약서입니다.'}
        </div>
      )}
      {c.parent_title && (
        <div className="notice no-print" style={{ marginBottom: 16 }}>
          {c.parent_signed_at ? `${fmtDate(c.parent_signed_at)}에 서명한 ` : ''}「{c.parent_title}」 계약의 <strong>변경 계약서</strong>입니다. 여기 적힌 부분만 바뀌고, 나머지는 원계약을 따릅니다.
        </div>
      )}
      <article className="doc">
        <div className="doc-head">
          <div><h1>{c.parent_title ? '변 경 계 약 서' : '용 역 계 약 서'}</h1><div className="doc-no">{c.title}</div></div>
          <div className="right small">
            {(c.start_date || c.end_date) && <div>계약 기간 {fmtDate(c.start_date)} ~ {fmtDate(c.end_date)}</div>}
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
            <div className="name">{c.provider.name}</div>
            <div className="muted small">
              {c.provider.business_number && <>사업자번호 {c.provider.business_number}<br /></>}
              {c.provider.phone} {c.provider.email}
            </div>
          </div>
        </div>
        <div className="doc-total"><span>계약 금액</span><strong>{won(c.amount)}</strong></div>
        <div className="doc-body">{c.body}</div>
        <div className="doc-sign">
          <div><strong>갑</strong> {c.client.company || c.client.name}<br />{c.signed_by ? `${c.signed_by} (전자 동의)` : '(서명 또는 인)'}</div>
          <div><strong>을</strong> {c.provider.name}<br />{c.shared_at ? `(공유 시 동의 · ${fmtDateTime(c.shared_at)})` : '(서명 또는 인)'}</div>
        </div>
        <ConsentRecord action="서명" by={c.signed_by} at={c.signed_at_time} ip={c.signer_ip} version={c.signed_version ?? c.version}
          providerName={c.provider.name} sharedAt={c.shared_at} />
      </article>
      {(c.status === 'draft' || c.status === 'sent') && (
        <SignForm action="서명" onStale={reload}
          onSubmit={async (name) => setData(await pubPost<PublicContract>(`/public/contracts/${token}/sign`, token, { name, agree: true, version: c.version }))} />
      )}
      {c.status === 'cancelled' && <div className="error" style={{ marginTop: 16 }}>해지된 계약서입니다.</div>}
    </Shell>
  )
}

export function PublicInvoicePage() {
  const token = useParams().token!
  const { data: inv, setData, error, loading, reload, needPin } = usePublic<PublicInvoice>(`/public/invoices/${token}`, token)
  const [copied, setCopied] = useState(false)
  if (needPin) return <Shell><PinForm token={token} message={error} onSubmit={reload} /></Shell>
  if (loading && !inv) return <Shell><Loading /></Shell>
  if (!inv) return <Shell><ErrorBox msg={error} /></Shell>
  const account = inv.provider.bank_account
  const copy = async () => { await navigator.clipboard.writeText(account); setCopied(true); setTimeout(() => setCopied(false), 1500) }
  const overdue = inv.status === 'overdue'
  const cancelled = inv.status === 'cancelled'
  return (
    <Shell provider={inv.provider}>
      {cancelled && (
        <div className="error no-print" style={{ marginBottom: 16 }}>
          취소된 청구서입니다{inv.cancel_reason ? ` — “${inv.cancel_reason}”` : ''}. 입금하지 않으셔도 됩니다. 궁금한 점은 보내신 분께 문의해 주세요.
        </div>
      )}
      {inv.balance <= 0 && !cancelled && <div className="notice-ok no-print" style={{ marginBottom: 16 }}>✓ 입금이 모두 확인된 청구서입니다. 감사합니다.</div>}
      {inv.pending_claim && inv.balance > 0 && (
        <div className="notice-ok no-print" style={{ marginBottom: 16 }}>
          ✓ {fmtDateTime(inv.pending_claim.created_at)}에 입금 알림({won(inv.pending_claim.amount)}, 입금자 {inv.pending_claim.payer_name})을 보냈어요. 공급자가 통장에서 확인하면 반영됩니다.
        </div>
      )}
      <article className="doc">
        <div className="doc-head">
          <div><h1>청 구 서</h1><div className="doc-no">No. {inv.number}</div></div>
          <div className="right small">
            <div>발행일 {fmtDate(inv.issue_date)}</div>
            <div className={overdue ? 'expired-mark' : ''}><strong>지급 기한 {fmtDate(inv.due_date)}</strong>{overdue && ' (지남)'}</div>
          </div>
        </div>
        <div className="doc-parties">
          <div><h3>수신</h3><div className="name">{inv.client.company || inv.client.name} 귀하</div></div>
          <ProviderBox p={inv.provider} />
        </div>
        <div className="doc-total"><span>{inv.title}{inv.tax_mode && <span className="muted small"> ({taxNote(inv.tax_mode)})</span>}</span><strong>{won(inv.amount)}</strong></div>
        <div className="totals">
          <div><span className="muted">청구 금액</span><span>{won(inv.amount)}</span></div>
          {inv.paid_amount > 0 && <div><span className="muted">입금 확인</span><span>−{won(inv.paid_amount)}</span></div>}
          <div className="grand"><span>남은 금액</span><span>{won(inv.balance)}</span></div>
        </div>
        {account && inv.balance > 0 && (
          <div className="card card-pad row tint" style={{ marginTop: 20 }}>
            <div><div className="muted small">입금 계좌</div><strong style={{ fontSize: 17 }}>{account}</strong></div>
            <span className="spacer" />
            <button className="btn btn-primary btn-sm no-print" onClick={copy}>{copied ? '복사됨' : '계좌 복사'}</button>
          </div>
        )}
        {inv.memo && <div style={{ marginTop: 20 }}><h3 style={{ marginBottom: 6 }}>메모</h3><div className="doc-body muted">{inv.memo}</div></div>}
      </article>
      {inv.balance > 0 && !inv.pending_claim && inv.last_dismissed && (
        <div className="error no-print" style={{ marginTop: 16 }}>
          {fmtDateTime(inv.last_dismissed.created_at)}에 보내신 입금 알림({won(inv.last_dismissed.amount)}, 입금자 {inv.last_dismissed.payer_name})을
          공급자가 통장에서 찾지 못했어요{inv.last_dismissed.note ? ` — “${inv.last_dismissed.note}”` : ''}. 입금자명과 날짜를 확인해 다시 알려주세요.
        </div>
      )}
      {inv.balance > 0 && !inv.pending_claim && <ClaimForm token={token} inv={inv} onSent={setData} />}
    </Shell>
  )
}

function ClaimForm({ token, inv, onSent }: { token: string; inv: PublicInvoice; onSent: (i: PublicInvoice) => void }) {
  const [open, setOpen] = useState(false)
  const [payer, setPayer] = useState('')
  const [amount, setAmount] = useState(inv.balance)
  const [paidOn, setPaidOn] = useState(todayISO())
  const { busy, err, run } = useBusy()
  if (!open) {
    return (
      <div className="card card-pad row no-print" style={{ marginTop: 16 }}>
        <span className="muted small">입금하셨나요? 알려주시면 공급자가 바로 확인합니다.</span>
        <span className="spacer" />
        <button className="btn btn-primary" onClick={() => setOpen(true)}>입금했어요</button>
      </div>
    )
  }
  return (
    <form className="card card-pad no-print sign-form" style={{ marginTop: 16 }}
      onSubmit={(e) => { e.preventDefault(); run(async () => onSent(await pubPost<PublicInvoice>(`/public/invoices/${token}/claim`, token, { payer_name: payer, amount, paid_on: paidOn }))) }}>
      <h2>입금 알리기</h2>
      <div className="form-grid">
        <div className="field"><label htmlFor="payer">입금자명 (통장에 찍힌 이름)</label><input id="payer" className="input" value={payer} onChange={(e) => setPayer(e.target.value)} required maxLength={100} /></div>
        <div className="field"><label htmlFor="paid-on">입금한 날</label><input id="paid-on" type="date" className="input" min={inv.issue_date} max={todayISO()} value={paidOn} onChange={(e) => setPaidOn(e.target.value)} required /></div>
        <div className="field"><label htmlFor="amt">금액 (원)</label><input id="amt" type="number" className="input" min={1} max={inv.balance} value={amount} onChange={(e) => setAmount(Number(e.target.value))} required /></div>
      </div>
      <div className="row" style={{ marginTop: 12 }}><span className="spacer" />
        <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)}>취소</button>
        <button className="btn btn-primary" disabled={busy || !payer.trim() || amount < 1}>{busy ? '보내는 중…' : '알리기'}</button></div>
      <ErrorBox msg={err} />
    </form>
  )
}
