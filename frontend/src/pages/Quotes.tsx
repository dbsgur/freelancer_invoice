import { Link, useNavigate } from 'react-router-dom'
import { get } from '../api'
import { Empty, ErrorBox, Loading, PageHead, QuoteBadge } from '../components/ui'
import { clientLabel, fmtDate, won } from '../format'
import type { Quote } from '../types'
import { useLoad } from '../useLoad'

export default function Quotes() {
  const nav = useNavigate()
  const { data, error, loading } = useLoad(() => get<Quote[]>('/quotes'))

  return (
    <>
      <PageHead title="견적서" desc="품목을 입력하면 부가세와 합계가 자동 계산됩니다.">
        <Link to="/quotes/new" className="btn btn-primary">+ 새 견적서</Link>
      </PageHead>
      <ErrorBox msg={error} />
      <div className="card">
        {loading && !data ? <Loading /> : !data?.length ? (
          <Empty title="아직 견적서가 없어요" desc="거래처를 등록한 뒤 첫 견적서를 만들어 보세요."
            action={<Link to="/quotes/new" className="btn btn-primary">견적서 만들기</Link>} />
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>번호</th><th>제목</th><th>거래처</th><th>발행일</th><th>상태</th><th className="num">합계</th></tr></thead>
              <tbody>
                {data.map((q) => (
                  <tr key={q.id} className="clickable" onClick={() => nav(`/quotes/${q.id}`)}>
                    <td className="mono">{q.number}</td>
                    <td><strong>{q.title}</strong></td>
                    <td>{clientLabel(q.client)}</td>
                    <td>{fmtDate(q.issue_date)}</td>
                    <td><QuoteBadge s={q.status} />{q.accepted_by && <div className="consent-mark">✓ 고객 승인</div>}{q.change_request && q.status !== 'accepted' && <div className="consent-mark">수정 요청</div>}</td>
                    <td className="num"><strong>{won(q.total)}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  )
}
