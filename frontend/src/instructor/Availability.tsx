import { useState } from 'react'
import { api } from '../api/client'
import { useAuth, useMe } from '../auth'
import AvailabilityGrid from '../components/AvailabilityGrid'
import { useAsync } from '../components/useAsync'
import { ErrorBox, Spinner } from '../components/ui'
import type { TimeSlot } from '../types'

export default function Availability() {
  const me = useMe()
  const { reload: reloadMe } = useAuth()
  const slots = useAsync<TimeSlot[]>(() => api.timeslots.list(), [])
  const [value, setValue] = useState(me.instructor!.availability_slot_ids ?? [])
  const [error, setError] = useState<unknown>(null)
  const [state, setState] = useState<'idle' | 'saving' | 'saved'>('idle')

  if (slots.loading) return <Spinner />
  if (slots.error) return <ErrorBox error={slots.error} onRetry={slots.reload} />

  async function save() {
    setState('saving'); setError(null)
    try {
      await api.me.setAvailability(value)
      reloadMe(); setState('saved')
    } catch (e) { setError(e); setState('idle') }
  }

  return (
    <>
      <header className="page-head">
        <div>
          <h1>Availability</h1>
          <p className="muted">
            Tick every hour you can teach. This is a rule: you are never scheduled outside it.
          </p>
        </div>
        <button className="btn btn-primary" onClick={save} disabled={state === 'saving'}>
          {state === 'saved' ? 'Saved' : state === 'saving' ? 'Saving…' : 'Save'}
        </button>
      </header>
      {error != null && <ErrorBox error={error} />}
      <div className="panel">
        <p><strong>{value.length} slot(s) selected.</strong> Press a day to tick or clear all of it.</p>
        <AvailabilityGrid slots={slots.data ?? []} value={value}
          onChange={(ids) => { setValue(ids); setState('idle') }} />
      </div>
    </>
  )
}
