import { createContext } from 'react'
import type { CurrentUser } from '../api/types'

// What every screen can ask for: who is logged in, and how to log in or out.
export interface AuthState {
  user: CurrentUser | null // null = nobody is logged in
  loading: boolean // true while we check a saved token on page load
  signIn: (username: string, password: string) => Promise<void>
  signOut: () => void
}

export const AuthContext = createContext<AuthState | null>(null)
