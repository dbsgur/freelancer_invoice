import type { ReactNode } from 'react'
import type { ContractStatus, InvoiceStatus, QuoteStatus } from '../types'

const QUOTE: Record<QuoteStatus, [string, string]> = {
  draft: ['작성 중', 'b-gray'],
  sent: ['발송됨', 'b-blue'],
  accepted: ['승인', 'b-green'],
  rejected: ['거절', 'b-red'],
}
const CONTRACT: Record<ContractStatus, [string, string]> = {
  draft: ['작성 중', 'b-gray'],
  sent: ['서명 대기', 'b-blue'],
  signed: ['서명 완료', 'b-green'],
  cancelled: ['해지', 'b-red'],
}
const INVOICE: Record<InvoiceStatus, [string, string]> = {
  unpaid: ['미입금', 'b-blue'],
  partial: ['부분 입금', 'b-gold'],
  paid: ['입금 완료', 'b-green'],
  overdue: ['연체', 'b-red'],
}

export const QUOTE_STATUS = QUOTE
export const CONTRACT_STATUS = CONTRACT

function Badge({ pair }: { pair: [string, string] }) {
  return <span className={`badge ${pair[1]}`}>{pair[0]}</span>
}
export const QuoteBadge = ({ s }: { s: QuoteStatus }) => <Badge pair={QUOTE[s]} />
export const ContractBadge = ({ s }: { s: ContractStatus }) => <Badge pair={CONTRACT[s]} />
export const InvoiceBadge = ({ s }: { s: InvoiceStatus }) => <Badge pair={INVOICE[s]} />

export function PageHead({ title, desc, children }: { title: string; desc?: string; children?: ReactNode }) {
  return (
    <div className="page-head no-print">
      <div>
        <h1>{title}</h1>
        {desc && <p>{desc}</p>}
      </div>
      <div className="row">{children}</div>
    </div>
  )
}

export function Empty({ title, desc, action }: { title: string; desc: string; action?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      <div>{desc}</div>
      {action}
    </div>
  )
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return (
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-label={title}>
        <h2>{title}</h2>
        {children}
      </div>
    </div>
  )
}

export function Progress({ value, max }: { value: number; max: number }) {
  const pct = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0
  return (
    <div className={`progress ${pct >= 100 ? 'done' : ''}`} title={`${pct}%`}>
      <span style={{ width: `${pct}%` }} />
    </div>
  )
}

export const Loading = () => <div className="muted" style={{ padding: 24 }}>불러오는 중…</div>
export const ErrorBox = ({ msg }: { msg: string | null }) => (msg ? <div className="error">{msg}</div> : null)
