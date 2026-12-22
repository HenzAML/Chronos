import { createClient } from '@supabase/supabase-js'

/** Sign-in only: the data goes through the Flask API, never through Supabase.
 *  Without VITE_SUPABASE_URL and VITE_SUPABASE_KEY in .env, sign-in goes to Chronos's
 *  own accounts (backend/app/api/local_auth.py), which answer like Supabase Auth. */
export const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL || `${window.location.origin}/api`,
  import.meta.env.VITE_SUPABASE_KEY || 'local',
  { auth: { storageKey: 'chronos-auth' } },
)

export async function accessToken() {
  return (await supabase.auth.getSession()).data.session?.access_token
}
