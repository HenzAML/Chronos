import { useState } from 'react'
import { api } from '../api/client'
import { useAuth, useMe } from '../auth'
import { ErrorBox, Field } from '../components/ui'

export default function Profile() {
  const me = useMe()
  const { reload } = useAuth()
  const [name, setName] = useState(me.name)
  const [phone, setPhone] = useState(me.phone ?? '')
  const [error, setError] = useState<unknown>(null)
  const [state, setState] = useState<'idle' | 'saving' | 'saved'>('idle')

  async function save() {
    setState('saving'); setError(null)
    try {
      await api.me.update({ name, phone })
      reload(); setState('saved')
    } catch (e) { setError(e); setState('idle') }
  }

  return (
    <>
      <header className="page-head">
        <div><h1>Profile</h1><p className="muted">How coordinators see and reach you.</p></div>
      </header>
      {error != null && <ErrorBox error={error} />}
      <div className="panel narrow">
        <Field label="Full name">
          <input className="input" value={name}
            onChange={(e) => { setName(e.target.value); setState('idle') }} />
        </Field>
        <Field label="Phone number">
          <input className="input" type="tel" value={phone}
            onChange={(e) => { setPhone(e.target.value); setState('idle') }} />
        </Field>
        <Field label="Email" hint="Your sign-in. It cannot be changed here.">
          <input className="input" value={me.email} disabled />
        </Field>
        <div className="modal-actions">
          <button className="btn btn-primary" onClick={save} disabled={state === 'saving'}>
            {state === 'saved' ? 'Saved' : state === 'saving' ? 'Saving…' : 'Save'}
          </button>
        </div>
      </div>
    </>
  )
}
