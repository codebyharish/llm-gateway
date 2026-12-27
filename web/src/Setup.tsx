// The first thing a new user sees: two clear choices.

import { useState } from 'react'
import { AddLocal, AddOnline } from './AddAI'
import type { AICard, Kind } from './types'
import { Button, Notice } from './ui'

export function Setup({ kinds, onDone }: { kinds: Kind[]; onDone: (ais: AICard[]) => void }) {
  const online = kinds.filter((k) => k.needs_key)
  const [path, setPath] = useState<'online' | 'local' | null>(null)
  const [kind, setKind] = useState(online[0])
  const [ready, setReady] = useState<{ ais: AICard[]; message: string } | null>(null)

  if (ready)
    return (
      <Frame title="You are ready">
        <Notice kind="good">{ready.message}</Notice>
        <p className="mt-4">Add a second AI later in My AIs. Then one can take over when the other's limit is over.</p>
        <Button look="main" autoFocus className="mt-6" onClick={() => onDone(ready.ais)}>
          Start chatting
        </Button>
      </Frame>
    )

  if (!path)
    return (
      <Frame title="Choose your first AI" about="You can add more later. When one stops, the next one takes over.">
        <div className="flex flex-col gap-3">
          <Choice
            title="Use a free online AI"
            text="Quick and clever. You need a free key, and this app shows you where to get it."
            onClick={() => setPath('online')}
          />
          <Choice
            title="Use an AI on this computer"
            text="Private, and works without internet. You need to download about 2 GB."
            onClick={() => setPath('local')}
          />
        </div>
      </Frame>
    )

  return (
    <Frame title={path === 'online' ? `Get a free ${kind.name} key` : 'Use an AI on this computer'}>
      {path === 'online' ? (
        <>
          {online.length > 1 && <PickKind kinds={online} value={kind} onChange={setKind} />}
          <AddOnline key={kind.id} kind={kind} onAdded={(ais, message) => setReady({ ais, message })} />
        </>
      ) : (
        <AddLocal onAdded={(ais, message) => setReady({ ais, message })} />
      )}
      <Button look="quiet" className="mt-6 -ml-3.5" onClick={() => setPath(null)}>
        Back
      </Button>
    </Frame>
  )
}

export function PickKind({ kinds, value, onChange }: { kinds: Kind[]; value: Kind; onChange: (k: Kind) => void }) {
  return (
    <fieldset className="mb-5">
      <legend className="font-semibold">Which AI?</legend>
      <div className="mt-1 flex flex-wrap gap-2">
        {kinds.map((k) => (
          <label
            key={k.id}
            className="cursor-pointer rounded-control border border-edge px-3 py-1.5 has-checked:border-accent has-checked:bg-soft has-checked:font-semibold has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent"
          >
            <input type="radio" name="kind" className="sr-only" checked={k.id === value.id} onChange={() => onChange(k)} />
            {k.name}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

function Frame({ title, about, children }: { title: string; about?: string; children: React.ReactNode }) {
  return (
    <main className="h-full overflow-y-auto">
      <div className="mx-auto max-w-[560px] px-5 py-[12vh]">
        <img src="/icon.svg" alt="" width={44} height={44} />
        <h1 className="mt-6 text-xl font-semibold">{title}</h1>
        {about && <p className="mt-1 text-muted">{about}</p>}
        <div className="mt-8">{children}</div>
      </div>
    </main>
  )
}

function Choice({ title, text, onClick }: { title: string; text: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-panel border border-edge bg-surface px-5 py-4 text-left hover:border-accent hover:bg-soft"
    >
      <span className="text-lg font-semibold">{title}</span>
      <span className="mt-0.5 block text-muted">{text}</span>
    </button>
  )
}
