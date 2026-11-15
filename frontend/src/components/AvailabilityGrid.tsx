import { DAY_NAMES } from '../types'
import type { TimeSlot } from '../types'

/** Week grid of tick boxes: the slots an instructor can teach in (H5).
 *  A day header ticks the whole day, or clears it when it is already full. */
export default function AvailabilityGrid(
  { slots, value, onChange }:
  { slots: TimeSlot[]; value: number[]; onChange: (ids: number[]) => void },
) {
  if (slots.length === 0) return <p className="muted">No time slots defined yet.</p>

  const days = [...new Set(slots.map((s) => s.day))].sort((a, b) => a - b)
  const hours = [...new Set(slots.map((s) => s.hour))].sort((a, b) => a - b)

  function toggleDay(d: number) {
    const ids = slots.filter((s) => s.day === d).map((s) => s.id)
    onChange(ids.every((i) => value.includes(i))
      ? value.filter((i) => !ids.includes(i))
      : [...new Set([...value, ...ids])])
  }

  return (
    <div className="grid-scroll">
      <table className="availability">
        <thead>
          <tr>
            <th />
            {days.map((d) => (
              <th key={d}>
                <button type="button" className="link-btn" onClick={() => toggleDay(d)}>
                  {DAY_NAMES[d]}
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {hours.map((h) => (
            <tr key={h}>
              <th>{String(h).padStart(2, '0')}:00</th>
              {days.map((d) => {
                const slot = slots.find((s) => s.day === d && s.hour === h)
                if (!slot) return <td key={d} className="off" />
                const on = value.includes(slot.id)
                return (
                  <td key={d}>
                    <button type="button" className={`slot${on ? ' slot-on' : ''}`}
                      aria-pressed={on} aria-label={`${DAY_NAMES[d]} ${h}:00`}
                      onClick={() => onChange(on
                        ? value.filter((x) => x !== slot.id) : [...value, slot.id])} />
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
