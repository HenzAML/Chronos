import { createContext, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import type { Session } from '@supabase/supabase-js'
import { api } from './api/client'
import { supabase } from './api/supabase'
import { useAsync } from './components/useAsync'
import type { Me } from './types'

interface Auth {
  /** undefined while the stored session is being read. */
  session: Session | null | undefined
  /** Stays set while it is being reloaded after a save. */
  me: Me | null
  error: unknown
  loading: boolean
  reload: () => void
}

const Ctx = createContext<Auth | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null | undefined>(
    supabase ? undefined : null)

  useEffect(() => {
    if (!supabase) return
    // Fires once with the stored session, then on every sign-in and sign-out.
    const { data } = supabase.auth.onAuthStateChange((_event, s) => setSession(s))
    return () => data.subscription.unsubscribe()
  }, [])

  const userId = session?.user.id
  // Kept with the id it was loaded for: after a switch of account the old
  // one must not be shown while the new one loads.
  const me = useAsync(async () => (userId ? { userId, me: await api.me.get() } : null), [userId])
  const current = me.data && me.data.userId === userId ? me.data.me : null

  return (
    <Ctx.Provider value={{
      session, me: current, error: me.error, loading: me.loading, reload: me.reload,
    }}>
      {children}
    </Ctx.Provider>
  )
}

export function useAuth() {
  const auth = useContext(Ctx)
  if (!auth) throw new Error('useAuth outside AuthProvider')
  return auth
}

/** The signed-in account. Only for screens rendered after sign-in. */
export function useMe() {
  const { me } = useAuth()
  if (!me) throw new Error('useMe before sign-in')
  return me
}

export const signOut = () => { void supabase?.auth.signOut() }
