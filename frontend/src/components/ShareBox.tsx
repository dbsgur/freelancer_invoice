import { useState } from 'react'
import { del, post } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, ProLock, fmtDateTime, useBusy } from './ui'

type Props = {
  kind: 'quote' | 'contract'
  id: number
  title: string
  token: string | null
  /** 고객이 승인·서명한 기록 */
  doneBy: string | null
  doneAt: string | null
  disabled?: string // 공유할 수 없는 이유
  onChange: (updated: unknown) => void
}

/** 고객 공유 링크: 로그인 없이 보기 + 견적 승인 / 계약 서명 */
export default function ShareBox({ kind, id, title, token, doneBy, doneAt, disabled, onChange }: Props) {
  const { user } = useAuth()
  const { busy, err, run } = useBusy()
  const [copied, setCopied] = useState<'' | 'url' | 'msg'>('')
  const base = kind === 'quote' ? 'quotes' : 'contracts'
  const url = token ? `${location.origin}/s/${kind === 'quote' ? 'q' : 'c'}/${token}` : ''
  const action = kind === 'quote' ? '승인' : '서명'

  const doc = kind === 'quote' ? '견적서' : '계약서'
  const sender = user?.business_name || user?.name || ''
  const message = `안녕하세요, ${sender}입니다.\n"${title}" ${doc}를 보내드립니다.\n아래 링크에서 로그인 없이 내용을 확인하시고, 괜찮으시면 이름을 입력해 ${action}해 주세요.${kind === 'quote' ? '\n조정이 필요하면 같은 화면에서 수정 요청을 남기실 수 있습니다.' : ''}\n\n${url}`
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
        <ProLock>고객이 로그인 없이 {kind === 'quote' ? '견적서를 보고 승인' : '계약서를 보고 서명'}할 수 있는 링크를 보내세요.</ProLock>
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
        </div>
      ) : (
        <div className="row">
          <span className="muted small">{disabled ?? `링크를 만들면 상태가 '발송'으로 바뀌고, 고객이 이름을 입력해 ${action}할 수 있어요.`}</span>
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
