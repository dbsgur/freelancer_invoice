import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth'
import { ErrorBox } from '../components/ui'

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
    <div className="auth">
      <div className="auth-side">
        <div className="brand" style={{ padding: 0 }}>
          <span className="brand-mark" /> 랜서노트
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
      <div className="auth-form">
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
            {isSignup && <span className="muted small">8자 이상</span>}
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
      </div>
    </div>
  )
}
