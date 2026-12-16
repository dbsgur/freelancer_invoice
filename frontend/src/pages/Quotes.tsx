import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { get } from '../api'
import { Empty, ErrorBox, ListFilter, Loading, PageHead, QUOTE_STATUS, QuoteBadge, matches } from '../components/ui'
import { clientLabel, fmtDate, todayISO, won } from '../format'
import type { Quote, QuoteStatus } from '../types'
import { useLoad } from '../useLoad'

type Key = 'all' | 'open' | QuoteStatus

export default function Quotes() {
  const nav = useNavigate()
  const { data, error, loading } = useLoad(() => get<Quote[]>('/quotes'))
  const [q, setQ] = useState('')
  const [status, setStatus] = useState<Key>('all')
  const today = todayISO()
  const all = data ?? []
  const count = (k: Key) => all.filter((x) => k === 'all' || (k === 'open' ? x.status === 'draft' || x.status === 'sent' : x.status === k)).length
  const rows = all.filter((x) =>
    (status === 'all' || (status === 'open' ? x.status === 'draft' || x.status === 'sent' : x.status === status))
    && matches(q, x.number, x.title, x.client.name, x.client.company))
  const chips: { key: Key; label: string; count: number }[] = [
    { key: 'all', label: '전체', count: count('all') },
    { key: 'open', label: '진행 중', count: count('open') },
    ...(['accepted', 'rejected'] as QuoteStatus[]).map((s) => ({ key: s as Key, label: QUOTE_STATUS[s][0], count: count(s) })),
  ]

  return (
    <>
      <PageHead title="견적서" desc="품목을 입력하면 부가세와 합계가 자동 계산됩니다.">
        <Link to="/quotes/new" className="btn btn-primary">+ 새 견적서</Link>
      </PageHead>
      <ErrorBox msg={error} />
      {!!all.length && <ListFilter q={q} onQ={setQ} chips={chips} value={status} onChange={setStatus} placeholder="번호·제목·거래처 검색" />}
      <div className="card">
        {loading && !data ? <Loading /> : !all.length ? (
          <Empty title="아직 견적서가 없어요" desc="거래처를 등록한 뒤 첫 견적서를 만들어 보세요."
            action={<Link to="/quotes/new" className="btn btn-primary">견적서 만들기</Link>} />
        ) : !rows.length ? (
          <Empty title="조건에 맞는 견적서가 없어요" desc="검색어나 상태를 바꿔 보세요." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>번호</th><th>제목</th><th>거래처</th><th>발행일</th><th>유효기간</th><th>상태</th><th className="num">합계</th></tr></thead>
              <tbody>
                {rows.map((x) => {
                  const open = x.status === 'draft' || x.status === 'sent'
                  const expired = open && !!x.valid_until && x.valid_until < today
                  return (
                    <tr key={x.id} className="clickable" onClick={() => nav(`/quotes/${x.id}`)}>
                      <td className="mono">{x.number}</td>
                      <td><strong>{x.title}</strong></td>
                      <td>{clientLabel(x.client)}</td>
                      <td>{fmtDate(x.issue_date)}</td>
                      <td>{x.valid_until ? fmtDate(x.valid_until) : <span className="muted">—</span>}{expired && <div className="expired-mark">만료</div>}</td>
                      <td><QuoteBadge s={x.status} />{x.accepted_by && <div className="consent-mark">✓ 고객 승인</div>}{x.change_request && open && <div className="attn-mark">수정 요청</div>}</td>
                      <td className="num"><strong>{won(x.total)}</strong></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  )
}
