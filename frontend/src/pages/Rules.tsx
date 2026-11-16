import { useState } from 'react'
import { api } from '../api/client'
import AvailabilityGrid from '../components/AvailabilityGrid'
import { useAsync } from '../components/useAsync'
import { ConfirmButton, ErrorBox, Field, Modal, Spinner } from '../components/ui'
import { REASON_LABELS, SESSION_TYPES } from '../types'
import type { Rule, RuleCheck, RuleDraft, RuleKind, RuleTarget, TimeSlot } from '../types'

const KINDS: { value: RuleKind; label: string; hint: string }[] = [
  { value: 'forbid_times', label: 'Not at these times',
    hint: 'Tick the time slots the classes must stay out of.' },
  { value: 'only_times', label: 'Only at these times',
    hint: 'Tick the time slots the classes must stay inside.' },
  { value: 'different_days', label: 'On different days',
    hint: 'No two classes of the chosen courses on the same day.' },
  { value: 'no_overlap', label: 'Never at the same time',
    hint: 'No two classes of the chosen courses in the same hour, for example courses the same students take.' },
]
const TARGETS: { value: RuleTarget; label: string }[] = [
  { value: 'all', label: 'All classes' },
  { value: 'course', label: 'Chosen courses' },
  { value: 'instructor', label: 'Chosen instructors' },
  { value: 'room', label: 'Chosen rooms' },
  { value: 'session_type', label: 'A session type' },
]
const kindOf = (k: RuleKind) => KINDS.find((x) => x.value === k)!
const isSet = (k: RuleKind) => k === 'different_days' || k === 'no_overlap'

type Option = { id: number | string; label: string }
interface Data {
  rules: Rule[]
  slots: TimeSlot[]
  options: Record<Exclude<RuleTarget, 'all'>, Option[]>
}

const blank = (): RuleDraft => ({
  name: '', kind: 'forbid_times', hard: true, weight: 5, target: 'all', ids: [], slot_ids: [],
})

