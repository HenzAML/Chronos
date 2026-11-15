import { createClient } from '@supabase/supabase-js'

const url = import.meta.env.VITE_SUPABASE_URL as string | undefined
const key = import.meta.env.VITE_SUPABASE_KEY as string | undefined

/** Sign-in only: the data goes through the Flask API, never through Supabase.
 *  null until VITE_SUPABASE_URL and VITE_SUPABASE_KEY are set in .env. */
export const supabase = url && key
  ? createClient(url, key, { auth: { storageKey: 'chronos-auth' } })
  : null

export async function accessToken() {
  return (await supabase?.auth.getSession())?.data.session?.access_token
}
