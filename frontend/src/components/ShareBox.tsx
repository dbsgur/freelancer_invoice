import { useState } from 'react'
import { del, post, put } from '../api'
import { useAuth } from '../auth'
import { fmtDate, todayISO } from '../format'
import type { ShareFields } from '../types'
import { ErrorBox, ProLock, fmtDateTime, useBusy } from './ui'

type Props = {
  kind: 'quote' | 'contract' | 'invoice'
  id: number
  title: string
  token: string | null
  /** 만료일 · 비밀번호 */
  share: ShareFields
  /** 고객이 승인·서명한 기록 */
  doneBy: string | null
  doneAt: string | null
  disabled?: string // 공유할 수 없는 이유
  onChange: (updated: unknown) => void
}

/** 고객 공유 링크: 로그인 없이 보기 + 견적 승인 / 계약 서명 */
export default function ShareBox({ kind, id, title, token, share, doneBy, doneAt, disabled, onChange }: Props) {
  const { user } = useAuth()
  const { busy, err, run } = useBusy()
  const [copied, setCopied] = useState<'' | 'url' | 'msg'>('')
  const base = { quote: 'quotes', contract: 'contracts', invoice: 'invoices' }[kind]
  const url = token ? `${location.origin}/s/${kind[0]}/${token}` : ''
  const action = { quote: '승인', contract: '서명', invoice: '입금 알림' }[kind]

  const doc = { quote: '견적서', contract: '계약서', invoice: '청구서' }[kind]
  const sender = user?.business_name || user?.name || ''
  const message = kind === 'invoice'
    ? `안녕하세요, ${sender}입니다.\n"${title}" 청구서를 보내드립니다.\n아래 링크에서 청구 금액과 입금 계좌를 확인하실 수 있고, 입금하신 뒤 '입금했어요'를 눌러 주시면 바로 확인하겠습니다.\n\n${url}`
    : `안녕하세요, ${sender}입니다.\n"${title}" ${doc}를 보내드립니다.\n아래 링크에서 로그인 없이 내용을 확인하시고, 괜찮으시면 이름을 입력해 ${action}해 주세요.${kind === 'quote' ? '\n조정이 필요하면 같은 화면에서 수정 요청을 남기실 수 있습니다.' : ''}\n\n${url}`
  const copy = async (what: 'url' | 'msg') => {
    await navigator.clipboard.writeText(what === 'url' ? url : message)
    setCopied(what)
    setTimeout(() => setCopied(''), 1500)
  }

  return (
    <div className="card card-pad no-print">
      <div className="section-title" style={{ marginBottom: 10 }}>
        <h3>고객 공유 링크 <span className="pro-chip" style={{ marginLeft: 6 }}>PRO</span></h3>
        {doneBy && <span className="badge b-green">{doneBy}님이 {action} · {fmtDateTime(doneAt)}</span>}
      </div>
      {user?.plan !== 'pro' ? (
        <ProLock>{kind === 'invoice' ? '고객이 청구 금액·계좌를 확인하고 "입금했어요"를 누를 수 있는 링크를 보내세요.' : `고객이 로그인 없이 ${kind === 'quote' ? '견적서를 보고 승인' : '계약서를 보고 서명'}할 수 있는 링크를 보내세요.`}</ProLock>
      ) : token ? (
        <div className="row">
          <input className="input" readOnly value={url} onFocus={(e) => e.target.select()} style={{ flex: 1, minWidth: 240 }} />
          <button className="btn btn-primary btn-sm" onClick={() => copy('msg')} title={message}>{copied === 'msg' ? '복사됨' : '안내 문구 복사'}</button>
          <button className="btn btn-ghost btn-sm" onClick={() => copy('url')}>{copied === 'url' ? '복사됨' : '링크만'}</button>
          <a className="btn btn-ghost btn-sm" href={url} target="_blank" rel="noreferrer">미리 보기</a>
          <button className="btn btn-danger btn-sm" disabled={busy}
            onClick={() => confirm('링크를 끊으면 고객이 더 이상 열 수 없습니다. 계속할까요?') && run(async () => onChange(await del(`/${base}/${id}/share`)))}>
            링크 끊기
          </button>
          <LinkSecurity base={base} id={id} share={share} onChange={onChange} />
        </div>
      ) : (
        <div className="row">
          <span className="muted small">{disabled ?? (kind === 'invoice'
            ? '고객이 계좌번호를 복사하고, 입금한 뒤 "입금했어요"로 알려줄 수 있어요. 확인 전까지 미수금은 그대로예요.'
            : `링크를 만들면 상태가 '발송'으로 바뀌고, 고객이 이름을 입력해 ${action}할 수 있어요.`)}</span>
          <span className="spacer" />
          <button className="btn btn-primary btn-sm" disabled={busy || !!disabled}
            onClick={() => run(async () => onChange(await post(`/${base}/${id}/share`)))}>
            공유 링크 만들기
          </button>
        </div>
      )}
      <ErrorBox msg={err} />
    </div>
  )
}

