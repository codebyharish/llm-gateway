import { type FormEvent, type ReactNode, useCallback, useEffect, useState } from 'react'
import { CopyButton } from './Answer'
import { api, sayProblem } from './api'
import type { ConnectedApp } from './types'
import { Button, Confirm, Notice, Page } from './ui'

const FIELD = 'min-h-9 min-w-0 rounded-control border border-edge bg-surface px-3'

export function ConnectApps() {
  const [apps, setApps] = useState<ConnectedApp[] | null>(null)
  const [address, setAddress] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  const [fresh, setFresh] = useState<{ name: string; key: string } | null>(null)
  const [name, setName] = useState('')
  const [limit, setLimit] = useState('20000')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const found = await api<{ address: string; apps: ConnectedApp[] }>('GET', '/apps')
      setApps(found.apps)
      setAddress(found.address)
      setProblem(null)
    } catch (error) {
      setProblem(sayProblem(error))
    }
  }, [])
  useEffect(() => {
    load()
  }, [load])

  async function create(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setProblem(null)
    try {
      const made = await api<{ key: string; apps: ConnectedApp[] }>('POST', '/apps', {
        name: name.trim(),
        tokens_per_minute: Number(limit),
      })
      setApps(made.apps)
      setFresh({ name: name.trim(), key: made.key })
      setName('')
    } catch (error) {
      setProblem(sayProblem(error))
    }
    setBusy(false)
  }

  const goodLimit = Number.isInteger(Number(limit)) && Number(limit) > 0

  return (
    <Page
      title="Connect other apps"
      about="Other tools on this computer can use your AIs too, with the same order and the same backups. This works while LLM Gateway is open, and for text only."
    >
      {!apps && !problem && <p className="waiting text-muted">Loading</p>}
      {problem && (
        <div className="mb-6 flex flex-col items-start gap-3">
          <Notice kind="problem">{problem}</Notice>
          {!apps && <Button onClick={load}>Try again</Button>}
        </div>
      )}
      {apps && (
        <div className="flex flex-col gap-8">
          {fresh && (
            <section aria-label="Your new key" className="rounded-panel border border-accent p-4">
              <h2 className="font-semibold">The key for {fresh.name}</h2>
              <p className="text-muted">Copy it now. For your safety, it is never shown again.</p>
              <Copyable label="Key" text={fresh.key} />
              <Copyable label="Address (some apps call it base URL)" text={address} />
              <Copyable label="Model name" text="auto" />
              <Button className="mt-4" onClick={() => setFresh(null)}>
                I copied the key
              </Button>
            </section>
          )}

          {apps.length > 0 && (
            <ul className="divide-y divide-line border-y border-line">
              {apps.map((app) => (
                <Row key={app.id} app={app} onChange={setApps} onProblem={setProblem} />
              ))}
            </ul>
          )}

          <form onSubmit={create}>
            <h2 className="text-lg font-semibold">{apps.length ? 'Connect another app' : 'Connect your first app'}</h2>
            <div className="mt-3 flex flex-wrap items-end gap-3">
              <label className="flex flex-1 basis-52 flex-col gap-1">
                <span className="font-semibold">App name</span>
                <input className={FIELD} value={name} maxLength={40} onChange={(e) => setName(e.target.value)} />
              </label>
              <label className="flex basis-44 flex-col gap-1">
                <span className="font-semibold">Tokens per minute</span>
                <input
                  className={`${FIELD} tabular-nums`}
                  inputMode="numeric"
                  value={limit}
                  aria-invalid={!goodLimit}
                  onChange={(e) => setLimit(e.target.value)}
                />
              </label>
              <Button type="submit" look="main" busy={busy} disabled={!name.trim() || !goodLimit}>
                Create key
              </Button>
            </div>
            <p className={`mt-2 text-sm ${goodLimit ? 'text-muted' : 'text-problem'}`}>
              {goodLimit
                ? 'The limit stops one app from using up everything. 1,000 tokens are about 750 English words.'
                : 'Use a whole number for the limit, like 20000.'}
            </p>
          </form>

          <section className="border-t border-line pt-6">
            <h2 className="font-semibold">How to use a key</h2>
            <p className="max-w-[60ch] text-muted">
              Look for an "OpenAI compatible" option in the other app's settings. Give it this address, your key, and the
              model name auto.
            </p>
            <Copyable label="Address" text={address} />
            <Copyable label="Example in PowerShell" text={example(address)} block />
          </section>
        </div>
      )}
    </Page>
  )
}

const example = (address: string) => `$key = "PASTE YOUR GATEWAY KEY"
$body = '{"model": "auto", "messages": [{"role": "user", "content": "Say hello"}]}'
$reply = Invoke-RestMethod ${address}/chat/completions -Method Post -Body $body \`
  -ContentType "application/json" -Headers @{Authorization = "Bearer $key"}
$reply.choices[0].message.content`

function Copyable({ label, text, block }: { label: string; text: string; block?: boolean }): ReactNode {
  return (
    <div className="mt-3">
      <div className="flex items-center justify-between">
        <span className="text-sm text-muted">{label}</span>
        {block && <CopyButton text={() => text} />}
      </div>
      <div className="flex items-center gap-1 rounded-control border border-line bg-surface">
        <pre tabIndex={0} className="min-w-0 flex-1 overflow-x-auto px-3 py-2 font-mono text-sm">
          {text}
        </pre>
        {!block && <CopyButton text={() => text} />}
      </div>
    </div>
  )
}

function Row({ app, onChange, onProblem }: {
  app: ConnectedApp
  onChange: (apps: ConnectedApp[]) => void
  onProblem: (text: string) => void
}) {
  const [limit, setLimit] = useState(String(app.tokens_per_minute))
  const [deleting, setDeleting] = useState(false)
  const wanted = Number(limit)
  const changed = wanted !== app.tokens_per_minute
  const work = (job: Promise<ConnectedApp[]>) => job.then(onChange, (e) => onProblem(sayProblem(e)))

  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
      <div className="min-w-0 flex-1 basis-44">
        <h2 className="truncate font-semibold">{app.name}</h2>
        <p className="text-muted">Key ending in {app.last_four}</p>
      </div>
      <form
        className="flex items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          work(api('PATCH', `/apps/${app.id}`, { tokens_per_minute: wanted }))
        }}
      >
        <input
          className={`${FIELD} w-28 text-right tabular-nums`}
          inputMode="numeric"
          aria-label={`Tokens per minute for ${app.name}`}
          value={limit}
          onChange={(e) => setLimit(e.target.value)}
        />
        <span className="text-muted">per minute</span>
        {changed && (
          <Button type="submit" disabled={!Number.isInteger(wanted) || wanted < 1}>
            Save
          </Button>
        )}
      </form>
      <Button look="quiet" onClick={() => setDeleting(true)}>
        Delete
      </Button>
      {deleting && (
        <Confirm
          title={`Disconnect ${app.name}?`}
          yes="Delete key"
          onNo={() => setDeleting(false)}
          onYes={() => {
            setDeleting(false)
            work(api('DELETE', `/apps/${app.id}`))
          }}
        >
          Its key stops working at once. You can make a new one later.
        </Confirm>
      )}
    </li>
  )
}
