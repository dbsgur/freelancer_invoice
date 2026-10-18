import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { post } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, useBusy } from '../components/ui'

export default function AuthPage({ mode }: { mode: 'login' | 'signup' }) {
  const { login, signup } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const isSignup = mode === 'signup'

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (isSignup) await signup(email, password, name)
      else await login(email, password)
    } catch (err) {
      setError(err instanceof Error ? err.message : '실패했습니다.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout>
        <form onSubmit={submit}>
          <h2>{isSignup ? '무료로 시작하기' : '로그인'}</h2>
          <ErrorBox msg={error} />
          {isSignup && (
            <div className="field">
              <label htmlFor="name">이름</label>
              <input id="name" className="input" value={name} onChange={(e) => setName(e.target.value)} required />
            </div>
          )}
          <div className="field">
            <label htmlFor="email">이메일</label>
            <input id="email" type="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor="pw">비밀번호</label>
            <input id="pw" type="password" className="input" minLength={isSignup ? 8 : undefined} value={password} onChange={(e) => setPassword(e.target.value)} required />
            {isSignup ? <span className="muted small">8자 이상</span> : <Link to="/forgot" className="small" style={{ alignSelf: 'flex-end' }}>비밀번호를 잊으셨나요?</Link>}
          </div>
          <button className="btn btn-primary" disabled={busy}>
            {busy ? '처리 중…' : isSignup ? '가입하기' : '로그인'}
          </button>
          <div className="small muted" style={{ textAlign: 'center' }}>
            {isSignup ? (
              <>이미 계정이 있나요? <Link to="/">로그인</Link></>
            ) : (
              <>처음이신가요? <Link to="/signup">무료로 가입</Link></>
            )}
          </div>
        </form>
    </AuthLayout>
  )
}

function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth">
      <div className="auth-side">
        <div className="brand" style={{ padding: 0 }}>
          <span className="brand-mark" /> <span className="brand-name">Lancer Note</span>
        </div>
        <div>
          <h1>
            견적부터 입금까지,
            <br />
            <em>한 곳에서</em> 끝내세요.
          </h1>
          <ul>
            <li>품목만 넣으면 부가세까지 자동 계산되는 견적서</li>
            <li>견적서에서 계약서·청구서를 한 번에 생성</li>
            <li>부분 입금·연체까지 한눈에 보는 미수금 관리</li>
          </ul>
        </div>
        <div className="small" style={{ color: '#8fa2d6' }}>1인 프리랜서를 위한 업무 도구</div>
      </div>
      <div className="auth-form">{children}</div>
    </div>
  )
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const { busy, err, run } = useBusy()
  return (
    <AuthLayout>
      <form onSubmit={(e) => { e.preventDefault(); run(async () => { await post('/auth/password/forgot', { email }); setSent(true) }) }}>
        <h2>비밀번호 찾기</h2>
        {sent ? (
          <div className="notice-ok">
            {email}로 가입된 계정이 있으면 재설정 링크를 보냈어요. 링크는 30분 동안 한 번만 쓸 수 있어요. 메일이 안 보이면 스팸함도 확인해 주세요.
          </div>
        ) : (
          <>
            <p className="muted small" style={{ margin: 0 }}>가입한 이메일을 입력하면 새 비밀번호를 정할 수 있는 링크를 보내드려요.</p>
            <ErrorBox msg={err} />
            <div className="field">
              <label htmlFor="email">이메일</label>
              <input id="email" type="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
            </div>
            <button className="btn btn-primary" disabled={busy}>{busy ? '보내는 중…' : '재설정 링크 받기'}</button>
          </>
        )}
        <div className="small muted" style={{ textAlign: 'center' }}><Link to="/">로그인으로 돌아가기</Link></div>
      </form>
    </AuthLayout>
  )
}

/** 메일의 링크로 연다. 로그인 여부와 상관없이 열린다. */
export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const nav = useNavigate()
  const { acceptToken } = useAuth()
  const [password, setPassword] = useState('')
  const [confirmPw, setConfirmPw] = useState('')
  const { busy, err, run } = useBusy()
  const mismatch = !!confirmPw && password !== confirmPw
  return (
    <AuthLayout>
      <form onSubmit={(e) => {
        e.preventDefault()
        run(async () => {
          const { access_token } = await post<{ access_token: string }>('/auth/password/reset', { token, password })
          await acceptToken(access_token)
          nav('/', { replace: true })
        })
      }}>
        <h2>새 비밀번호 정하기</h2>
        {!token && <div className="error">링크가 올바르지 않아요. 메일의 링크를 다시 눌러 주세요.</div>}
        <ErrorBox msg={err} />
        <div className="field">
          <label htmlFor="new-pw">새 비밀번호 (8자 이상)</label>
          <input id="new-pw" type="password" className="input" autoComplete="new-password" minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} required autoFocus />
        </div>
        <div className="field">
          <label htmlFor="new-pw2">한 번 더</label>
          <input id="new-pw2" type="password" className="input" autoComplete="new-password" value={confirmPw} onChange={(e) => setConfirmPw(e.target.value)} required />
          {mismatch && <span className="expired-mark">두 비밀번호가 달라요.</span>}
        </div>
        <button className="btn btn-primary" disabled={busy || !token || password.length < 8 || password !== confirmPw}>
          {busy ? '바꾸는 중…' : '비밀번호 바꾸고 로그인'}
        </button>
        <div className="small muted" style={{ textAlign: 'center' }}>링크가 만료됐나요? <Link to="/forgot">다시 요청하기</Link></div>
      </form>
    </AuthLayout>
  )
}
