import { useRef, useState, type FormEvent } from 'react'
import { del, download, get, post, put } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, PageHead, ProLock, useBusy } from '../components/ui'
import { todayISO, won } from '../format'
import type { ContractTemplate, Plan, User } from '../types'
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

      <AccountCard />

      <TemplateEditor isPro={user?.plan === 'pro'} />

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

/** 미리 보기용 예시 값 — 실제 계약서는 견적서 내용으로 채워진다. */
const SAMPLE: Record<string, string> = {
  의뢰인: '에이컴퍼니', 수급인: '스튜디오 하늘', 업무범위: '- 브랜드 로고 디자인 1식\n- 명함 디자인 2종',
  계약금액: '총 3,300,000원 (부가세 포함)', 입금계좌: '국민 123456-00-123456 홍길동', 계약일: '2026. 12. 14.',
  수급인사업자번호: '123-45-67890', 의뢰인연락처: '010-1234-5678 · client@example.com',
}
const ANY = /\{([^{}\n]{1,30})\}/g

function TemplateEditor({ isPro }: { isPro: boolean }) {
  const { data, setData } = useLoad(() => get<ContractTemplate>('/auth/me/contract-template'))
  const [text, setText] = useState<string | null>(null)
  const [preview, setPreview] = useState(false)
  const area = useRef<HTMLTextAreaElement>(null)
  const { busy, err, run } = useBusy()
  const [saved, setSaved] = useState(false)
  if (!data) return null
  const value = text ?? data.template
  const flash = () => { setSaved(true); setTimeout(() => setSaved(false), 2000) }
  const unknown = [...new Set([...value.matchAll(ANY)].filter((m) => !(m[1] in data.placeholders)).map((m) => m[0]))]
  const rendered = value.replace(ANY, (m, k: string) => SAMPLE[k] ?? m)

  /** 치환자를 누르면 커서 자리에 넣는다. */
  const insert = (key: string) => {
    const el = area.current
    const token = `{${key}}`
    if (!el || !isPro) return
    const [a, b] = [el.selectionStart ?? value.length, el.selectionEnd ?? value.length]
    setText(value.slice(0, a) + token + value.slice(b))
    requestAnimationFrame(() => { el.focus(); el.setSelectionRange(a + token.length, a + token.length) })
  }

  return (
    <div className="card card-pad">
      <div className="section-title">
        <h2>계약서 기본 조항 <span className="pro-chip" style={{ marginLeft: 6 }}>PRO</span></h2>
        {saved ? <span className="badge b-green">저장했습니다</span> : data.is_custom && <span className="badge b-blue">직접 편집함</span>}
      </div>
      {!isPro && data.has_saved && (
        <div className="notice" style={{ marginBottom: 12 }}>
          직접 고친 조항이 저장돼 있지만, 지금은 무료 플랜이라 <strong>새 계약서에는 기본 조항이 들어가요</strong>. 프로로 돌아오면 저장한 조항이 다시 적용됩니다.
        </div>
      )}
      {!isPro && <div style={{ marginBottom: 12 }}><ProLock>검수 기간·무상 수정 횟수·저작권 조건을 내 방식대로 바꿔 두면, 견적서에서 만드는 모든 계약서에 적용돼요.</ProLock></div>}
      <p className="muted small" style={{ margin: 0 }}>
        치환자 — {isPro ? '누르면 커서 위치에 들어가요. ' : ''}견적서 내용으로 자동으로 채워지며, 이미 만든 계약서에는 적용되지 않아요.
      </p>
      <div className="placeholder-chips">
        {Object.entries(data.placeholders).map(([k, v]) => (
          <button type="button" key={k} className="btn btn-ghost btn-sm" title={v} onClick={() => insert(k)} disabled={!isPro}><code>{`{${k}}`}</code></button>
        ))}
      </div>
      <div className="row" style={{ marginBottom: 8 }}>
        <button type="button" className={`btn btn-sm ${!preview ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setPreview(false)}>편집</button>
        <button type="button" className={`btn btn-sm ${preview ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setPreview(true)}>예시로 미리 보기</button>
      </div>
      {preview
        ? <div className="tpl-preview">{rendered}</div>
        : <textarea ref={area} className="input" rows={14} value={value} readOnly={!isPro} onChange={(e) => setText(e.target.value)} />}
      {unknown.length > 0 && (
        <div className="notice" style={{ marginTop: 8 }}>치환자가 아닌 중괄호: {unknown.join(' ')} — 계약서에 글자 그대로 찍혀요. 치환자 오타라면 위 목록의 이름과 똑같이 고쳐 주세요.</div>
      )}
      <ErrorBox msg={err} />
      {isPro && (
        <div className="row" style={{ marginTop: 12 }}>
          <button className="btn btn-ghost" disabled={busy || (!data.has_saved && text === null)}
            onClick={() => confirm('기본 조항으로 되돌릴까요?') && run(async () => { setData(await del<ContractTemplate>('/auth/me/contract-template')); setText(null); flash() })}>
            기본값으로 되돌리기
          </button>
          <span className="spacer" />
          <button className="btn btn-primary" disabled={busy || text === null || text === data.template}
            onClick={() => run(async () => { setData(await put<ContractTemplate>('/auth/me/contract-template', { template: value })); setText(null); flash() })}>
            조항 저장
          </button>
        </div>
      )}
    </div>
  )
}

/** 알림 메일 · 비밀번호 변경 · 내 데이터 내보내기 */
function AccountCard() {
  const { user, setUser, acceptToken } = useAuth()
  const notify = useBusy()
  const pw = useBusy()
  const exp = useBusy()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [pwDone, setPwDone] = useState(false)
  if (!user) return null

  const toggleNotify = (on: boolean) => notify.run(async () => {
    const { name, business_name, business_number, phone, bank_account } = user  // 저장된 정보 그대로, 알림만 바꾼다
    setUser(await put<User>('/auth/me', { name, business_name, business_number, phone, bank_account, notify_email: on }))
  })
  const changePw = (e: FormEvent) => {
    e.preventDefault()
    pw.run(async () => {
      const { access_token } = await put<{ access_token: string }>('/auth/me/password', { current_password: current, new_password: next })
      await acceptToken(access_token)
      setCurrent(''); setNext(''); setPwDone(true); setTimeout(() => setPwDone(false), 4000)
    })
  }

  return (
    <div className="card card-pad">
      <div className="section-title"><h2>알림 · 계정</h2></div>
      <label className="check">
        <input type="checkbox" checked={user.notify_email} disabled={notify.busy} onChange={(e) => toggleNotify(e.target.checked)} />
        <span><strong>고객 응답을 메일로 받기</strong> <span className="muted small">— 견적 승인·수정 요청·계약 서명·"입금했어요"를 {user.email}로 알려드려요</span></span>
      </label>
      <ErrorBox msg={notify.err} />

      <form onSubmit={changePw} style={{ marginTop: 22 }}>
        <h3 style={{ marginBottom: 10 }}>비밀번호 변경 {pwDone && <span className="badge b-green">바꿨어요 · 다른 기기는 로그아웃됐어요</span>}</h3>
        <div className="form-grid">
          <div className="field"><label htmlFor="pw-cur">현재 비밀번호</label>
            <input id="pw-cur" type="password" className="input" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required /></div>
          <div className="field"><label htmlFor="pw-new">새 비밀번호 (8자 이상)</label>
            <input id="pw-new" type="password" className="input" autoComplete="new-password" minLength={8} value={next} onChange={(e) => setNext(e.target.value)} required /></div>
        </div>
        <ErrorBox msg={pw.err} />
        <div className="row" style={{ marginTop: 12 }}>
          <span className="muted small">바꾸면 이 기기를 뺀 다른 기기의 로그인은 끊겨요.</span><span className="spacer" />
          <button className="btn btn-ghost" disabled={pw.busy || !current || next.length < 8}>비밀번호 변경</button>
        </div>
      </form>

      <div className="row" style={{ marginTop: 22 }}>
        <div>
          <h3 style={{ margin: 0 }}>내 데이터 내보내기</h3>
          <span className="muted small">거래처·견적·계약·청구·입금 기록 전부를 JSON 파일 하나로 받아요. 요금제와 상관없이 언제든 받을 수 있어요.</span>
        </div>
        <span className="spacer" />
        <button className="btn btn-ghost" disabled={exp.busy}
          onClick={() => exp.run(() => download('/auth/me/export', `랜서노트_내보내기_${todayISO().replaceAll('-', '')}.json`))}>
          {exp.busy ? '만드는 중…' : '내려받기'}
        </button>
      </div>
      <ErrorBox msg={exp.err} />
    </div>
  )
}
