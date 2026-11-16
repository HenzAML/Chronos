import { useState } from 'react'
import { api } from '../api/client'
import { REASON_LABELS } from '../types'
import type { AgentChange, AgentPlan as Plan, Schedule } from '../types'
import { ErrorBox, Modal, Spinner } from './ui'
import { useAsync } from './useAsync'

/** "Fix with AI": the agent proposes changes, the coordinator ticks them, looks
 *  at a trial timetable, and only then applies them. */
export default function AgentPlan({ onClose }: { onClose: () => void }) {
  const [instructions, setInstructions] = useState<string[]>([])
  const [note, setNote] = useState('')
  // A new instruction asks for a new plan.
  const { data: plan, error: planError, loading } = useAsync<Plan>(
    () => api.agent.plan(instructions), [instructions])
  const [off, setOff] = useState<string[]>([])      // labels of the unticked changes
  const [trial, setTrial] = useState<Schedule | null>(null)
  const [working, setWorking] = useState<'trial' | 'apply' | null>(null)
  const [runError, setError] = useState<unknown>(null)
  const busy = loading ? 'plan' : working
  const error = planError ?? runError
  const setBusy = setWorking

  const chosen: AgentChange[] = plan ? plan.changes.filter((c) => !off.includes(c.label)) : []

  async function run(what: 'trial' | 'apply') {
    setBusy(what); setError(null)
    try {
      if (what === 'trial') setTrial(await api.agent.trial(chosen))
      else {
        await api.agent.apply(chosen)
        window.location.assign('/timetable')    // the new timetable is the latest one
      }
    } catch (e) { setError(e); setBusy(null) } finally { if (what === 'trial') setBusy(null) }
  }

  // A trial left behind would show up as the latest timetable.
  function close() {
    if (trial) api.schedules.remove(trial.id).catch(() => {})
    onClose()
  }

  return (
    <Modal title="Fix with AI" onClose={close} wide>
      {error != null && <ErrorBox error={error} />}
      {busy === 'plan' && (
        <Spinner label="The assistant is trying changes with the solver. This takes about half a minute…" />
      )}

      {plan && busy !== 'plan' && (
        <div className="agent-plan">
          <p>{plan.explanation}</p>
          <p className="muted small">
            Now: {plan.before.placed} of {plan.before.classes} classes placed.
            With every change below: {plan.after.placed} of {plan.after.classes}.
            These numbers come from the solver, not from the AI.
          </p>

          {plan.changes.length === 0 ? (
            <p className="muted">The assistant found no change it is allowed to make that helps.</p>
          ) : (
            <fieldset className="agent-changes" disabled={busy !== null}>
              <legend>Proposed changes — untick any you do not want</legend>
              {plan.changes.map((c) => (
                <label key={c.label} className="toggle">
                  <input type="checkbox" checked={!off.includes(c.label)}
                    onChange={(e) => {
                      setOff(e.target.checked ? off.filter((l) => l !== c.label) : [...off, c.label])
                      setTrial(null)     // the trial was for another set of changes
                    }} />
                  {c.label}
                </label>
              ))}
            </fieldset>
          )}

          {plan.left_out.length > 0 && (
            <details>
              <summary>{plan.left_out.length} class(es) the plan does not solve</summary>
              <ul>
                {plan.left_out.map((u) => (
                  <li key={`${u.course_id}-${u.class_index}`}>
                    <b>{u.course_code}</b> ({REASON_LABELS[u.code] ?? u.code}): {u.message}
                  </li>
                ))}
              </ul>
            </details>
          )}

          {trial && (
            <div className={`alert ${trial.unscheduled_count ? 'alert-warn' : 'alert-ok'}`}
              role="status" aria-label="Trial result">
              <strong>
                Trial timetable: {trial.assignment_count} of {trial.class_count} classes placed.
              </strong>
              <p className="small">
                Nothing is changed yet.{' '}
                <a href="/timetable" target="_blank" rel="noreferrer">Open the trial timetable</a>{' '}
                in a new tab, then apply the changes if it works for you.
              </p>
            </div>
          )}

          <form className="agent-note" onSubmit={(e) => {
            e.preventDefault()
            if (note.trim()) { setInstructions([...instructions, note.trim()]); setNote(''); setTrial(null) }
          }}>
            <label className="field">
              <span className="field-label">Not right? Tell the assistant what to change</span>
              <input className="input" value={note} maxLength={500}
                placeholder="For example: do not change Dr. Somchai's hours"
                onChange={(e) => setNote(e.target.value)} />
            </label>
            {instructions.length > 0 && (
              <p className="muted small">You said: {instructions.join(' · ')}</p>
            )}
            <button className="btn" disabled={busy !== null || !note.trim()}>New plan</button>
          </form>
        </div>
      )}

      <div className="modal-actions">
        <button className="btn" onClick={close}>Close</button>
        {plan && plan.changes.length > 0 && busy !== 'plan' && (trial ? (
          <button className="btn btn-primary" onClick={() => run('apply')} disabled={busy !== null}>
            {busy === 'apply' ? 'Applying…' : `Apply ${chosen.length} change(s) and generate`}
          </button>
        ) : (
          <button className="btn btn-primary" onClick={() => run('trial')}
            disabled={busy !== null || chosen.length === 0}>
            {busy === 'trial' ? 'Solving…' : 'Show trial timetable'}
          </button>
        ))}
      </div>
    </Modal>
  )
}
