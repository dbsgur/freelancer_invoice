import { won } from '../format'
import type { QuoteChanges as Changes, QuoteItem } from '../types'
import { fmtDateTime } from './ui'

const TAG = { added: ['추가', 'chg-added'], removed: ['삭제', 'chg-removed'], changed: ['변경', 'chg-changed'], same: ['', ''] } as const

const line = (it: QuoteItem) => `${it.quantity} × ${won(it.unit_price)}`

/** 고객이 수정을 요청할 때 본 내용과 지금 내용 비교. viewer: 고객이 보는지(공개 링크), 공급자가 보는지 */
export default function QuoteChanges({ changes, viewer }: { changes: Changes; viewer: 'client' | 'owner' }) {
  const diffs = changes.items.filter((i) => i.change !== 'same')
  const diff = changes.total_after - changes.total_before
  return (
    <div className="changes no-print">
      <h3>{viewer === 'client' ? '요청하신 수정이 반영됐어요' : '고객이 본 내용에서 바뀐 부분'}</h3>
      {changes.message && (
        <div className="small muted">
          {changes.requested_by}님의 요청 · {fmtDateTime(changes.requested_at)} — “{changes.message}”
        </div>
      )}
      {diffs.length === 0 && changes.fields.length === 0 && changes.total_before === changes.total_after && (
        <div className="small" style={{ marginTop: 8 }}>품목·금액은 그대로이고, 거래처·공급자 정보가 바뀌었어요.</div>
      )}
      {(diffs.length > 0 || changes.fields.length > 0) && (
        <table>
          <tbody>
            {diffs.map((d, k) => (
              <tr key={k} className={TAG[d.change][1]}>
                <td><span className="chg-tag">{TAG[d.change][0]}</span></td>
                <td>{d.description}</td>
                <td className="num">
                  {d.change === 'changed' && d.before && d.after
                    ? <><span className="chg-before">{line(d.before)}</span>{line(d.after)}</>
                    : line((d.after ?? d.before)!)}
                </td>
              </tr>
            ))}
            {changes.fields.map((f) => (
              <tr key={f.label}>
                <td><span className="chg-tag">변경</span></td>
                <td>{f.label}</td>
                <td className="num"><span className="chg-before">{f.before}</span>{f.after}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {diff !== 0 && (
        <div className="row" style={{ marginTop: 10 }}>
          <span className="muted small">합계</span><span className="spacer" />
          <span className="chg-before">{won(changes.total_before)}</span>
          <strong>{won(changes.total_after)}</strong>
          <span className={`badge ${diff < 0 ? 'b-green' : 'b-amber'}`}>{diff > 0 ? '+' : ''}{won(diff)}</span>
        </div>
      )}
    </div>
  )
}
