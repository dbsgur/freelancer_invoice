import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { del, get, post, put } from '../api'
import { useAuth } from '../auth'
import { Empty, ErrorBox, ListFilter, Loading, Modal, PageHead, matches, useBusy } from '../components/ui'
import type { Client, Plan } from '../types'
import { useLoad } from '../useLoad'

const blank = { name: '', company: '', email: '', phone: '', business_number: '', memo: '' }

export default function Clients() {
  const { user } = useAuth()
  const { data, error, loading, reload } = useLoad(() => get<Client[]>('/clients'))
  const [editing, setEditing] = useState<Partial<Client> | null>(null)
  const { data: plans } = useLoad(() => get<Plan[]>('/billing/plans'))
  const freeLimit = plans?.find((p) => p.id === 'free')?.client_limit
  const [formErr, setFormErr] = useState<string | null>(null)
  const [limitHit, setLimitHit] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const rows = (data ?? []).filter((c) => matches(q, c.name, c.company, c.email, c.phone, c.memo, c.business_number))
  const { busy, run } = useBusy()

  const save = (e: FormEvent) => {
    e.preventDefault()
    if (!editing) return
    setFormErr(null)
    run(async () => { try {
      const body = { ...blank, ...editing }
      if (editing.id) await put(`/clients/${editing.id}`, body)
      else await post('/clients', body)
      setEditing(null)
      reload()
    } catch (err) {
      const msg = err instanceof Error ? err.message : '저장 실패'
      if (err && typeof err === 'object' && 'status' in err && err.status === 402) {
        setEditing(null)
        setLimitHit(msg)
      } else setFormErr(msg)
    } })
  }

  const remove = async (c: Client) => {
    if (!confirm(`'${c.name}' 거래처를 삭제할까요?`)) return
    try {
      await del(`/clients/${c.id}`)
      reload()
    } catch (err) {
      alert(err instanceof Error ? err.message : '삭제 실패')
    }
  }

  const set = (k: keyof Client) => (e: { target: { value: string } }) =>
    setEditing((p) => ({ ...p, [k]: e.target.value }))

  return (
    <>
      <PageHead title="거래처" desc="함께 일하는 고객을 관리하세요.">
        <button className="btn btn-primary" onClick={() => { setFormErr(null); setEditing({ ...blank }) }}>+ 거래처 추가</button>
      </PageHead>
      {limitHit && (
        <div className="notice row" style={{ marginBottom: 16 }}>
          <span>{limitHit}</span>
          <span className="spacer" />
          <Link to="/settings" className="btn btn-gold btn-sm">프로로 업그레이드</Link>
        </div>
      )}
      <ErrorBox msg={error} />
      {(data?.length ?? 0) > 3 && <ListFilter q={q} onQ={setQ} placeholder="이름·회사·연락처·메모 검색" />}
      <div className="card">
        {loading && !data ? <Loading /> : !data?.length ? (
          <Empty title="아직 거래처가 없어요" desc="첫 거래처를 등록하고 견적서를 만들어 보세요." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>이름</th><th>회사</th><th>연락처</th><th>메모</th><th /></tr></thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id}>
                    <td><Link to={`/clients/${c.id}`}><strong>{c.name}</strong></Link></td>
                    <td>{c.company || <span className="muted">—</span>}</td>
                    <td className="small"><div>{c.email}</div><div className="muted">{c.phone}</div></td>
                    <td className="small muted" style={{ maxWidth: 260 }}>{c.memo}</td>
                    <td className="right">
                      <div className="row" style={{ justifyContent: 'flex-end' }}>
                        <button className="btn btn-ghost btn-sm" onClick={() => { setFormErr(null); setEditing(c) }}>수정</button>
                        <button className="btn btn-danger btn-sm" onClick={() => remove(c)}>삭제</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      {user?.plan === 'free' && data && freeLimit != null && (
        <p className="muted small">무료 플랜: 거래처 {data.length}/{freeLimit}곳 사용 중</p>
      )}

      {editing && (
        <Modal title={editing.id ? '거래처 수정' : '거래처 추가'} onClose={() => setEditing(null)}>
          <form onSubmit={save}>
            <ErrorBox msg={formErr} />
            <div className="form-grid" style={{ marginTop: formErr ? 12 : 0 }}>
              <div className="field"><label>담당자 이름 *</label><input className="input" value={editing.name ?? ''} onChange={set('name')} required autoFocus /></div>
              <div className="field"><label>회사명</label><input className="input" value={editing.company ?? ''} onChange={set('company')} /></div>
              <div className="field"><label>이메일</label><input className="input" type="email" value={editing.email ?? ''} onChange={set('email')} /></div>
              <div className="field"><label>전화번호</label><input className="input" value={editing.phone ?? ''} onChange={set('phone')} /></div>
              <div className="field"><label>사업자등록번호</label><input className="input" value={editing.business_number ?? ''} onChange={set('business_number')} placeholder="000-00-00000" /></div>
              <div className="field"><label>&nbsp;</label><div className="muted small" style={{ paddingTop: 10 }}>종합소득세 CSV의 거래처 사업자번호 열에 들어가요</div></div>
              <div className="field full"><label>메모</label><textarea className="input" rows={3} value={editing.memo ?? ''} onChange={set('memo')} /></div>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn btn-ghost" onClick={() => setEditing(null)}>취소</button>
              <button className="btn btn-primary" disabled={busy}>저장</button>
            </div>
          </form>
        </Modal>
      )}
    </>
  )
}
