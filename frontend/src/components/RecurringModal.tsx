import { useState, type FormEvent } from 'react'
import { post, put } from '../api'
import type { Invoice, Recurring, TaxMode } from '../types'
import { ErrorBox, Modal, useBusy } from './ui'
import { todayISO, won } from '../format'

const month = (iso: string) => iso.slice(0, 7)
const nextMonth = (m: string) => { const [y, mm] = m.split('-').map(Number); return mm === 12 ? `${y + 1}-01` : `${y}-${String(mm + 1).padStart(2, '0')}` }
/** {월}·{년}을 그 달로 — 목록·미리보기에서 원문 대신 보여준다. */
export const titleFor = (title: string, period: string) => {
  const [y, m] = period.split('-')
  return title.replace('{년}', y).replace('{월}', `${Number(m)}월`)
}
const days = (a: string, b: string) => Math.round((Date.parse(b) - Date.parse(a)) / 86_400_000)

/** "유지보수 11월" → "유지보수 {월}" — 매달 제목에 그 달이 들어가게. */
const toTemplate = (title: string) => (/\d{1,2}월/.test(title) ? title.replace(/\d{1,2}월/, '{월}') : `${title} ({월})`)

type Props = { onClose: () => void; onSaved: (r: Recurring) => void } & (
  | { from: Invoice; rule?: undefined }
  | { rule: Recurring; from?: undefined }
)

/** 정기 청구 설정. 청구서에서 시작하면 그 청구서가 첫 회차가 된다. */
export default function RecurringModal({ from, rule, onClose, onSaved }: Props) {
  const [f, setF] = useState(() => rule ? {
    title: rule.title, amount: rule.amount, tax_mode: rule.tax_mode, memo: rule.memo, day_of_month: rule.day_of_month,
    due_days: rule.due_days, start_month: rule.start_month, end_month: rule.end_month ?? '', paused: rule.paused,
  } : {
    title: toTemplate(from!.title), amount: from!.amount, tax_mode: (from!.tax_mode ?? 'vat') as TaxMode, memo: from!.memo,
    day_of_month: Number(from!.issue_date.slice(8, 10)), due_days: Math.max(days(from!.issue_date, from!.due_date), 0),
    // 이 청구서 다음 달부터 — 옛 청구서로 시작해도 지난 달들을 몰아서 만들지 않게 이번 달보다 앞서지 않는다
    start_month: [nextMonth(month(from!.issue_date)), month(todayISO())].sort()[1], end_month: '', paused: false,
  })
  const { busy, err, run } = useBusy()
  const set = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => setF((x) => ({ ...x, [k]: v }))
  const nextTitle = titleFor(f.title, f.start_month || month(todayISO()))

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const body = { ...f, end_month: f.end_month || null, client_id: (rule ?? from)!.client.id }
    run(async () => onSaved(rule
      ? await put<Recurring>(`/recurring/${rule.id}`, body)
      : await post<Recurring>('/recurring', { ...body, from_invoice_id: from!.id })))
  }

  return (
    <Modal title={rule ? '정기 청구 수정' : '매달 반복 청구'} onClose={onClose}>
      <form onSubmit={submit} style={{ display: 'grid', gap: 14 }}>
        <ErrorBox msg={err} />
        {!rule && <p className="muted small" style={{ margin: 0 }}>이 청구서({from!.period ?? month(from!.issue_date)})는 지난 회차로 묶이고, 시작 월부터 발행일이 지나면 대시보드에서 한 번에 만들 수 있어요. 자동으로 보내지는 않아요.</p>}
        <div className="field"><label>제목 <span className="muted small">— {'{월}'}은 그 달로 바뀌어요 (예: {nextTitle})</span></label>
          <input className="input" value={f.title} onChange={(e) => set('title', e.target.value)} required maxLength={200} /></div>
        <div className="form-grid">
          <div className="field"><label>금액 (원)</label><input className="input" type="number" min={1} value={f.amount} onChange={(e) => set('amount', Number(e.target.value))} required /></div>
          <div className="field"><label>세금 방식</label>
            <select className="input" value={f.tax_mode} onChange={(e) => set('tax_mode', e.target.value as TaxMode)}>
              <option value="vat">부가세 포함</option><option value="withholding">원천징수 3.3%</option><option value="none">세금 없음</option>
            </select></div>
          <div className="field"><label>발행일 (매월)</label>
            <select className="input" value={f.day_of_month} onChange={(e) => set('day_of_month', Number(e.target.value))}>
              {Array.from({ length: 31 }, (_, i) => i + 1).map((d) => <option key={d} value={d}>{d === 31 ? '말일' : `${d}일`}</option>)}
            </select></div>
          <div className="field"><label>지급 기한</label>
            <select className="input" value={f.due_days} onChange={(e) => set('due_days', Number(e.target.value))}>
              {[...new Set([0, 7, 10, 14, 15, 30, f.due_days])].sort((a, b) => a - b).map((d) => <option key={d} value={d}>{d === 0 ? '발행일 당일' : `발행 후 ${d}일`}</option>)}
            </select></div>
          <div className="field"><label>시작 월</label><input className="input" type="month" value={f.start_month} onChange={(e) => set('start_month', e.target.value)} required /></div>
          <div className="field"><label>종료 월 (선택)</label><input className="input" type="month" min={f.start_month} value={f.end_month} onChange={(e) => set('end_month', e.target.value)} /></div>
        </div>
        {f.day_of_month > 28 && <p className="muted small" style={{ margin: 0 }}>그 날이 없는 달(2월 등)은 말일에 발행해요.</p>}
        <div className="modal-actions">
          <span className="muted small" style={{ marginRight: 'auto' }}>매달 {won(f.amount)}</span>
          <button type="button" className="btn btn-ghost" onClick={onClose}>취소</button>
          <button className="btn btn-primary" disabled={busy}>{rule ? '저장' : '반복 시작'}</button>
        </div>
      </form>
    </Modal>
  )
}
