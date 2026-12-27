import { DndContext, type DragEndEvent, KeyboardSensor, PointerSensor, closestCenter, useSensor, useSensors } from '@dnd-kit/core'
import { SortableContext, arrayMove, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { useState } from 'react'
import { AddLocal, AddOnline } from './AddAI'
import { PickKind } from './Setup'
import { api, sayProblem } from './api'
import type { AICard, Kind } from './types'
import { Button, Confirm, Icon, IconButton, Notice, Page, statusText } from './ui'

type Said = { kind: 'good' | 'problem' | 'info'; text: string }

export function MyAIs({ ais, kinds, onChange }: { ais: AICard[]; kinds: Kind[]; onChange: (ais: AICard[]) => void }) {
  const [adding, setAdding] = useState(false)
  const [said, setSaid] = useState<Said | null>(null)
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )
  const left = kinds.filter((k) => !ais.some((a) => a.id === k.id))

  async function reorder(from: number, to: number) {
    const next = arrayMove(ais, from, to)
    onChange(next)
    try {
      onChange(await api('PUT', '/ais/order', { ids: next.map((a) => a.id) }))
    } catch (error) {
      onChange(ais)
      setSaid({ kind: 'problem', text: sayProblem(error) })
    }
  }

  const dropped = ({ active, over }: DragEndEvent) => {
    if (!over || over.id === active.id) return
    const place = (id: unknown) => ais.findIndex((a) => a.id === id)
    reorder(place(active.id), place(over.id))
  }

  return (
    <Page title="My AIs" about="The first AI answers. If it cannot, the next one down takes over.">
      {ais.length === 0 && <p>You have no AIs yet. Add one below to start chatting.</p>}
      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={dropped}>
        <SortableContext items={ais} strategy={verticalListSortingStrategy}>
          <ol className="flex flex-col gap-3">
            {ais.map((ai, i) => (
              <Card
                key={ai.id}
                ai={ai}
                kind={kinds.find((k) => k.id === ai.id)!}
                onChange={onChange}
                up={i > 0 ? () => reorder(i, i - 1) : undefined}
                down={i < ais.length - 1 ? () => reorder(i, i + 1) : undefined}
              />
            ))}
          </ol>
        </SortableContext>
      </DndContext>
      {said && (
        <div className="mt-4">
          <Notice kind={said.kind}>{said.text}</Notice>
        </div>
      )}
      {left.length > 0 && (
        <section className="mt-8">
          {adding ? (
            <AddPanel
              kinds={left}
              close={() => setAdding(false)}
              onAdded={(next, text) => {
                onChange(next)
                setAdding(false)
                setSaid({ kind: 'good', text })
              }}
            />
          ) : (
            <Button look="main" onClick={() => setAdding(true)}>
              Add an AI
            </Button>
          )}
        </section>
      )}
    </Page>
  )
}

function AddPanel({ kinds, onAdded, close }: {
  kinds: Kind[]
  onAdded: (ais: AICard[], text: string) => void
  close: () => void
}) {
  const [kind, setKind] = useState(kinds[0])
  return (
    <>
      <h2 className="mb-3 text-lg font-semibold">Add {kinds.length > 1 ? 'an AI' : kind.needs_key ? kind.name : 'an AI on this computer'}</h2>
      {kinds.length > 1 && <PickKind kinds={kinds} value={kind} onChange={setKind} />}
      {kind.needs_key ? (
        <AddOnline key={kind.id} kind={kind} onAdded={onAdded} />
      ) : (
        <AddLocal onAdded={onAdded} />
      )}
      <Button look="quiet" className="mt-4 -ml-3.5" onClick={close}>
        Cancel
      </Button>
    </>
  )
}