/** 만료일 · 비밀번호(PIN). 비밀번호는 저장 후 다시 볼 수 없으니 고객에게 따로 알려준다. */
function LinkSecurity({ base, id, share, onChange }: { base: string; id: number; share: ShareFields; onChange: (u: unknown) => void }) {
  const [open, setOpen] = useState(false)
  const [expires, setExpires] = useState(share.share_expires_on ?? '')
  const [pin, setPin] = useState('')
  const [saved, setSaved] = useState<string | null>(null)
  const { busy, err, run } = useBusy()
  const locked = !!share.share_locked_until  // 서버가 지금 잠겨 있을 때만 준다
  const expired = !!share.share_expires_on && share.share_expires_on < todayISO()
  const summary = [
    share.share_expires_on ? `${fmtDate(share.share_expires_on)}까지${expired ? ' (지남)' : ''}` : '기한 없음',
    share.share_has_pin ? (locked ? '비밀번호 · 잠김' : '비밀번호 있음') : '비밀번호 없음',
  ].join(' · ')
  const save = (body: { expires_on: string | null; pin?: string; clear_pin?: boolean }, done: string) =>
    run(async () => { onChange(await put(`/${base}/${id}/share/settings`, body)); setPin(''); setSaved(done); setTimeout(() => setSaved(null), 4000) })

  return (
    <div style={{ flexBasis: '100%' }}>
      <button type="button" className="btn btn-link small" onClick={() => setOpen(!open)}>
        🔒 링크 보안: <span className={expired || locked ? 'expired-mark' : 'muted'}>{summary}</span> {open ? '▴' : '▾'}
      </button>
      {open && (
        <div className="share-security">
          <div className="field">
            <label htmlFor={`exp-${base}-${id}`}>이 날까지만 열림</label>
            <div className="row" style={{ gap: 6 }}>
              <input id={`exp-${base}-${id}`} type="date" className="input" style={{ width: 170 }} min={todayISO()} value={expires} onChange={(e) => setExpires(e.target.value)} />
              <button className="btn btn-ghost btn-sm" disabled={busy || expires === (share.share_expires_on ?? '')}
                onClick={() => save({ expires_on: expires || null }, expires ? '만료일을 저장했어요.' : '만료일을 없앴어요.')}>저장</button>
              {share.share_expires_on && <button className="btn btn-link small" disabled={busy} onClick={() => { setExpires(''); save({ expires_on: null }, '만료일을 없앴어요.') }}>없애기</button>}
            </div>
          </div>
          <div className="field">
            <label htmlFor={`pin-${base}-${id}`}>비밀번호 (숫자·영문 4~12자)</label>
            <div className="row" style={{ gap: 6 }}>
              <input id={`pin-${base}-${id}`} className="input" style={{ width: 170 }} value={pin} maxLength={12} autoComplete="off"
                placeholder={share.share_has_pin ? '새 비밀번호' : '예: 사업자번호 뒤 4자리'} onChange={(e) => setPin(e.target.value.replace(/[^0-9A-Za-z]/g, ''))} />
              <button className="btn btn-ghost btn-sm" disabled={busy || pin.length < 4}
                onClick={() => save({ expires_on: share.share_expires_on, pin }, `비밀번호 "${pin}"을(를) 걸었어요. 저장 후에는 다시 볼 수 없으니 고객에게 따로 알려 주세요.`)}>
                {share.share_has_pin ? '바꾸기' : '걸기'}
              </button>
              {share.share_has_pin && <button className="btn btn-link small" disabled={busy}
                onClick={() => save({ expires_on: share.share_expires_on, clear_pin: true }, '비밀번호를 풀었어요.')}>풀기</button>}
            </div>
            {locked && <span className="expired-mark">비밀번호를 여러 번 틀려 잠깐 잠겼어요. 새 비밀번호를 걸면 바로 풀려요.</span>}
          </div>
          <p className="muted small" style={{ margin: 0, gridColumn: '1 / -1' }}>
            비밀번호는 링크와 다른 경로(전화·문자)로 알려 주세요. 5번 틀리면 15분 동안 잠깁니다.
          </p>
          {saved && <div className="notice-ok" style={{ gridColumn: '1 / -1' }}>{saved}</div>}
          <div style={{ gridColumn: '1 / -1' }}><ErrorBox msg={err} /></div>
        </div>
      )}
    </div>
  )
}
