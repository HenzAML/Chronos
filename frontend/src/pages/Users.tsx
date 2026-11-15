import { useState } from 'react'
import { api } from '../api/client'
import { useMe } from '../auth'
import { useAsync } from '../components/useAsync'
import { Badge, ErrorBox, Spinner } from '../components/ui'
import type { Me } from '../types'

export default function Users() {
  const me = useMe()
  const { data, error, loading, reload } = useAsync<Me[]>(() => api.users.list(), [])
  const [actionError, setActionError] = useState<unknown>(null)

  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!data) return null

  async function run(action: Promise<unknown>) {
    setActionError(null)
    try { await action; reload() } catch (e) { setActionError(e) }
  }

  const waiting = data.filter((u) => u.claim)

  return (
    <>
      <header className="page-head">
        <div><h1>Users</h1><p className="muted">Everyone who has signed up, and their role.</p></div>
      </header>

      {actionError != null && <ErrorBox error={actionError} />}

      {waiting.length > 0 && (
        <div className="alert alert-warn">
          <strong>{waiting.length} account{waiting.length > 1 ? 's' : ''} waiting for you</strong>
          <p>
            These signed up with the email of an existing instructor record. Emails are not
            verified: confirm only if you know it is really them.
          </p>
          <ul className="unscheduled">
            {waiting.map((u) => (
              <li key={u.id}>
                <div className="unscheduled-head">
                  <strong>{u.name}</strong>
                  <span className="muted">{u.email} · {u.phone ?? 'no phone'}</span>
                </div>
                <p>Says they are <b>{u.claim!.name}</b>.</p>
                <div className="fixes-bar">
                  <button className="btn btn-sm btn-primary"
                    onClick={() => run(api.users.claim(u.id, true))}>
                    Yes, link to {u.claim!.name}
                  </button>
                  <button className="btn btn-sm"
                    onClick={() => run(api.users.claim(u.id, false))}>
                    No, make a new record
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      <table className="table">
        <thead>
          <tr><th>Name</th><th>Email</th><th>Phone</th><th>Role</th><th>Instructor record</th><th /></tr>
        </thead>
        <tbody>
          {data.map((u) => (
            <tr key={u.id}>
              <td><strong>{u.name}</strong>{u.id === me.id && <span className="muted"> (you)</span>}</td>
              <td className="muted">{u.email}</td>
              <td>{u.phone ?? <span className="muted">—</span>}</td>
              <td><Badge kind={u.role === 'coordinator' ? 'good' : undefined}>{u.role}</Badge></td>
              <td>{u.instructor?.name ?? <span className="muted">{u.claim ? 'waiting' : '—'}</span>}</td>
              <td className="actions">
                {u.id !== me.id && (
                  <button className="btn btn-sm" onClick={() => run(api.users.setRole(
                    u.id, u.role === 'coordinator' ? 'instructor' : 'coordinator'))}>
                    {u.role === 'coordinator' ? 'Make instructor' : 'Make coordinator'}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}
