import { type ReactNode, useState } from 'react'
import { api, openLink, sayProblem } from './api'
import { SimilarQuestions } from './SimilarQuestions'
import type { Settings } from './types'
import { Button, Confirm, Notice, Page, Switch } from './ui'

export function SettingsScreen({ settings, version, onChange, onDeleted }: {
  settings: Settings
  version: string
  onChange: (s: Settings) => void
  onDeleted: () => void
}) {
  const [said, setSaid] = useState<{ kind: 'good' | 'problem'; text: string } | null>(null)
  const [deleting, setDeleting] = useState(false)

  const work = async (job: () => Promise<void>) => {
    setSaid(null)
    try {
      await job()
    } catch (error) {
      setSaid({ kind: 'problem', text: sayProblem(error) })
    }
  }
  const change = (values: Partial<Settings>) => work(async () => onChange(await api('PATCH', '/settings', values)))

  return (
    <Page title="Settings" about="Everything here stays on this computer.">
      <div className="flex flex-col gap-8">
        <fieldset>
          <legend className="font-semibold">Colours</legend>
          <div className="mt-2 inline-flex overflow-hidden rounded-control border border-edge">
            {(['system', 'light', 'dark'] as const).map((theme) => (
              <label
                key={theme}
                className="cursor-pointer px-4 py-1.5 has-checked:bg-accent has-checked:font-semibold has-checked:text-on-accent has-focus-visible:underline"
              >
                <input
                  type="radio"
                  name="theme"
                  className="sr-only"
                  checked={settings.theme === theme}
                  onChange={() => change({ theme })}
                />
                {{ system: 'Same as Windows', light: 'Light', dark: 'Dark' }[theme]}
              </label>
            ))}
          </div>
        </fieldset>

        <Switch
          label="Save chats"
          help="Keeps your chats in the list. When off, new messages are gone when you close the app."
          on={settings.save_chats}
          onChange={(save_chats) => change({ save_chats })}
        />

        <Switch
          label="Hide private details"
          help="Swaps emails, Indian phone numbers and API keys for labels like [email 1] before a message goes to an online AI. Works for connected apps too. It can miss some, so still check what you send."
          on={settings.hide_private}
          onChange={(hide_private) => change({ hide_private })}
        />

        <div className="flex flex-col gap-3">
          <Switch
            label="Reuse saved answers"
            help="When a new chat starts with a question you asked before, you get the saved answer at once and use no tokens. It is marked as a saved answer, and Ask again gets a new one. Works only while Save chats is on."
            on={settings.reuse_answers}
            onChange={(reuse_answers) => change({ reuse_answers })}
          />
          {settings.reuse_answers && <SimilarQuestions />}
        </div>

        <DailyLimit value={settings.daily_limit} onChange={(daily_limit) => change({ daily_limit })} />

        <Part title="My data">
          <p className="text-muted">
            The export has your chats, usage and settings. It never has your keys. Deleting also removes your keys.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button
              onClick={() =>
                work(async () => {
                  const { path } = await api<{ path: string }>('POST', '/export')
                  setSaid({ kind: 'good', text: `Saved to ${path}` })
                })
              }
            >
              Export my data
            </Button>
            <Button look="danger" onClick={() => setDeleting(true)}>
              Delete all my data
            </Button>
          </div>
        </Part>

        {said && <Notice kind={said.kind}>{said.text}</Notice>}

        <Part title="About">
          <p className="text-muted">LLM Gateway version {version}. Your keys and chats are never sent to us.</p>
          <Updates />
        </Part>
      </div>
      {deleting && (
        <Confirm
          title="Delete all your data?"
          yes="Delete everything"
          onNo={() => setDeleting(false)}
          onYes={() => {
            setDeleting(false)
            work(async () => {
              await api('DELETE', '/data')
              onDeleted()
            })
          }}
        >
          This removes every chat, your usage, your settings and your saved keys from this computer. You cannot undo it.
        </Confirm>
      )}
    </Page>
  )
}

function Updates() {
  type Found = { state: 'new' | 'latest' | 'unknown'; message: string; page?: string }
  const [found, setFound] = useState<Found | null>(null)
  const [busy, setBusy] = useState(false)
  const check = async () => {
    setBusy(true)
    try {
      setFound(await api<Found>('POST', '/updates'))
    } catch (error) {
      setFound({ state: 'unknown', message: sayProblem(error) })
    }
    setBusy(false)
  }
  return (
    <div className="mt-3 flex flex-wrap items-center gap-3">
      <Button onClick={check} busy={busy}>
        {busy ? 'Checking' : 'Check for updates'}
      </Button>
      {found && !busy && (
        <Notice kind={found.state === 'latest' ? 'good' : found.state === 'new' ? 'info' : 'problem'}>{found.message}</Notice>
      )}
      {found?.page && !busy && (
        <Button look="main" onClick={() => openLink(found.page!)}>
          Open the download page
        </Button>
      )}
    </div>
  )
}

function DailyLimit({ value, onChange }: { value: number | null; onChange: (n: number | null) => void }) {
  const [text, setText] = useState(value ? String(value) : '')
  const wanted = text.trim() ? Number(text) : null
  const wrong = wanted !== null && !(Number.isInteger(wanted) && wanted > 0)
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        if (!wrong) onChange(wanted)
      }}
    >
      <label htmlFor="daily" className="font-semibold">
        Daily limit in tokens
      </label>
      <p id="daily-help" className="text-muted">
        For the whole app: your chats and your connected apps. 1,000 tokens are about 750 English words. Leave it
        empty for no limit.
      </p>
      <div className="mt-2 flex flex-wrap gap-2">
        <input
          id="daily"
          inputMode="numeric"
          value={text}
          placeholder="No limit"
          aria-describedby="daily-help"
          aria-invalid={wrong}
          onChange={(e) => setText(e.target.value)}
          className="min-h-9 w-40 rounded-control border border-edge bg-surface px-3 tabular-nums"
        />
        <Button type="submit" disabled={wrong || wanted === value}>
          Save
        </Button>
      </div>
      {wrong && <p className="mt-1 text-problem">Use a whole number, like 50000.</p>}
    </form>
  )
}

export function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-line pt-6">
      <h2 className="font-semibold">{title}</h2>
      {children}
    </section>
  )
}
