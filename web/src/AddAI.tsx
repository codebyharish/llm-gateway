// Adding an AI. The first-time setup and the My AIs screen both use this.

import { type FormEvent, useCallback, useEffect, useId, useState } from 'react'
import { api, openLink, sayProblem, stream } from './api'
import type { AICard, Kind, OllamaFacts } from './types'
import { Button, Notice } from './ui'

type Added = (ais: AICard[], message: string) => void

export function AddOnline({ kind, onAdded }: { kind: Kind; onAdded: Added }) {
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const id = useId()

  async function test(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setProblem(null)
    try {
      const reply = await api<{ warning: string | null; ais: AICard[] }>('POST', '/ais', { kind: kind.id, key })
      onAdded(reply.ais, reply.warning ?? `${kind.name} answered. It is ready to use.`)
    } catch (error) {
      setProblem(sayProblem(error))
    }
    setBusy(false)
  }

  return (
    <form onSubmit={test} className="flex flex-col gap-5">
      <ol className="flex list-decimal flex-col gap-1 pl-5 marker:text-muted">
        {kind.steps.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      <Button className="self-start" onClick={() => openLink(kind.key_page!).catch((e) => setProblem(sayProblem(e)))}>
        Open the {kind.name} key page
      </Button>
      <div>
        <label htmlFor={id} className="font-semibold">
          {kind.name} key
        </label>
        <div className="mt-1 flex flex-wrap gap-2">
          <input
            id={id}
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={key}
            onChange={(e) => setKey(e.target.value)}
            aria-describedby={`${id}-help`}
            aria-invalid={!!problem}
            className="min-h-9 min-w-0 flex-1 basis-60 rounded-control border border-edge bg-surface px-3"
          />
          <Button type="submit" look="main" busy={busy} disabled={!key.trim()}>
            {busy ? 'Testing' : 'Test key'}
          </Button>
        </div>
        <p id={`${id}-help`} className="mt-2 text-sm text-muted">
          Your key is kept in Windows Credential Manager on this computer. {kind.good_to_know}
        </p>
      </div>
      {problem && <Notice kind="problem">{problem}</Notice>}
    </form>
  )
}

export function AddLocal({ onAdded }: { onAdded: Added }) {
  const [facts, setFacts] = useState<OllamaFacts | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null)
  const [chosen, setChosen] = useState('')

  const look = useCallback(async () => {
    try {
      const found = await api<OllamaFacts>('GET', '/ollama')
      setFacts(found)
      return found
    } catch (error) {
      setProblem(sayProblem(error))
    }
  }, [])
  useEffect(() => {
    look()
  }, [look])

  const work = async (name: string, job: () => Promise<void>) => {
    setBusy(name)
    setProblem(null)
    try {
      await job()
    } catch (error) {
      setProblem(sayProblem(error))
    }
    setBusy(null)
  }

  const use = (model: string) =>
    work('use', async () => {
      const reply = await api<{ ais: AICard[] }>('POST', '/ais', { kind: 'ollama', model })
      onAdded(reply.ais, `${model} answered. It is ready to use.`)
    })

  const start = () =>
    work('start', async () => {
      await api('POST', '/ollama/start')
      for (let i = 0; i < 20; i++) {
        if ((await look())?.running) return
        await new Promise((r) => setTimeout(r, 500))
      }
      setProblem('Ollama did not start. Open it from the Start menu, then press Check again.')
    })

  const download = (model: string) =>
    work(model, async () => {
      setProgress({ done: 0, total: 0 })
      type Step = { type: 'progress'; done: number; total: number } | { type: 'done' } | { type: 'failed'; message: string }
      let failed = false
      for await (const step of stream<Step>('/ollama/download', { model })) {
        if (step.type === 'progress') setProgress(step)
        if (step.type === 'failed') {
          failed = true
          setProblem(step.message)
        }
      }
      setProgress(null)
      if (!failed) {
        await look()
        await use(model)
      }
    })

  if (!facts)
    return problem ? <Notice kind="problem">{problem}</Notice> : <p className="waiting text-muted">Looking for Ollama</p>

  const missing = facts.choices.filter((c) => !facts.installed.includes(c.id))
  const model = chosen || facts.choices.find((c) => facts.installed.includes(c.id))?.id || facts.installed[0]

  return (
    <div className="flex flex-col gap-5">
      {!facts.found && (
        <>
          <p>
            This needs Ollama, a free program that runs AIs on your computer. Download it, install it, then come
            back here.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button look="main" onClick={() => openLink('https://ollama.com/download/windows')}>
              Open the Ollama download page
            </Button>
            <Button onClick={look}>Check again</Button>
          </div>
        </>
      )}
      {facts.found && !facts.running && (
        <>
          <p>Ollama is installed, but it is closed.</p>
          <div className="flex gap-2">
            <Button look="main" busy={busy === 'start'} onClick={start}>
              {busy === 'start' ? 'Starting' : 'Start Ollama'}
            </Button>
            <Button onClick={look}>Check again</Button>
          </div>
        </>
      )}
      {facts.running && facts.installed.length > 0 && (
        <div>
          <label htmlFor="local-model" className="font-semibold">
            Already on this computer
          </label>
          <div className="mt-1 flex flex-wrap gap-2">
            <select
              id="local-model"
              value={model}
              onChange={(e) => setChosen(e.target.value)}
              className="min-h-9 min-w-0 flex-1 basis-52 rounded-control border border-edge bg-surface px-2"
            >
              {facts.installed.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
            <Button look="main" busy={busy === 'use'} disabled={!!busy} onClick={() => use(model)}>
              {busy === 'use' ? 'Testing' : 'Test and use'}
            </Button>
          </div>
          {busy === 'use' && <p className="mt-2 text-sm text-muted">The first answer is slow, because the model has to load.</p>}
        </div>
      )}
      {facts.running && missing.length > 0 && (
        <section aria-label="Models to download">
          <h3 className="font-semibold">{facts.installed.length ? 'Or download another one' : 'Download a model'}</h3>
          <p className="text-sm text-muted">
            This computer has {facts.memory_gb} GB of memory and {facts.free_gb} GB of free space.
          </p>
          <ul className="mt-2 divide-y divide-line border-y border-line">
            {missing.map((choice) => (
              <li key={choice.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
                <div className="min-w-0 flex-1 basis-52">
                  <span className="font-semibold">{choice.id}</span>
                  <p className={choice.problem ? 'text-problem' : 'text-muted'}>{choice.problem ?? choice.about}</p>
                </div>
                <Button disabled={!!busy || !!choice.problem} onClick={() => download(choice.id)}>
                  Download {choice.download_gb.toFixed(1)} GB
                </Button>
                {busy === choice.id && progress && (
                  <div className="basis-full">
                    <progress
                      aria-label={`Downloading ${choice.id}`}
                      className="block h-2 w-full accent-accent"
                      max={progress.total || undefined}
                      value={progress.total ? progress.done : undefined}
                    />
                    <p className="mt-1 text-sm text-muted tabular-nums">
                      {(progress.done / 1e9).toFixed(1)} of {choice.download_gb.toFixed(1)} GB. Keep this open.
                    </p>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      {problem && <Notice kind="problem">{problem}</Notice>}
    </div>
  )
}
