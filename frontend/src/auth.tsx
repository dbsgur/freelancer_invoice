import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { TOKEN_KEY, get, post, setUnauthorizedHandler, tokenStore } from './api'
import type { User } from './types'

type AuthCtx = {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  signup: (email: string, password: string, name: string) => Promise<void>
  logout: () => void
  setUser: (u: User) => void
  /** 비밀번호 변경·재설정으로 받은 새 토큰으로 로그인 상태를 바꾼다 */
  acceptToken: (token: string) => Promise<void>
}

const Ctx = createContext<AuthCtx | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(!!tokenStore.get())
  const userId = useRef<number | null>(null)
  useEffect(() => { userId.current = user?.id ?? null }, [user])

  const logout = useCallback(() => {
    tokenStore.clear()
    setUser(null)
  }, [])

  const loadMe = useCallback(async () => {
    const token = tokenStore.get()
    const me = await get<User>('/auth/me')
    if (tokenStore.get() === token) setUser(me)  // 그사이 다른 탭에서 계정이 바뀌었으면 늦게 온 응답은 버린다
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(logout)
    if (tokenStore.get()) loadMe().catch(logout).finally(() => setLoading(false))
  }, [loadMe, logout])

  // 다른 탭에서 로그아웃·다른 계정 로그인·비밀번호 재설정을 하면 이 탭도 따라간다
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key !== TOKEN_KEY && e.key !== null) return
      if (!tokenStore.get()) { setUser(null); return }
      // 같은 계정의 새 토큰(비밀번호 변경 등)이면 정보만 갱신 — 쓰던 화면은 그대로.
      // 다른 계정이면 화면의 데이터가 남의 것이 되므로 새로 연다
      get<User>('/auth/me').then((u) => {
        if (userId.current !== null && u.id !== userId.current) window.location.reload()
        else setUser(u)
      }).catch(() => {})  // 401이면 api()가 로그아웃 처리, 네트워크 오류면 그대로 둔다
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  const login = async (email: string, password: string) => {
    const { access_token } = await post<{ access_token: string }>('/auth/login', { email, password })
    tokenStore.set(access_token)
    await loadMe()
  }

  const signup = async (email: string, password: string, name: string) => {
    const { access_token } = await post<{ access_token: string }>('/auth/signup', { email, password, name })
    tokenStore.set(access_token)
    await loadMe()
  }

  const acceptToken = async (token: string) => {
    tokenStore.set(token)
    await loadMe()
  }

  return <Ctx.Provider value={{ user, loading, login, signup, logout, setUser, acceptToken }}>{children}</Ctx.Provider>
}

export function useAuth() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useAuth must be used inside AuthProvider')
  return c
}
