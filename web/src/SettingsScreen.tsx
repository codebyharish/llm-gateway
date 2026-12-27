import { type ReactNode, useState } from 'react'
import { api, sayProblem } from './api'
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

export function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-line pt-6">
      <h2 className="font-semibold">{title}</h2>
      {children}
    </section>
  )
}
