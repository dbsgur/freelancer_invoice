import { useState } from 'react'
import { del, post } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, ProLock, fmtDateTime, useBusy } from './ui'

type Props = {
  kind: 'quote' | 'contract' | 'invoice'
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
