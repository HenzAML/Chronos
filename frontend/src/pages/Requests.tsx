import { useState } from 'react'
import { api } from '../api/client'
import { useAsync } from '../components/useAsync'
import { Empty, ErrorBox, Spinner } from '../components/ui'
import type { ChangeRequest } from '../types'

/** Course edits by instructors, waiting for a decision. */
export default function Requests() {
  const { data, error, loading, reload } = useAsync<ChangeRequest[]>(
    () => api.changeRequests.list(), [])
  const [actionError, setActionError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!data) return null

  async function decide(action: Promise<unknown>) {
    setBusy(true); setActionError(null)
    try { await action; reload() } catch (e) { setActionError(e) } finally { setBusy(false) }
  }

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Requests</h1>
          <p className="muted">
            Changes instructors asked for on their courses. Nothing changes until you approve.
          </p>
        </div>
      </header>

      {actionError != null && <ErrorBox error={actionError} />}

      {data.length === 0 ? <Empty>No requests waiting.</Empty> : data.map((r) => (
        <section key={r.id} className="panel" aria-label={`Request for ${r.course.code}`}>
          <p>
            <strong>{r.requested_by.name}</strong> asks to change{' '}
            <strong>{r.course.code}</strong> — {r.course.name}
            <span className="muted"> · {new Date(r.created_at).toLocaleString()}</span>
          </p>
          <table className="table table-tight">
            <thead><tr><th>Field</th><th>Now</th><th>Requested</th></tr></thead>
            <tbody>
              {r.changes.map((c) => (
                <tr key={c.field}>
                  <td>{c.label}</td><td className="muted">{c.from}</td><td><strong>{c.to}</strong></td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="modal-actions">
            <button className="btn" disabled={busy}
              onClick={() => decide(api.changeRequests.reject(r.id))}>Reject</button>
            <button className="btn btn-primary" disabled={busy}
              onClick={() => decide(api.changeRequests.approve(r.id))}>Approve</button>
          </div>
        </section>
      ))}
    </>
  )
}
