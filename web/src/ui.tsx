// Small pieces that every screen shares.

import { type ButtonHTMLAttributes, type ReactNode, useEffect, useId, useRef } from 'react'
import type { Status } from './types'

const LOOKS = {
  main: 'bg-accent text-on-accent font-semibold hover:opacity-90',
  plain: 'border border-edge hover:bg-soft',
  quiet: 'text-muted hover:bg-soft hover:text-ink',
  danger: 'border border-problem text-problem hover:bg-soft',
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { look?: keyof typeof LOOKS; busy?: boolean }

export function Button({ look = 'plain', busy, className = '', children, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      aria-busy={busy}
      {...rest}
      disabled={rest.disabled || busy}
      className={`inline-flex min-h-9 items-center justify-center gap-2 rounded-control px-3.5 py-1 whitespace-nowrap disabled:opacity-55 ${LOOKS[look]} ${className}`}
    >
      {children}
    </button>
  )
}

const DRAWINGS = {
  menu: 'M3 5.5h14M3 10h14M3 14.5h14',
  close: 'm5 5 10 10M15 5 5 15',
  up: 'M10 16V4.5M5 9l5-5 5 5',
  down: 'M10 4v11.5M5 11l5 5 5-5',
  trash: 'M4 6h12M8 6V4h4v2M5.5 6l.7 10h7.6l.7-10',
  grip: 'M7.5 5v.01M12.5 5v.01M7.5 10v.01M12.5 10v.01M7.5 15v.01M12.5 15v.01',
  ready: 'm4 10.5 4 4 8-9',
  resting: 'M10 5.5V10l3 2M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Z',
  key_problem: 'M10 8v3.5M10 14v.01M10 3 2.5 16.5h15L10 3Z',
  paused: 'M7 5v10M13 5v10',
}

export function Icon({ name, size = 18 }: { name: keyof typeof DRAWINGS; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth={name === 'grip' ? 2.4 : 1.7}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="shrink-0"
    >
      <path d={DRAWINGS[name]} />
    </svg>
  )
}

export function IconButton({ label, icon, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & {
  label: string
  icon: keyof typeof DRAWINGS
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      {...rest}
      className={`inline-grid size-9 shrink-0 place-items-center rounded-control text-muted hover:bg-soft hover:text-ink disabled:opacity-40 ${rest.className ?? ''}`}
    >
      <Icon name={icon} />
    </button>
  )
}

export function timeLeft(seconds: number) {
  if (seconds < 60) return `${Math.max(1, Math.round(seconds))} sec`
  if (seconds < 3600) return `${Math.ceil(seconds / 60)} min`
  return `${Math.ceil(seconds / 3600)} hr`
}

export function statusText(status: Status, seconds: number | null) {
  if (status === 'resting') return `Resting, ${timeLeft(seconds ?? 0)}`
  return { ready: 'Ready', key_problem: 'Key problem', paused: 'Paused' }[status]
}

/** A message about something that happened. Errors are read out at once by screen readers. */
export function Notice({ kind = 'info', children }: { kind?: 'info' | 'problem' | 'good'; children: ReactNode }) {
  const colour = kind === 'problem' ? 'text-problem' : kind === 'good' ? 'text-accent' : 'text-muted'
  return (
    <div role={kind === 'problem' ? 'alert' : 'status'} className={`flex items-start gap-2 ${colour}`}>
      {kind !== 'info' && (
        <span className="mt-1">
          <Icon name={kind === 'good' ? 'ready' : 'key_problem'} size={16} />
        </span>
      )}
      <div className="min-w-0">{children}</div>
    </div>
  )
}

export function Switch({ label, help, on, onChange }: {
  label: string
  help: string
  on: boolean
  onChange: (on: boolean) => void
}) {
  const id = useId()
  return (
    <div className="flex items-start justify-between gap-6">
      <div>
        <label htmlFor={id} className="font-semibold">
          {label}
        </label>
        <p id={`${id}-help`} className="text-muted">
          {help}
        </p>
      </div>
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={on}
        aria-describedby={`${id}-help`}
        onClick={() => onChange(!on)}
        className="mt-0.5 flex shrink-0 items-center gap-2"
      >
        <span className="w-6 text-right text-sm text-muted">{on ? 'On' : 'Off'}</span>
        <span className={`flex h-6 w-11 items-center rounded-full border p-0.5 ${on ? 'justify-end border-accent bg-accent' : 'border-edge bg-surface'}`}>
          <span className={`size-4.5 rounded-full ${on ? 'bg-on-accent' : 'bg-edge'}`} />
        </span>
      </button>
    </div>
  )
}

/** Asks before doing something that cannot be undone. */
export function Confirm({ title, children, yes, onYes, onNo }: {
  title: string
  children: ReactNode
  yes: string
  onYes: () => void
  onNo: () => void
}) {
  const box = useRef<HTMLDialogElement>(null)
  useEffect(() => box.current?.showModal(), [])
  return (
    <dialog
      ref={box}
      aria-labelledby="confirm-title"
      onClose={onNo}
      className="m-auto w-[min(420px,calc(100vw-32px))] rounded-panel border border-line bg-surface p-6 text-ink backdrop:bg-black/50"
    >
      <h2 id="confirm-title" className="text-lg font-semibold">
        {title}
      </h2>
      <div className="mt-2 text-muted">{children}</div>
      <div className="mt-6 flex justify-end gap-2">
        <Button autoFocus onClick={onNo}>
          Keep
        </Button>
        <Button look="danger" onClick={onYes}>
          {yes}
        </Button>
      </div>
    </dialog>
  )
}

export function Page({ title, about, children }: { title: string; about: string; children: ReactNode }) {
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-[760px] px-4 py-8 sm:px-6">
        <h1 className="text-xl font-semibold">{title}</h1>
        <p className="mt-1 max-w-[60ch] text-muted">{about}</p>
        <div className="mt-8">{children}</div>
      </div>
    </div>
  )
}
