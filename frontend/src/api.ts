export const TOKEN_KEY = 'lancer_token'

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

let onUnauthorized: () => void = () => {}
export const setUnauthorizedHandler = (fn: () => void) => {
  onUnauthorized = fn
}

function messageFrom(body: unknown, fallback: string): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const d = (body as { detail: unknown }).detail
    if (typeof d === 'string') return d
    if (Array.isArray(d) && d[0]?.msg) {
      // 서버가 직접 쓴 검증 문구("Value error, ...")는 그대로 보여준다
      const m = String(d[0].msg)
      return m.startsWith('Value error, ') ? m.slice('Value error, '.length) : '입력값을 확인해주세요.'
    }
  }
  return fallback
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers = new Headers(init.headers)
  const token = tokenStore.get()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  let body = init.body
  if (init.json !== undefined) {
    headers.set('Content-Type', 'application/json')
    body = JSON.stringify(init.json)
  }
  const res = await fetch(`/api${path}`, { ...init, headers, body })
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    // 보낸 뒤 다른 탭에서 토큰이 바뀌었으면(비밀번호 변경 등) 옛 토큰의 401로 새 로그인을 지우지 않는다
    if (res.status === 401 && token && token === tokenStore.get()) onUnauthorized()
    // 조회에서 422는 주소의 번호가 잘못된 경우뿐 (예: /invoices/abc) → '없음'으로
    if (res.status === 422 && (!init.method || init.method === 'GET')) throw new ApiError(404, '찾을 수 없습니다.')
    throw new ApiError(res.status, messageFrom(data, `요청에 실패했습니다 (${res.status})`))
  }
  return data as T
}

export const get = <T,>(p: string) => api<T>(p)
export const post = <T,>(p: string, json?: unknown) => api<T>(p, { method: 'POST', json })
export const put = <T,>(p: string, json: unknown) => api<T>(p, { method: 'PUT', json })
export const patch = <T,>(p: string, json: unknown) => api<T>(p, { method: 'PATCH', json })
export const del = <T = void,>(p: string) => api<T>(p, { method: 'DELETE' })

/** 인증이 필요한 파일 다운로드 (CSV 등): fetch → blob → 저장 */
export async function download(path: string, fallbackName: string) {
  const token = tokenStore.get()
  const res = await fetch(`/api${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    throw new ApiError(res.status, messageFrom(data, `다운로드 실패 (${res.status})`))
  }
  const cd = res.headers.get('Content-Disposition') ?? ''
  const m = cd.match(/filename\*=UTF-8''([^;]+)/)
  const name = m ? decodeURIComponent(m[1]) : fallbackName
  const url = URL.createObjectURL(await res.blob())
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  a.click()
  URL.revokeObjectURL(url)
}