function Card({ ai, kind, up, down, onChange }: {
  ai: AICard
  kind: Kind
  up?: () => void
  down?: () => void
  onChange: (ais: AICard[]) => void
}) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({ id: ai.id })
  const [busy, setBusy] = useState(false)
  const [said, setSaid] = useState<Said | null>(null)
  const [models, setModels] = useState<{ id: string }[] | null>(null)
  const [newKey, setNewKey] = useState(false)
  const [removing, setRemoving] = useState(false)

  const work = async (job: () => Promise<void>) => {
    setBusy(true)
    setSaid(null)
    try {
      await job()
    } catch (error) {
      setSaid({ kind: 'problem', text: sayProblem(error) })
      api<AICard[]>('GET', '/ais').then(onChange, () => {})
    }
    setBusy(false)
  }
  const change = (values: object) => work(async () => onChange(await api('PATCH', `/ais/${ai.id}`, values)))
  const test = () =>
    work(async () => {
      const r = await api<{ warning: string | null; seconds: number; ais: AICard[] }>('POST', `/ais/${ai.id}/test`)
      onChange(r.ais)
      setSaid(r.warning ? { kind: 'info', text: r.warning } : { kind: 'good', text: `It answered in ${r.seconds} seconds.` })
    })

  const wrong = ai.status === 'key_problem'
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={`rounded-panel border bg-surface p-4 ${isDragging ? 'relative z-10 border-accent' : 'border-line'}`}
    >
      <div className="flex items-start gap-2">
        <button
          type="button"
          ref={setActivatorNodeRef}
          {...attributes}
          {...listeners}
          aria-label={`Drag ${ai.name} to change the order`}
          className="mt-0.5 cursor-grab touch-none rounded-control py-1 text-muted hover:text-ink max-sm:hidden"
        >
          <Icon name="grip" />
        </button>
        <div className="min-w-0 flex-1">
          <h2 className="text-lg leading-snug font-semibold">{ai.name}</h2>
          <p className="wrap-anywhere text-muted">
            {ai.model}
            {ai.last_four && <span className="whitespace-nowrap">, key ending in {ai.last_four}</span>}
          </p>
        </div>
        <span
          className={`mt-0.5 flex items-center gap-1.5 whitespace-nowrap tabular-nums ${wrong ? 'text-problem' : ai.status === 'ready' ? 'text-accent' : 'text-muted'}`}
        >
          <Icon name={ai.status} size={16} />
          {statusText(ai.status, ai.seconds_left)}
        </span>
      </div>
      {ai.why && <p className={`mt-2 ${wrong ? 'text-problem' : 'text-muted'}`}>{ai.why}</p>}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {wrong && ai.needs_key && !newKey && (
          <Button look="main" onClick={() => setNewKey(true)}>
            Paste a new key
          </Button>
        )}
        <Button busy={busy} onClick={test}>
          {busy ? 'Working' : 'Test'}
        </Button>
        <Button disabled={busy} onClick={() => change({ paused: ai.status !== 'paused' })}>
          {ai.status === 'paused' ? 'Turn on' : 'Pause'}
        </Button>
        <Button
          disabled={busy}
          onClick={() => (models ? setModels(null) : work(async () => setModels(await api('GET', `/ais/${ai.id}/models`))))}
        >
          {ai.needs_key ? 'Model and price' : 'Change model'}
        </Button>
        <Button look="quiet" disabled={busy} onClick={() => setRemoving(true)}>
          Remove
        </Button>
        <span className="ml-auto flex">
          <IconButton label={`Move ${ai.name} up`} icon="up" disabled={!up} onClick={up} />
          <IconButton label={`Move ${ai.name} down`} icon="down" disabled={!down} onClick={down} />
        </span>
      </div>
      {models && ai.needs_key && (
        <label className="mt-3 flex items-start gap-2">
          <input
            type="checkbox"
            className="mt-1.5 size-4 accent-accent"
            checked={!ai.free_plan}
            disabled={busy}
            onChange={(e) => change({ free_plan: !e.target.checked })}
          />
          <span>
            I pay for this key
            <span className="block text-muted">Then the Usage screen adds up what your answers cost.</span>
          </span>
        </label>
      )}
      {models && (
        <label className="mt-3 block">
          <span className="font-semibold">Model</span>
          <select
            value={ai.model}
            disabled={busy}
            onChange={(e) => change({ model: e.target.value }).then(() => setModels(null))}
            className="mt-1 block min-h-9 w-full rounded-control border border-edge bg-surface px-2"
          >
            {models.map((m) => (
              <option key={m.id}>{m.id}</option>
            ))}
          </select>
        </label>
      )}
      {newKey && (
        <div className="mt-4">
          <AddOnline
            kind={kind}
            onAdded={(next, text) => {
              onChange(next)
              setNewKey(false)
              setSaid({ kind: 'good', text })
            }}
          />
        </div>
      )}
      {said && (
        <div className="mt-3">
          <Notice kind={said.kind}>{said.text}</Notice>
        </div>
      )}
      {removing && (
        <Confirm
          title={`Remove ${ai.name}?`}
          yes="Remove"
          onNo={() => setRemoving(false)}
          onYes={() => {
            setRemoving(false)
            work(async () => onChange(await api('DELETE', `/ais/${ai.id}`)))
          }}
        >
          {ai.needs_key
            ? 'Its key is deleted from this computer. Your chats stay.'
            : 'The model stays in Ollama, and your chats stay here.'}
        </Confirm>
      )}
    </li>
  )
}
