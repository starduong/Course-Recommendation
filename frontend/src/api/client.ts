import axios, { AxiosError } from 'axios'

const TOKEN_KEY = 'courserec.token'

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

export const http = axios.create({ baseURL: import.meta.env.VITE_API_BASE || '', timeout: 120_000 })

http.interceptors.request.use((cfg) => {
  const t = tokenStore.get()
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})

http.interceptors.response.use(
  (r) => r,
  (err: AxiosError<{ error?: { code: string } }>) => {
    const code = err.response?.data?.error?.code
    if (err.response?.status === 401 && code && ['token_expired', 'invalid_token', 'inactive_user'].includes(code)) {
      tokenStore.clear()
      window.dispatchEvent(new Event('courserec:logout'))
    }
    return Promise.reject(err)
  },
)

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public fieldErrors: Record<string, string> = {}) {
    super(message)
  }
}

export function toApiError(e: unknown): ApiError {
  if (e instanceof ApiError) return e
  const ax = e as AxiosError<{ error?: { code: string; message: string; details?: { errors?: { field: string; message: string }[] } } }>
  if (ax?.isAxiosError) {
    if (!ax.response) return new ApiError(0, 'network', 'Không kết nối được máy chủ. Hãy kiểm tra backend đã chạy chưa.')
    const body = ax.response.data?.error
    const fields: Record<string, string> = {}
    body?.details?.errors?.forEach((x) => (fields[x.field] = x.message))
    return new ApiError(ax.response.status, body?.code ?? 'http_error', body?.message ?? `Lỗi ${ax.response.status}`, fields)
  }
  return new ApiError(0, 'unknown', (e as Error)?.message ?? 'Lỗi không xác định')
}
