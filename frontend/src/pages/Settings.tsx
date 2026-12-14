import { useState, type FormEvent } from 'react'
import { get, post, put } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, PageHead, useBusy } from '../components/ui'
import { won } from '../format'
import type { Plan, User } from '../types'
import { useLoad } from '../useLoad'

export default function Settings() {
  const { user, setUser } = useAuth()
  const { data: plans } = useLoad(() => get<Plan[]>('/billing/plans'))
  const [form, setForm] = useState({
    name: user?.name ?? '', business_name: user?.business_name ?? '', business_number: user?.business_number ?? '',
    phone: user?.phone ?? '', bank_account: user?.bank_account ?? '',
  })
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const save = async (e: FormEvent) => {
    e.preventDefault()
    setErr(null)
    try {
      setUser(await put<User>('/auth/me', form))
      setMsg('저장했습니다.')
      setTimeout(() => setMsg(null), 2000)
    } catch (e) { setErr(e instanceof Error ? e.message : '실패') }
  }

  const planOp = useBusy()
  const changePlan = (plan: 'free' | 'pro') => planOp.run(async () => setUser(await post<User>('/billing/plan', { plan })))
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }))

  return (
    <>
      <PageHead title="설정·요금제" desc="견적서·계약서에 들어갈 내 정보와 요금제를 관리합니다." />
      <form className="card card-pad" onSubmit={save}>
        <div className="section-title"><h2>내 사업자 정보</h2>{msg && <span className="badge b-green">{msg}</span>}</div>
        <ErrorBox msg={err} />
        <div className="form-grid">
          <div className="field"><label>이름</label><input className="input" value={form.name} onChange={set('name')} required /></div>
          <div className="field"><label>상호 (활동명)</label><input className="input" value={form.business_name} onChange={set('business_name')} placeholder="예: 스튜디오 하늘" /></div>
          <div className="field"><label>사업자등록번호</label><input className="input" value={form.business_number} onChange={set('business_number')} placeholder="없으면 비워두세요" /></div>
          <div className="field"><label>연락처</label><input className="input" value={form.phone} onChange={set('phone')} /></div>
          <div className="field full"><label>입금 계좌</label><input className="input" value={form.bank_account} onChange={set('bank_account')} placeholder="예: 국민 123456-00-123456 홍길동" /></div>
        </div>
        <div className="row" style={{ marginTop: 16 }}><span className="spacer" /><button className="btn btn-primary">저장</button></div>
      </form>

      <div className="card card-pad">
        <div className="section-title"><h2>요금제</h2></div>
        <div className="plans">
          {plans?.map((p) => {
            const current = user?.plan === p.id
            const isPro = p.id === 'pro'
            return (
              <div key={p.id} className={`card plan ${isPro ? 'pro' : ''}`}>
                <div className="row">
                  <h3>{p.name}</h3>
                  {isPro && <span className="pro-chip">PRO</span>}
                  <span className="spacer" />
                  {current && <span className="badge b-blue">현재 플랜</span>}
                </div>
                <div className="price">{p.price_monthly ? won(p.price_monthly) : '0원'}<small> / 월</small></div>
                <ul>{p.features.map((f) => <li key={f}>{f}</li>)}</ul>
                {!current && (
                  <button className={`btn ${isPro ? 'btn-gold' : 'btn-ghost'}`} style={{ width: '100%' }} onClick={() => changePlan(p.id)} disabled={planOp.busy}>
                    {isPro ? '프로로 업그레이드' : '무료로 전환'}
                  </button>
                )}
              </div>
            )
          })}
        </div>
        <ErrorBox msg={planOp.err} />
        <p className="muted small" style={{ marginTop: 14 }}>* 데모: 결제 연동 전이라 버튼을 누르면 바로 플랜이 바뀝니다.</p>
      </div>
    </>
  )
}
