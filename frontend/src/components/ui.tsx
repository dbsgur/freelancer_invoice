import { useState } from 'react'
import { createPortal } from 'react-dom'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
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
  partial: ['부분 입금', 'b-amber'],
  paid: ['입금 완료', 'b-green'],
  overdue: ['연체', 'b-red'],
  cancelled: ['취소', 'b-gray'],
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

/** body 바로 아래에 띄운다 — 유리 카드(backdrop-filter) 안에서 열면 fixed 배경이 카드 안에 갇히기 때문 */
export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return createPortal(
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-label={title}>
        <h2>{title}</h2>
        {children}
      </div>
    </div>,
    document.body,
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

/** backend/app/transitions.py 와 같은 표. 드롭다운에 갈 수 있는 상태만 보여준다. */
export const QUOTE_NEXT: Record<QuoteStatus, QuoteStatus[]> = {
  draft: ['sent', 'accepted', 'rejected'],
  sent: ['draft', 'accepted', 'rejected'],
  rejected: ['draft'],
  accepted: [],
}
export const CONTRACT_NEXT: Record<ContractStatus, ContractStatus[]> = {
  draft: ['sent', 'signed', 'cancelled'],
  sent: ['draft', 'signed', 'cancelled'],
  signed: ['cancelled'],
  cancelled: [],
}

/** 버튼 연타로 같은 요청이 두 번 가지 않게: busy 동안 disabled. */
export function useBusy() {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const run = async (fn: () => Promise<void>) => {
    if (busy) return
    setBusy(true)
    setErr(null)
    try {
      await fn()
    } catch (e) {
      setErr(e instanceof Error ? e.message : '실패했습니다.')
    } finally {
      setBusy(false)
    }
  }
  return { busy, err, setErr, run }
}

/** 프로 전용 기능 앞에 붙는 금색 안내. */
export function ProLock({ children }: { children: ReactNode }) {
  return (
    <div className="notice row">
      <span className="pro-chip">PRO</span>
      <span>{children}</span>
      <span className="spacer" />
      <Link to="/settings" className="btn btn-gold btn-sm">업그레이드</Link>
    </div>
  )
}

/** 서버 시각(UTC)을 한국 시간으로. 시간대 표기가 없는 값도 UTC로 본다. */
export const fmtDateTime = (iso: string | null) => {
  if (!iso) return '—'
  const s = /[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`
  return new Date(s).toLocaleString('ko-KR', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Seoul' })
}

/** 전자 동의 기록: 누가·언제·어디서·어느 버전에 동의했는지. 문서 하단(인쇄 포함)에 붙인다. */
export function ConsentRecord({ action, by, at, ip, version, providerName, sharedAt }: {
  action: '승인' | '서명'; by: string | null; at: string | null; ip: string | null; version: string
  providerName?: string; sharedAt?: string | null
}) {
  if (!by) return null
  return (
    <div className="consent">
      <h3>전자 동의 기록</h3>
      <table>
        <tbody>
          {providerName && sharedAt && <tr><th>을 (공급자)</th><td>{providerName} · 공유 시 동의 · {fmtDateTime(sharedAt)}</td></tr>}
          <tr><th>{action}자</th><td>{by}</td></tr>
          <tr><th>{action} 일시</th><td>{fmtDateTime(at)} (한국 시간)</td></tr>
          <tr><th>접속 IP</th><td>{ip || '기록 없음'}</td></tr>
          <tr><th>문서 버전</th><td className="mono">{version}</td></tr>
        </tbody>
      </table>
      <p className="muted small">위 버전과 다른 내용은 {action}된 문서가 아닙니다. 버전은 문서 내용으로 계산한 고유값입니다.</p>
    </div>
  )
}

/** 목록 위 검색창 + 상태 칩. 목록은 화면에서 거른다 (1인 사용자 규모). */
export function ListFilter<K extends string>({ q, onQ, chips, value, onChange, placeholder }: {
  q: string; onQ: (q: string) => void; placeholder: string
  chips?: { key: K; label: string; count?: number }[]; value?: K; onChange?: (k: K) => void
}) {
  return (
    <div className="row list-filter" style={{ marginBottom: 14 }}>
      {chips?.map((c) => (
        <button key={c.key} className={`btn btn-sm ${value === c.key ? 'btn-primary' : 'btn-ghost'}`} onClick={() => onChange?.(c.key)}>
          {c.label}{c.count != null && <span className="chip-count">{c.count}</span>}
        </button>
      ))}
      <span className="spacer" />
      <input className="input" type="search" value={q} onChange={(e) => onQ(e.target.value)} placeholder={placeholder}
        aria-label="검색" style={{ width: 240, height: 34 }} />
    </div>
  )
}

/** 공백으로 나눈 낱말이 모두 들어 있으면 통과 (대소문자 무시). */
export const matches = (q: string, ...fields: (string | null | undefined)[]) => {
  const hay = fields.filter(Boolean).join(' ').toLowerCase()
  return q.trim().toLowerCase().split(/\s+/).every((w) => hay.includes(w))
}
