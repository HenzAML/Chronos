import { useMemo, useState } from 'react'
import { api } from '../api/client'
import {
  CourseFields, MatchWarning, PrefsEditor, blankCourse, blocksSave, draftOf, useMatches,
} from '../components/course'
import type { CourseDraft } from '../components/course'
import { useAsync } from '../components/useAsync'
import { ConfirmButton, Empty, ErrorBox, Field, Modal, Spinner } from '../components/ui'
import { DAY_NAMES, SESSION_TYPES } from '../types'
import type { Course, Equipment, Instructor, SessionType, TeacherInput } from '../types'

interface Data { courses: Course[]; instructors: Instructor[]; equipment: Equipment[] }
type Teacher = Required<TeacherInput>
interface Editing { draft: CourseDraft; teachers: Teacher[]; original?: Course }

export default function Courses() {
  const { data, error, loading, reload } = useAsync<Data>(async () => {
    const [courses, instructors, equipment] = await Promise.all([
      api.courses.list(), api.instructors.list(), api.equipment.list(),
    ])
    return { courses, instructors, equipment }
  }, [])
  const [editing, setEditing] = useState<Editing | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [formError, setFormError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [filter, setFilter] = useState<'' | SessionType>('')
  const [query, setQuery] = useState('')

  // Only a new course, or a changed code or name, can collide with another.
  const draft = editing?.draft
  const renamed = !!draft && (!editing.original
    || draft.code.trim() !== editing.original.code || draft.name.trim() !== editing.original.name)
  const matches = useMatches(draft?.code ?? '', draft?.name ?? '', renamed, draft?.id)

  const visible = useMemo(() => {
    const list = data?.courses ?? []
    const q = query.trim().toLowerCase()
    return list.filter((c) =>
      (!filter || c.session_type === filter) &&
      (!q || c.code.toLowerCase().includes(q) || c.name.toLowerCase().includes(q)))
  }, [data, filter, query])

  if (loading) return <Spinner />
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (!data) return null

  function open(next: Editing) {
    setFormError(null); setConfirmed(false); setEditing(next)
  }

  const openNew = () => open({
    draft: blankCourse(),
    teachers: data!.instructors.slice(0, 1)
      .map((i) => ({ instructor_id: i.id, prefer_morning: false, preferred_days: [] })),
  })

  const openEdit = (c: Course) => open({
    draft: draftOf(c), original: c,
    teachers: c.instructors.map((i) => ({
      instructor_id: i.id, prefer_morning: i.prefer_morning, preferred_days: i.preferred_days,
    })),
  })

  async function save() {
    if (!editing) return
    setBusy(true); setFormError(null)
    const payload = { ...editing.draft, instructors: editing.teachers, confirm_similar: confirmed }
    try {
      if (editing.draft.id) await api.courses.update(editing.draft.id, payload)
      else await api.courses.create(payload)
      setEditing(null); reload()
    } catch (e) { setFormError(e) } finally { setBusy(false) }
  }

  async function remove(id: number) {
    try { await api.courses.remove(id); reload() } catch (e) { setFormError(e) }
  }

  const nameOf = (id: number) => data.instructors.find((i) => i.id === id)?.name ?? `#${id}`
  const setTeachers = (teachers: Teacher[]) => editing && setEditing({ ...editing, teachers })

  return (
    <>
      <header className="page-head">
        <div><h1>Courses</h1><p className="muted">{data.courses.length} in the catalogue.</p></div>
        <button className="btn btn-primary" onClick={openNew}>New course</button>
      </header>

      {formError != null && !editing && <ErrorBox error={formError} />}

      <div className="toolbar">
        <input className="input" placeholder="Search code or name…"
          value={query} onChange={(e) => setQuery(e.target.value)} />
        <select className="select" value={filter}
          onChange={(e) => setFilter(e.target.value as '' | SessionType)}>
          <option value="">All types</option>
          {SESSION_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
        <span className="muted">{visible.length} shown</span>
      </div>

      {visible.length === 0 ? <Empty>No courses match.</Empty> : (
        <table className="table">
          <thead>
            <tr><th>Code</th><th>Name</th><th>Type</th><th>Classes</th><th>Students</th>
                <th>Instructors</th><th>Equipment</th><th /></tr>
          </thead>
          <tbody>
            {visible.map((c) => (
              <tr key={c.id}>
                <td><strong>{c.code}</strong></td>
                <td>{c.name}</td>
                <td><span className={`chip type-${c.session_type}`}>{c.session_type}</span></td>
                <td>{c.classes_per_week > 1 ? `${c.classes_per_week} × ` : ''}{c.duration_hours}h</td>
                <td>{c.expected_students}</td>
                <td>
                  {c.instructors.length === 0 && <span className="badge badge-warn">none</span>}
                  {c.instructors.map((i) => (
                    <div key={i.id} title={[
                      i.prefer_morning ? 'prefers mornings' : '',
                      i.preferred_days.length
                        ? `prefers ${i.preferred_days.map((d) => DAY_NAMES[d]).join(', ')}` : '',
                    ].filter(Boolean).join('; ') || 'no preferences'}>{i.name}</div>
                  ))}
                </td>
                <td>
                  <div className="chips">
                    {(c.equipment_requirements ?? []).map((r) => (
                      <span key={r.equipment_id}
                        className={`chip ${r.is_essential ? 'chip-essential' : 'chip-alt'}`}
                        title={r.is_essential ? 'Essential — hard constraint H6' : 'Preferred — soft penalty S3'}>
                        {r.name}{r.is_essential ? ' *' : ''}
                      </span>
                    ))}
                    {!(c.equipment_requirements ?? []).length && <span className="muted">none</span>}
                  </div>
                </td>
                <td className="actions">
                  <button className="btn btn-sm" onClick={() => openEdit(c)}>Edit</button>
                  <ConfirmButton onConfirm={() => remove(c.id)} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {editing && (
        <Modal title={editing.original ? `Edit ${editing.original.code}` : 'New course'}
          onClose={() => setEditing(null)} wide>
          {formError != null && <ErrorBox error={formError} />}
          <CourseFields draft={editing.draft} equipment={data.equipment}
            onChange={(d) => setEditing({ ...editing, draft: d })}>
            <MatchWarning matches={matches} confirmed={confirmed} onConfirm={setConfirmed} />
          </CourseFields>

          <Field group label="Instructors"
            hint="A class needs all of them free at the same time. Preferences are soft (S1, S2) and belong to this course only.">
            {editing.teachers.length === 0 && (
              <p className="muted">Nobody: the course is left out of the schedule until someone teaches it.</p>
            )}
            {editing.teachers.map((t) => (
              <div key={t.instructor_id} className="teacher-row">
                <strong>{nameOf(t.instructor_id)}</strong>
                <PrefsEditor value={t} onChange={(p) => setTeachers(editing.teachers.map(
                  (x) => (x.instructor_id === t.instructor_id ? { ...x, ...p } : x)))} />
                <button type="button" className="btn btn-sm"
                  aria-label={`Remove ${nameOf(t.instructor_id)}`}
                  onClick={() => setTeachers(
                    editing.teachers.filter((x) => x.instructor_id !== t.instructor_id))}>
                  Remove
                </button>
              </div>
            ))}
            <select className="select" aria-label="Add instructor" value=""
              onChange={(e) => setTeachers([...editing.teachers, {
                instructor_id: Number(e.target.value), prefer_morning: false, preferred_days: [],
              }])}>
              <option value="">Add an instructor…</option>
              {data.instructors
                .filter((i) => !editing.teachers.some((t) => t.instructor_id === i.id))
                .map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
            </select>
          </Field>

          <div className="modal-actions">
            <button className="btn" onClick={() => setEditing(null)}>Cancel</button>
            <button className="btn btn-primary" onClick={save}
              disabled={busy || blocksSave(matches, confirmed)}>
              {busy ? 'Saving…' : 'Save'}
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