/** "Your rules" on the Constraints page: the coordinator's own constraints. */
export default function RulesPanel() {
  const { data, error, loading, reload } = useAsync<Data>(async () => {
    const [rules, slots, courses, instructors, rooms] = await Promise.all([
      api.rules.list(), api.timeslots.list(), api.courses.list(),
      api.instructors.list(), api.rooms.list(),
    ])
    return {
      rules, slots,
      options: {
        course: courses.map((c) => ({ id: c.id, label: `${c.code} ${c.name}` })),
        instructor: instructors.map((i) => ({ id: i.id, label: i.name })),
        room: rooms.map((r) => ({ id: r.id, label: r.code })),
        session_type: SESSION_TYPES.map((t) => ({ id: t, label: t })),
      },
    }
  }, [])
  const [draft, setDraft] = useState<RuleDraft | null>(null)
  const [check, setCheck] = useState<RuleCheck | null>(null)
  const [busy, setBusy] = useState<'check' | 'save' | null>(null)
  const [formError, setFormError] = useState<unknown>(null)
  const [listError, setListError] = useState<unknown>(null)

  if (loading) return <section className="panel"><Spinner /></section>
  if (error) return <section className="panel"><ErrorBox error={error} onRetry={reload} /></section>
  if (!data) return null

  const open = (d: RuleDraft) => { setDraft(d); setCheck(null); setFormError(null) }
  // Any change makes an earlier check stale.
  const change = (patch: Partial<RuleDraft>) => { setDraft({ ...draft!, ...patch }); setCheck(null) }

  async function run(what: 'check' | 'save') {
    setBusy(what); setFormError(null)
    try {
      if (what === 'check') setCheck(await api.rules.check(draft!))
      else {
        if (draft!.id) await api.rules.update(draft!.id, draft!)
        else await api.rules.create(draft!)
        setDraft(null); reload()
      }
    } catch (e) { setFormError(e) } finally { setBusy(null) }
  }

  async function change_list(action: () => Promise<unknown>) {
    setListError(null)
    try { await action(); reload() } catch (e) { setListError(e) }
  }

  const set = draft ? isSet(draft.kind) : false
  const pickFrom = draft && (set ? 'course' : draft.target === 'all' ? null : draft.target)
  const ready = draft && draft.name.trim() !== ''
    && (set ? draft.ids.length >= 2
      : draft.slot_ids.length > 0 && (draft.target === 'all' || draft.ids.length > 0))

  return (
    <section className="panel" aria-label="Your rules">
      <div className="panel-head">
        <div>
          <h2>Your rules</h2>
          <p className="muted small">
            Constraints of your own. A “must” rule is never broken: a class that cannot
            follow it is left out. A “prefer” rule is followed when possible.
          </p>
        </div>
        <button className="btn btn-primary" onClick={() => open(blank())}>Add a rule</button>
      </div>

      {listError != null && <ErrorBox error={listError} />}
      {data.rules.length === 0 ? (
        <p className="muted">No rules yet.</p>
      ) : (
        <table className="table table-tight">
          <thead><tr><th>On</th><th>Rule</th><th>Type</th><th>Applies to</th><th /></tr></thead>
          <tbody>
            {data.rules.map((r) => (
              <tr key={r.id}>
                <td>
                  <input type="checkbox" checked={r.enabled} aria-label={`${r.name} on`}
                    onChange={(e) => change_list(
                      () => api.rules.update(r.id, { enabled: e.target.checked }))} />
                </td>
                <td>
                  <strong>{r.name}</strong>{' '}
                  <span className={`chip ${r.hard ? 'chip-essential' : 'chip-alt'}`}>
                    {r.hard ? 'must' : `prefer · weight ${r.weight}`}
                  </span>
                </td>
                <td>{kindOf(r.kind).label}</td>
                <td>
                  {r.target === 'all' ? 'All classes' : r.labels.join(', ') || '(nothing left)'}
                  {!isSet(r.kind) && ` · ${r.slot_ids.length} time slot${r.slot_ids.length === 1 ? '' : 's'}`}
                </td>
                <td className="actions">
                  <button className="btn btn-sm" aria-label={`Edit ${r.name}`}
                    onClick={() => open({ ...r })}>Edit</button>
                  <ConfirmButton label={`Delete ${r.name}`}
                    onConfirm={() => change_list(() => api.rules.remove(r.id))} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {draft && (
        <Modal title={draft.id ? 'Edit rule' : 'Add a rule'} onClose={() => setDraft(null)} wide>
          {formError != null && <ErrorBox error={formError} />}
          <Field label="Name" hint="Shown when a class is left out because of this rule.">
            <input className="input" value={draft.name} maxLength={120}
              placeholder="No labs on Friday afternoon"
              onChange={(e) => change({ name: e.target.value })} />
          </Field>
          <Field label="Type" hint={kindOf(draft.kind).hint}>
            <select className="select" value={draft.kind}
              onChange={(e) => {
                const kind = e.target.value as RuleKind
                // The two families keep different things in `ids`.
                change(isSet(kind) === set ? { kind }
                  : { kind, ids: [], slot_ids: [], target: isSet(kind) ? 'course' : 'all' })
              }}>
              {KINDS.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
            </select>
          </Field>
          <Field label="How strict" group>
            <div className="row-gap">
              <label className="toggle">
                <input type="radio" name="strict" checked={draft.hard}
                  onChange={() => change({ hard: true })} />
                Must (hard)
              </label>
              <label className="toggle">
                <input type="radio" name="strict" checked={!draft.hard}
                  onChange={() => change({ hard: false })} />
                Prefer (soft)
              </label>
              {!draft.hard && (
                <label className="toggle">
                  Weight
                  <input className="input input-sm" type="number" min={0} max={100}
                    value={draft.weight}
                    onChange={(e) => change({ weight: Number(e.target.value) })} />
                </label>
              )}
            </div>
          </Field>

          {!set && (
            <Field label="Applies to">
              <select className="select" value={draft.target}
                onChange={(e) => change({ target: e.target.value as RuleTarget, ids: [] })}>
                {TARGETS.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
            </Field>
          )}
          {pickFrom && (
            <Field label={set ? 'Courses to keep apart (2 or more)' : 'Which'} group>
              <PickMany options={data.options[pickFrom]} value={draft.ids}
                onChange={(ids) => change({ ids })} />
            </Field>
          )}
          {!set && (
            <Field group
              label={`${kindOf(draft.kind).label} — ${draft.slot_ids.length} slot(s) ticked`}>
              <AvailabilityGrid slots={data.slots} value={draft.slot_ids}
                onChange={(slot_ids) => change({ slot_ids })} />
            </Field>
          )}

          {check && <CheckResult check={check} />}
          <div className="modal-actions">
            <button className="btn" onClick={() => setDraft(null)}>Cancel</button>
            <button className="btn" onClick={() => run('check')} disabled={!ready || busy !== null}>
              {busy === 'check' ? 'Solving with and without the rule…' : 'Check this rule'}
            </button>
            <button className="btn btn-primary" onClick={() => run('save')}
              disabled={!ready || busy !== null}>
              {busy === 'save' ? 'Saving…' : 'Save rule'}
            </button>
          </div>
        </Modal>
      )}
    </section>
  )
}

/** A list to pick from, and the picked ones as removable chips. */
function PickMany(
  { options, value, onChange }:
  { options: Option[]; value: (number | string)[]; onChange: (v: (number | string)[]) => void },
) {
  return (
    <>
      <div className="chips">
        {value.map((id) => (
          <span key={id} className="chip chip-alt">
            {options.find((o) => o.id === id)?.label ?? '(deleted)'}{' '}
            <button type="button" className="link-btn" aria-label={`Remove ${id}`}
              onClick={() => onChange(value.filter((x) => x !== id))}>×</button>
          </span>
        ))}
      </div>
      <select className="select" aria-label="Add to the rule" value=""
        onChange={(e) => {
          const picked = options.find((o) => String(o.id) === e.target.value)!
          onChange([...value, picked.id])
        }}>
        <option value="">Add…</option>
        {options.filter((o) => !value.includes(o.id))
          .map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
      </select>
    </>
  )
}

function CheckResult({ check }: { check: RuleCheck }) {
  const { before, after } = check
  return (
    <div className={`rule-check alert ${check.verdict === 'ok' ? 'alert-ok' : 'alert-warn'}`} role="status">
      <strong>{check.summary}</strong>
      <p className="small">
        Without the rule: {before.placed} of {before.classes} classes placed, soft
        score {before.soft_score}. With it: {after.placed} of {after.classes}, soft
        score {after.soft_score}. The rule applies to {check.applies_to} class
        {check.applies_to === 1 ? '' : 'es'}.
      </p>
      {check.lost.length > 0 && (
        <ul>
          {check.lost.map((u) => (
            <li key={`${u.course_code}-${u.class_index}`}>
              <b>{u.course_code}</b> ({REASON_LABELS[u.code] ?? u.code}): {u.message}
            </li>
          ))}
        </ul>
      )}
      {!check.certain && (
        <p className="small">
          The solver hit its time limit, so these numbers can be off by a class or two.
        </p>
      )}
      {check.advice && (
        <p className="advice"><b>Suggestion (written by AI from the result above):</b> {check.advice}</p>
      )}
    </div>
  )
}
