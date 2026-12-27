import { type ReactNode, useCallback, useEffect, useState } from 'react'
import { api, sayProblem } from './api'
import type { Day, Usage, UsageRow } from './types'
import { Button, Notice, Page } from './ui'

const number = new Intl.NumberFormat('en-IN')
const short = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 })
const seconds = (ms: number | null) => (ms === null ? '' : `${(ms / 1000).toFixed(1)} s`)

function money(dollars: number) {
  if (dollars === 0) return '$0'
  return dollars < 0.01 ? 'Under $0.01' : `$${dollars.toFixed(2)}`
}

export function UsageScreen() {
  const [days, setDays] = useState(7)
  const [usage, setUsage] = useState<Usage | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      setUsage(await api<Usage>('GET', `/usage?days=${days}`))
      setProblem(null)
    } catch (error) {
      setProblem(sayProblem(error))
    }
  }, [days])
  useEffect(() => {
    load()
    addEventListener('focus', load) // fresh numbers when the user comes back to the window
    return () => removeEventListener('focus', load)
  }, [load])

  return (
    <Page title="Usage" about="Only numbers and names are kept here, never your messages.">
      {problem && (
        <div className="mb-6 flex flex-col items-start gap-3">
          <Notice kind="problem">{problem}</Notice>
          <Button onClick={load}>Try again</Button>
        </div>
      )}
      {!usage && !problem && <p className="waiting text-muted">Loading</p>}
      {usage && usage.recent.length === 0 && <p>Nothing yet. Send a message, and its numbers will be here.</p>}
      {usage && usage.recent.length > 0 && (
        <div className="flex flex-col gap-8">
          <fieldset className="inline-flex self-start overflow-hidden rounded-control border border-edge">
            <legend className="sr-only">Which days</legend>
            {[7, 30].map((n) => (
              <label
                key={n}
                className="cursor-pointer px-4 py-1.5 has-checked:bg-soft has-checked:font-semibold has-focus-visible:underline"
              >
                <input type="radio" name="days" className="sr-only" checked={days === n} onChange={() => setDays(n)} />
                Last {n} days
              </label>
            ))}
          </fieldset>

          <dl className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-[repeat(5,auto)] sm:justify-between">
            <Figure name="Requests">{number.format(usage.requests)}</Figure>
            <Figure name="Tokens">{short.format(usage.input_tokens + usage.output_tokens)}</Figure>
            <Figure name="Cost" note={costNote(usage)}>
              {usage.unknown_costs > 0 && usage.cost === 0 ? 'Unknown' : money(usage.cost)}
            </Figure>
            <Figure name="Saved by a backup">
              {usage.rescues} {usage.rescues === 1 ? 'time' : 'times'}
            </Figure>
            <Figure name="First word after" note="usually">
              {seconds(usage.first_word_ms) || 'No data'}
            </Figure>
          </dl>

          <Chart days={usage.days} />
          <Recent rows={usage.recent} />
        </div>
      )}
    </Page>
  )
}

const costNote = (u: Usage) =>
  u.unknown_costs > 0 ? `${u.unknown_costs} with an unknown price` : u.cost > 0 ? 'estimate' : 'free plans'

function Figure({ name, note, children }: { name: string; note?: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-sm text-muted">{name}</dt>
      <dd className="text-lg font-semibold tabular-nums">{children}</dd>
      {note && <dd className="text-sm text-muted">{note}</dd>}
    </div>
  )
}

const dayName = (day: string, long = false) =>
  new Date(`${day}T12:00`).toLocaleDateString('en-IN', long ? { weekday: 'long', day: 'numeric', month: 'long' } : { day: 'numeric', month: 'short' })

/** A round number at or above the biggest bar, so the top line is easy to read. */
export function roundUp(n: number) {
  if (n <= 5) return 5
  const size = 10 ** Math.floor(Math.log10(n))
  return [1, 2, 3, 4, 5, 8, 10].map((k) => k * size).find((k) => k >= n)!
}

