import { useState } from 'react'
import { api } from '../api/client'
import { useMe } from '../auth'
import {
  CourseFields, MatchWarning, PrefsEditor, blankCourse, blocksSave, draftOf, useMatches,
} from '../components/course'
import type { CourseDraft } from '../components/course'
import { useAsync } from '../components/useAsync'
import { ConfirmButton, Empty, ErrorBox, Modal, Spinner } from '../components/ui'
import type { Course, Equipment, MyCourse, Preferences } from '../types'

interface Data { courses: MyCourse[]; equipment: Equipment[] }
/** `original` set: an edit of that course, sent for approval. Else a new course. */
interface Form { draft: CourseDraft; original?: MyCourse }

export default function MyCourses() {
  const me = useMe()
  const myId = me.instructor!.id
  const { data, error, loading, reload, setData } = useAsync<Data>(async () => {
    const [courses, equipment] = await Promise.all([api.me.courses(), api.equipment.list()])
    return { courses, equipment }
  }, [])
  const [form, setForm] = useState<Form | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [formError, setFormError] = useState<unknown>(null)
  const [pageError, setPageError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  // Only a new course, or a changed code or name, can collide with another.
  const draft = form?.draft
  const renamed = !!draft && (!form.original
    || draft.code.trim() !== form.original.code || draft.name.trim() !== form.original.name)
  const matches = useMatches(draft?.code ?? '', draft?.name ?? '', renamed, draft?.id)

  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!data) return null

  const open = (next: Form) => { setFormError(null); setConfirmed(false); setForm(next) }

  async function act(action: () => Promise<unknown>, inForm = false) {
    const setError = inForm ? setFormError : setPageError
    setBusy(true); setError(null)
    try { await action() } catch (e) { setError(e) } finally { setBusy(false) }
  }

  const save = () => act(async () => {
    const body = { ...form!.draft, confirm_similar: confirmed }
    if (form!.original) await api.me.requestEdit(form!.original.id, body)
    else await api.me.createCourse(body)
    setForm(null); reload()
  }, true)

  const join = (c: Course) => act(async () => {
    await api.me.join(c.id)
    setForm(null); reload()
  }, true)

  const leave = (c: Course) => act(async () => { await api.me.leave(c.id); reload() })

  // Shown at once, saved behind: a tick box that waits for the server feels broken.
  async function setPrefs(c: MyCourse, p: Preferences) {
    setData({
      ...data!,
      courses: data!.courses.map((x) => (x.id !== c.id ? x : {
        ...x, instructors: x.instructors.map((i) => (i.id === myId ? { ...i, ...p } : i)),
      })),
    })
    setPageError(null)
    try { await api.me.setPreferences(c.id, p) } catch (e) { setPageError(e); reload() }
  }

  const noSlots = (me.instructor!.availability_slot_ids ?? []).length === 0

  return (
    <>
      <header className="page-head">
        <div>
          <h1>My courses</h1>
          <p className="muted">The courses you teach, and when you would like to teach each one.</p>
        </div>
        <button className="btn btn-primary" onClick={() => open({ draft: blankCourse() })}>
          Add a course
        </button>
      </header>

      {pageError != null && <ErrorBox error={pageError} />}
      {noSlots && (
        <div className="alert alert-warn">
          <strong>You have not said when you are available.</strong>
          <p>Until you tick some time slots on the Availability page, your courses cannot be scheduled.</p>
        </div>
      )}

      {data.courses.length === 0 ? (
        <Empty>You teach no courses yet. Press <strong>Add a course</strong>.</Empty>
      ) : data.courses.map((c) => {
        const mine = c.instructors.find((i) => i.id === myId)!
        const others = c.instructors.filter((i) => i.id !== myId)
        return (
          <section key={c.id} className="panel course-card" aria-label={c.code}>
            <header>
              <div>
                <strong>{c.code}</strong> {c.name}
                <div className="chips">
                  <span className={`chip type-${c.session_type}`}>{c.session_type}</span>
                  <span className="chip chip-alt">
                    {c.classes_per_week > 1 ? `${c.classes_per_week} × ` : ''}{c.duration_hours}h a week
                  </span>
                  <span className="chip chip-alt">{c.expected_students} students</span>
                  {(c.equipment_requirements ?? []).map((r) => (
                    <span key={r.equipment_id}
                      className={`chip ${r.is_essential ? 'chip-essential' : 'chip-alt'}`}>
                      {r.name}{r.is_essential ? ' *' : ''}
                    </span>
                  ))}
                </div>
              </div>
              <div className="actions">
                <button className="btn btn-sm" aria-label={`Edit ${c.code}`}
                  onClick={() => open({ draft: draftOf(c), original: c })}>Edit details</button>
                <ConfirmButton label={`Leave ${c.code}`} onConfirm={() => leave(c)}>Leave</ConfirmButton>
              </div>
            </header>
            {c.pending_request && (
              <div className="pending-note">
                <strong>Waiting for a coordinator to approve your change:</strong>{' '}
                {c.pending_request.changes
                  .map((ch) => `${ch.label}: ${ch.from} → ${ch.to}`).join('; ')}
              </div>
            )}
            {others.length > 0 && (
              <p className="muted">
                Taught with {others.map((i) => i.name).join(', ')}. A class is placed only when
                all of you are free.
              </p>
            )}
            <div className="field">
              <span className="field-label">I would like to teach {c.code} on</span>
              <PrefsEditor value={mine} onChange={(p) => setPrefs(c, p)} />
              <span className="field-hint">
                Wishes, not rules: the timetable follows them when it can. No day ticked means any day.
              </span>
            </div>
          </section>
        )
      })}

      {form && (
        <Modal title={form.original ? `Edit ${form.original.code}` : 'Add a course'}
          onClose={() => setForm(null)} wide>
          {formError != null && <ErrorBox error={formError} />}
          <p className="muted">
            {form.original
              ? 'Your change goes to an academic coordinator. The course stays as it is until they approve.'
              : 'Type the code first: if someone already added the course, join it instead of creating it again.'}
          </p>
          <CourseFields draft={form.draft} equipment={data.equipment}
            onChange={(d) => setForm({ ...form, draft: d })}>
            <MatchWarning matches={matches} confirmed={confirmed} onConfirm={setConfirmed}
              onJoin={form.original ? undefined : join} />
          </CourseFields>
          <div className="modal-actions">
            <button className="btn" onClick={() => setForm(null)}>Cancel</button>
            <button className="btn btn-primary" onClick={save}
              disabled={busy || blocksSave(matches, confirmed)
                || !form.draft.code.trim() || !form.draft.name.trim()}>
              {busy ? 'Saving…' : form.original ? 'Send for approval' : 'Create course'}
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
