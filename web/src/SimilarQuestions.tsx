import { useCallback, useEffect, useState } from 'react'
import { api, sayProblem, stream } from './api'
import type { OllamaFacts } from './types'
import { Button, Notice } from './ui'

type Step = { type: 'progress'; done: number; total: number } | { type: 'done' } | { type: 'failed'; message: string }

/** Says whether similar questions can be matched too, and offers the small model that this needs. */
export function SimilarQuestions() {
  const [facts, setFacts] = useState<OllamaFacts | null>(null)
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  const look = useCallback(async () => {
    try {
      setFacts(await api<OllamaFacts>('GET', '/ollama'))
    } catch (error) {
      setProblem(sayProblem(error))
    }
  }, [])
  useEffect(() => {
    look()
  }, [look])

  const download = async () => {
    setProblem(null)
    setProgress({ done: 0, total: 0 })
    try {
      for await (const step of stream<Step>('/ollama/download', { model: facts!.similar.model })) {
        if (step.type === 'progress') setProgress(step)
        if (step.type === 'failed') setProblem(step.message)
      }
      await look()
    } catch (error) {
      setProblem(sayProblem(error))
    }
    setProgress(null)
  }

  if (problem) return <Notice kind="problem">{problem}</Notice>
  if (!facts) return null
  if (facts.similar.ready)
    return <Notice kind="good">Similar questions are matched too, like "What is recursion?" and "Explain recursion".</Notice>
  return (
    <div className="text-muted">
      <p>
        Now only the exact same question is matched.{' '}
        {facts.running
          ? 'To match similar questions too, download a small model (0.3 GB).'
          : 'To match similar questions too, Ollama must be open on this computer.'}
      </p>
      <div className="mt-2">
        {!facts.running && <Button onClick={look}>Check again</Button>}
        {facts.running && !progress && <Button onClick={download}>Download 0.3 GB</Button>}
        {progress && (
          <progress
            aria-label="Downloading the small model"
            className="block h-2 w-full accent-accent"
            max={progress.total || undefined}
            value={progress.total ? progress.done : undefined}
          />
        )}
      </div>
    </div>
  )
}
