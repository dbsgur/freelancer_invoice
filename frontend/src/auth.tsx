import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { get, post, setUnauthorizedHandler, tokenStore } from './api'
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

  const logout = useCallback(() => {
    tokenStore.clear()
    setUser(null)
  }, [])

  const loadMe = useCallback(async () => {
    setUser(await get<User>('/auth/me'))
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(logout)
    if (tokenStore.get()) loadMe().catch(logout).finally(() => setLoading(false))
  }, [loadMe, logout])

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
