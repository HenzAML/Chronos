import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '../api/client'
import { DAY_NAMES, SESSION_TYPES } from '../types'
import type {
  Course, CourseMatches, Equipment, EquipmentRequirementInput, Preferences, SessionType,
} from '../types'
import { Field } from './ui'

/** The editable fields of a course: what coordinators and instructors both fill in. */
export interface CourseDraft {
  id?: number
  code: string
  name: string
  expected_students: number
  duration_hours: number
  classes_per_week: number
  session_type: SessionType
  equipment_requirements: EquipmentRequirementInput[]
}

export const blankCourse = (): CourseDraft => ({
  code: '', name: '', expected_students: 30, duration_hours: 1, classes_per_week: 1,
  session_type: 'lecture', equipment_requirements: [],
})

export const draftOf = (c: Course): CourseDraft => ({
  id: c.id, code: c.code, name: c.name, expected_students: c.expected_students,
  duration_hours: c.duration_hours, classes_per_week: c.classes_per_week,
  session_type: c.session_type,
  equipment_requirements: (c.equipment_requirements ?? [])
    .map((r) => ({ equipment_id: r.equipment_id, is_essential: r.is_essential })),
})

export function CourseFields(
  { draft, onChange, equipment, children }:
  { draft: CourseDraft; onChange: (d: CourseDraft) => void; equipment: Equipment[]
    /** Shown between the code and name and the rest: the duplicate warning. */
    children?: ReactNode },
) {
  const set = (patch: Partial<CourseDraft>) => onChange({ ...draft, ...patch })

  function setReq(eqId: number, mode: 'none' | 'preferred' | 'essential') {
    const rest = draft.equipment_requirements.filter((r) => r.equipment_id !== eqId)
    set({
      equipment_requirements: mode === 'none' ? rest
        : [...rest, { equipment_id: eqId, is_essential: mode === 'essential' }],
    })
  }

  return (
    <>
      <div className="form-grid">
        <Field label="Code"><input className="input" value={draft.code}
          onChange={(e) => set({ code: e.target.value })} /></Field>
        <Field label="Name"><input className="input" value={draft.name}
          onChange={(e) => set({ name: e.target.value })} /></Field>
      </div>
      {children}
      <div className="form-grid">
        <Field label="Session type" hint="Matched against room suitability (S4).">
          <select className="select" value={draft.session_type}
            onChange={(e) => set({ session_type: e.target.value as SessionType })}>
            {SESSION_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </Field>
        <Field label="Expected students"><input className="input" type="number" min={1}
          value={draft.expected_students}
          onChange={(e) => set({ expected_students: Number(e.target.value) })} /></Field>
        <Field label="Class length (hours)" hint="One continuous block, same room.">
          <input className="input" type="number" min={1} max={12} value={draft.duration_hours}
            onChange={(e) => set({ duration_hours: Number(e.target.value) })} />
        </Field>
        <Field label="Classes per week" hint="More than one: each on a different day.">
          <input className="input" type="number" min={1} max={5} value={draft.classes_per_week}
            onChange={(e) => set({ classes_per_week: Number(e.target.value) })} />
        </Field>
      </div>

      <Field group label="Equipment requirements"
        hint="Essential is enforced as a hard constraint (H6): a class with no suitable room is left out of the schedule. Preferred only adds soft penalty S3.">
        <table className="table table-tight">
          <thead><tr><th>Item</th><th>Not needed</th><th>Preferred</th><th>Essential</th></tr></thead>
          <tbody>
            {equipment.map((eq) => {
              const r = draft.equipment_requirements.find((x) => x.equipment_id === eq.id)
              const mode = !r ? 'none' : r.is_essential ? 'essential' : 'preferred'
              return (
                <tr key={eq.id}>
                  <td>{eq.name}</td>
                  {(['none', 'preferred', 'essential'] as const).map((m) => (
                    <td key={m} className="center">
                      <input type="radio" name={`eq-${eq.id}`} checked={mode === m}
                        aria-label={`${eq.name}: ${m}`}
                        onChange={() => setReq(eq.id, m)} />
                    </td>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </Field>
    </>
  )
}

/** One instructor's soft preferences for one course (S1, S2). */
export function PrefsEditor(
  { value, onChange, disabled }:
  { value: Preferences; onChange: (p: Preferences) => void; disabled?: boolean },
) {
  return (
    <div className="checks">
      <label className="check">
        <input type="checkbox" checked={value.prefer_morning} disabled={disabled}
          onChange={(e) => onChange({ ...value, prefer_morning: e.target.checked })} />
        Mornings (before 12:00)
      </label>
      <span className="muted">Days:</span>
      {DAY_NAMES.slice(0, 5).map((d, idx) => (
        <label key={d} className="check">
          <input type="checkbox" checked={value.preferred_days.includes(idx)}
            disabled={disabled}
            onChange={(e) => onChange({
              ...value,
              preferred_days: e.target.checked
                ? [...value.preferred_days, idx].sort()
                : value.preferred_days.filter((x) => x !== idx),
            })} />
          {d}
        </label>
      ))}
    </div>
  )
}

type Matches = CourseMatches
const NO_MATCHES: Matches = { exact: null, similar: [] }

/** Courses a new code and name would collide with, looked up as the person types.
 *  The server applies the same rules again on save. */
export function useMatches(code: string, name: string, enabled: boolean, excludeId?: number) {
  const [found, setFound] = useState<{ key: string; matches: Matches } | null>(null)
  const key = `${code.trim()}\n${name.trim()}`
  const active = enabled && code.trim() !== ''

  useEffect(() => {
    if (!active) return
    let cancelled = false
    const timer = setTimeout(() => {
      api.courses.similar(code, name, excludeId)
        .then((matches) => { if (!cancelled) setFound({ key, matches }) })
        .catch(() => { /* the save still checks */ })
    }, 300)
    return () => { cancelled = true; clearTimeout(timer) }
  }, [active, code, name, excludeId, key])

  // Matches for an older spelling are not shown against the current one.
  return active && found?.key === key ? found.matches : NO_MATCHES
}

const taughtBy = (c: Course) =>
  c.instructors.length ? c.instructors.map((i) => i.name).join(', ') : 'nobody yet'

/** The duplicate warning under the code and name. `onJoin`: the instructor
 *  screens offer to join the existing course instead. */
export function MatchWarning(
  { matches, confirmed, onConfirm, onJoin }:
  { matches: Matches; confirmed: boolean; onConfirm: (yes: boolean) => void
    onJoin?: (c: Course) => void },
) {
  const { exact, similar } = matches
  const row = (c: Course) => (
    <li key={c.id}>
      <b>{c.code}</b> — {c.name} <span className="muted">(taught by {taughtBy(c)})</span>
      {onJoin && <> <button type="button" className="btn btn-sm" onClick={() => onJoin(c)}>
        Join {c.code}</button></>}
    </li>
  )
  if (exact) {
    return (
      <div className="alert alert-error">
        <strong>This course already exists</strong>
        <ul>{row(exact)}</ul>
        <p>{onJoin ? 'Join it instead of creating it again.' : 'Edit that course instead.'}</p>
      </div>
    )
  }
  if (similar.length === 0) return null
  return (
    <div className="alert alert-warn">
      <strong>
        {similar.length === 1 ? 'A similar course already exists' : 'Similar courses already exist'}
      </strong>
      <ul>{similar.map(row)}</ul>
      <label className="check">
        <input type="checkbox" checked={confirmed} onChange={(e) => onConfirm(e.target.checked)} />
        This is a different course
      </label>
    </div>
  )
}

/** Save is not possible: an exact match, or a similar one not yet overruled. */
export const blocksSave = (m: Matches, confirmed: boolean) =>
  m.exact !== null || (m.similar.length > 0 && !confirmed)
