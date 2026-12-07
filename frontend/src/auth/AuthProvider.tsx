import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { getMe, login, setAccessToken } from '../api/client'
import type { CurrentUser } from '../api/types'
import { AuthContext } from './AuthContext'

// The token is kept in sessionStorage: it survives a page reload but is wiped when the
// tab closes. (Production-grade apps often use an httpOnly cookie instead, so page
// scripts can never read the token at all.)
const STORAGE_KEY = 'books_token'

function readToken(): string | null {
  try {
    return sessionStorage.getItem(STORAGE_KEY)
  } catch {
    return null // storage can be blocked (private windows); we then simply stay logged out
  }
}

function saveToken(token: string | null): void {
  try {
    if (token) sessionStorage.setItem(STORAGE_KEY, token)
    else sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    // Storage blocked: the login still works for this page view, it just won't survive a reload.
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null)
  const [loading, setLoading] = useState<boolean>(() => readToken() !== null)

  // On page load: if a token was saved, ask the API "who am I?" to check it is still valid.
  useEffect(() => {
    const token = readToken()
    if (!token) return
    setAccessToken(token)
    getMe()
      .then(setUser)
      .catch(() => {
        // Expired or invalid token: forget it.
        setAccessToken(null)
        saveToken(null)
      })
      .finally(() => setLoading(false))
  }, [])

  const signIn = useCallback(async (username: string, password: string) => {
    const token = await login(username, password) // client.ts also remembers it in memory
    saveToken(token.access_token)
    setUser(await getMe())
  }, [])

  const signOut = useCallback(() => {
    setAccessToken(null)
    saveToken(null)
    setUser(null)
  }, [])

  const value = useMemo(() => ({ user, loading, signIn, signOut }), [user, loading, signIn, signOut])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
