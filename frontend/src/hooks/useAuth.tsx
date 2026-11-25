import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { tokenStore } from '@/api/client'
import { api } from '@/api/endpoints'
import type { TokenResponse, User } from '@/types'

interface AuthCtx {
  user: User | null
  loading: boolean
  accept: (t: TokenResponse) => void
  logout: () => void
  setUser: (u: User) => void
}

const Ctx = createContext<AuthCtx | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(!!tokenStore.get())
  const qc = useQueryClient()

  useEffect(() => {
    if (!tokenStore.get()) return
    api.me().then(setUser).catch(() => tokenStore.clear()).finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    const h = () => { setUser(null); qc.clear() }
    window.addEventListener('courserec:logout', h)
    return () => window.removeEventListener('courserec:logout', h)
  }, [qc])

  const accept = useCallback((t: TokenResponse) => {
    qc.clear()
    tokenStore.set(t.access_token)
    setUser(t.user)
  }, [qc])

  const logout = useCallback(() => {
    api.logout().finally(() => {
      tokenStore.clear()
      setUser(null)
      qc.clear()
    })
  }, [qc])

  const value = useMemo(() => ({ user, loading, accept, logout, setUser }), [user, loading, accept, logout])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useAuth phải nằm trong AuthProvider')
  return c
}
