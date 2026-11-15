import { useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { supabase } from '../api/supabase'
import { ErrorBox, Field } from '../components/ui'

export default function Login() {
  const [mode, setMode] = useState<'in' | 'up'>('in')
  const [form, setForm] = useState({ name: '', email: '', phone: '', password: '' })
  const [error, setError] = useState<unknown>(null)
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: e.target.value })

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!supabase) return
    setBusy(true); setError(null); setNotice('')
    const { email, password } = form
    const res = mode === 'in'
      ? await supabase.auth.signInWithPassword({ email, password })
      : await supabase.auth.signUp({
        email, password,
        options: { data: { name: form.name.trim(), phone: form.phone.trim() } },
      })
    setBusy(false)
    if (res.error) setError(new Error(res.error.message))
    // Signed in: AuthProvider hears about it and the app replaces this page.
    else if (!res.data.session) {
      setMode('in')
      setNotice('Account created. Check your email for the confirmation link, then sign in.')
    }
  }

  return (
    <div className="auth">
      <form className="auth-card" onSubmit={submit}>
        <img className="auth-mascot" src="/chronos-mascot.svg" alt="" />
        <img className="auth-wordmark" src="/chronos-wordmark.svg" alt="Chronos" />
        <h1>{mode === 'in' ? 'Sign in' : 'Create your account'}</h1>
        {mode === 'up' && (
          <p className="muted">For instructors. You add your courses and preferences next.</p>
        )}
        {error != null && <ErrorBox error={error} />}
        {notice && <div className="alert alert-ok">{notice}</div>}
        {mode === 'up' && (
          <Field label="Full name">
            <input className="input" required value={form.name} onChange={set('name')}
              autoComplete="name" />
          </Field>
        )}
        <Field label="Email">
          <input className="input" type="email" required value={form.email}
            onChange={set('email')} autoComplete="email" />
        </Field>
        {mode === 'up' && (
          <Field label="Phone number">
            <input className="input" type="tel" required value={form.phone}
              onChange={set('phone')} autoComplete="tel" />
          </Field>
        )}
        <Field label="Password" hint={mode === 'up' ? 'At least 6 characters.' : undefined}>
          <input className="input" type="password" required minLength={6}
            value={form.password} onChange={set('password')}
            autoComplete={mode === 'in' ? 'current-password' : 'new-password'} />
        </Field>
        <button className="btn btn-primary" disabled={busy}>
          {busy ? 'One moment…' : mode === 'in' ? 'Sign in' : 'Create account'}
        </button>
        <button type="button" className="link-btn"
          onClick={() => { setMode(mode === 'in' ? 'up' : 'in'); setError(null) }}>
          {mode === 'in' ? 'New instructor? Create an account' : 'Have an account? Sign in'}
        </button>
      </form>
    </div>
  )
}
