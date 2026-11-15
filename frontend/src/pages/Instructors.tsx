import { useState } from 'react'
import { api } from '../api/client'
import AvailabilityGrid from '../components/AvailabilityGrid'
import { useAsync } from '../components/useAsync'
import { ConfirmButton, Empty, ErrorBox, Field, Modal, Spinner } from '../components/ui'
import type { Instructor, TimeSlot } from '../types'

interface Data { instructors: Instructor[]; slots: TimeSlot[] }
type Draft = Partial<Instructor> & { availability_slot_ids: number[] }

export default function Instructors() {
  const { data, error, loading, reload } = useAsync<Data>(async () => ({
    instructors: await api.instructors.list(), slots: await api.timeslots.list(),
  }), [])
  const [editing, setEditing] = useState<Draft | null>(null)
  const [formError, setFormError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!data) return null

  function openEdit(i: Instructor) {
    setFormError(null)
    setEditing({ ...i, availability_slot_ids: i.availability_slot_ids ?? [] })
  }

  async function save() {
    if (!editing) return
    setBusy(true); setFormError(null)
    const payload = { name: editing.name, email: editing.email }
    try {
      const saved = editing.id
        ? await api.instructors.update(editing.id, payload)
        : await api.instructors.create(payload)
      await api.instructors.setAvailability(saved.id, editing.availability_slot_ids)
      setEditing(null); reload()
    } catch (e) { setFormError(e) } finally { setBusy(false) }
  }

  async function remove(id: number) {
    try { await api.instructors.remove(id); reload() } catch (e) { setFormError(e) }
  }

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Instructors</h1>
          <p className="muted">
            Availability is hard (H5). Preferences are set per course, on the Courses page.
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => {
          setFormError(null)
          setEditing({ name: '', email: '', availability_slot_ids: [] })
        }}>New instructor</button>
      </header>

      {formError != null && !editing && <ErrorBox error={formError} />}

      {data.instructors.length === 0 ? <Empty>No instructors yet.</Empty> : (
        <table className="table">
          <thead>
            <tr><th>Name</th><th>Email</th><th>Available slots</th><th>Courses</th><th /></tr>
          </thead>
          <tbody>
            {data.instructors.map((i) => (
              <tr key={i.id}>
                <td><strong>{i.name}</strong></td>
                <td className="muted">{i.email ?? '—'}</td>
                <td>{i.availability_slot_ids?.length ?? 0}</td>
                <td>{i.course_count ?? 0}</td>
                <td className="actions">
                  <button className="btn btn-sm" onClick={() => openEdit(i)}>Edit</button>
                  <ConfirmButton onConfirm={() => remove(i.id)} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {editing && (
        <Modal title={editing.id ? `Edit ${editing.name}` : 'New instructor'}
          onClose={() => setEditing(null)} wide>
          {formError != null && <ErrorBox error={formError} />}
          <div className="form-grid">
            <Field label="Name"><input className="input" value={editing.name ?? ''}
              onChange={(e) => setEditing({ ...editing, name: e.target.value })} /></Field>
            <Field label="Email"><input className="input" value={editing.email ?? ''}
              onChange={(e) => setEditing({ ...editing, email: e.target.value })} /></Field>
          </div>

          <Field group label={`Availability — ${editing.availability_slot_ids.length} slot(s) selected`}
            hint="Hard constraint H5: the instructor can only be scheduled in ticked slots.">
            <AvailabilityGrid slots={data.slots} value={editing.availability_slot_ids}
              onChange={(ids) => setEditing({ ...editing, availability_slot_ids: ids })} />
          </Field>

          <div className="modal-actions">
            <button className="btn" onClick={() => setEditing(null)}>Cancel</button>
            <button className="btn btn-primary" onClick={save} disabled={busy}>
              {busy ? 'Saving…' : 'Save'}
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