function Chart({ days }: { days: Day[] }) {
  const [at, setAt] = useState<number | null>(null)
  const top = roundUp(Math.max(...days.map((d) => d.requests)))
  const every = Math.ceil(days.length / 7)
  const shown = at === null ? null : days[at]
  return (
    <figure>
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 className="font-semibold">Requests per day</h2>
        <p className="min-h-[1.6em] text-sm text-muted" aria-live="polite">
          {shown && (
            <>
              <strong className="text-ink">{number.format(shown.requests)}</strong> requests and{' '}
              {number.format(shown.tokens)} tokens on {dayName(shown.day, true)}
            </>
          )}
        </p>
      </figcaption>
      <div className="mt-3 flex gap-2">
        <div className="flex h-40 w-8 flex-col justify-between text-right text-sm leading-none text-muted tabular-nums" aria-hidden="true">
          <span>{short.format(top)}</span>
          <span>0</span>
        </div>
        <div className="min-w-0 flex-1">
          <ul className="flex h-40 border-t border-b border-t-line border-b-edge" onMouseLeave={() => setAt(null)}>
            {days.map((d, i) => (
              <li key={d.day} className="flex min-w-0 flex-1">
                <button
                  type="button"
                  aria-label={`${dayName(d.day, true)}: ${d.requests} requests, ${d.tokens} tokens`}
                  onMouseEnter={() => setAt(i)}
                  onFocus={() => setAt(i)}
                  onBlur={() => setAt(null)}
                  className={`flex w-full cursor-default items-end justify-center px-px ${at === i ? 'bg-soft' : ''}`}
                >
                  <span
                    className="block w-full max-w-6 rounded-t-[4px] bg-accent"
                    style={{ height: d.requests ? `max(3px, ${(d.requests / top) * 100}%)` : 0 }}
                  />
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-1 flex text-sm text-muted" aria-hidden="true">
            {days.map((d, i) => (
              <span key={d.day} className="flex w-0 flex-1 justify-center whitespace-nowrap">
                {(days.length - 1 - i) % every === 0 ? dayName(d.day) : ''}
              </span>
            ))}
          </div>
        </div>
      </div>
    </figure>
  )
}

function result(row: UsageRow) {
  if (row.saved_answer) return 'Saved answer'
  if (row.outcome === 'ok') return row.backup ? 'Answered as backup' : 'Answered'
  if (row.outcome === 'stopped') return 'You stopped it'
  if (row.outcome === 'broke') return 'Stopped halfway'
  return row.why ?? 'No answer'
}

function Recent({ rows }: { rows: UsageRow[] }) {
  const cell = 'py-2 pr-5 text-left whitespace-nowrap'
  return (
    <section>
      <h2 className="font-semibold">Recent requests</h2>
      <div className="mt-2 overflow-x-auto" tabIndex={0} role="group" aria-label="Recent requests, can be scrolled sideways">
        <table className="w-full tabular-nums">
          <thead className="border-b border-line text-sm text-muted">
            <tr>
              {['Time', 'From', 'AI', 'Tokens', 'Cost', 'First word', 'Result'].map((name) => (
                <th key={name} scope="col" className={`${cell} font-normal`}>
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const time = new Date(row.at * 1000)
              const today = time.toDateString() === new Date().toDateString()
              return (
                <tr key={row.id} className="border-b border-line">
                  <td className={cell} title={time.toLocaleString('en-IN')}>
                    {today ? time.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' }) : time.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}
                  </td>
                  <td className={`${cell} max-w-40 truncate`}>{row.app === 'chat' ? 'Chat' : row.app}</td>
                  <td className={cell} title={row.model ?? undefined}>
                    {row.ai_name ?? 'None'}
                  </td>
                  <td className={cell}>{row.output_tokens === null ? '0' : number.format((row.input_tokens ?? 0) + row.output_tokens)}</td>
                  <td className={cell}>{row.output_tokens === null ? '$0' : row.cost === null ? 'Unknown' : money(row.cost)}</td>
                  <td className={cell}>{seconds(row.first_word_ms) || 'None'}</td>
                  <td className={cell}>{result(row)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
