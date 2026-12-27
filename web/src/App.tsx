import { useCallback, useEffect, useState } from 'react'
import { ChatScreen } from './ChatScreen'
import { ConnectApps } from './ConnectApps'
import { MyAIs } from './MyAIs'
import { SettingsScreen } from './SettingsScreen'
import { Setup } from './Setup'
import { UsageScreen } from './UsageScreen'
import { api, sayProblem, startTheme } from './api'
import type { AICard, AppState, ChatInfo, Settings } from './types'
import { Button, Confirm, Icon, IconButton, Notice, statusText } from './ui'
import { type Chats, useChats } from './useChats'

const SCREENS = { ais: 'My AIs', usage: 'Usage', connect: 'Connect other apps', settings: 'Settings' } as const
type Screen = 'chat' | keyof typeof SCREENS

function useTheme(theme: Settings['theme'] | undefined) {
  useEffect(() => {
    const dark = matchMedia('(prefers-color-scheme: dark)')
    const wanted = theme ?? startTheme ?? 'system'
    const paint = () => {
      document.documentElement.dataset.theme = wanted === 'system' ? (dark.matches ? 'dark' : 'light') : wanted
    }
    paint()
    dark.addEventListener('change', paint)
    return () => dark.removeEventListener('change', paint)
  }, [theme])
}

/** Counts down the resting time, and asks again when an AI should be back. */
function useCountdown(ais: AICard[] | undefined, refresh: () => void) {
  const [now, setNow] = useState(() => Date.now())
  const [since, setSince] = useState(now)
  useEffect(() => {
    setSince(Date.now())
    setNow(Date.now())
  }, [ais])
  const resting = ais?.some((a) => a.status === 'resting')
  useEffect(() => {
    if (!resting) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [resting])
  const passed = (now - since) / 1000
  const back = ais?.some((a) => a.status === 'resting' && (a.seconds_left ?? 0) - passed <= -0.5)
  useEffect(() => {
    if (back) refresh()
  }, [back, refresh])
  return ais?.map((a) => (a.status === 'resting' ? { ...a, seconds_left: Math.max(0, (a.seconds_left ?? 0) - passed) } : a))
}

export function App() {
  const [state, setState] = useState<AppState | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [screen, setScreen] = useState<Screen>('chat')
  const [menu, setMenu] = useState(false)

  const load = useCallback(async () => {
    try {
      setState(await api<AppState>('GET', '/state'))
      setProblem(null)
    } catch (error) {
      setProblem(sayProblem(error))
    }
  }, [])
  useEffect(() => {
    load()
  }, [load])

  const setAIs = useCallback((ais: AICard[]) => setState((s) => s && { ...s, ais }), [])
  const refreshAIs = useCallback(() => {
    api<AICard[]>('GET', '/ais').then(setAIs, () => {})
  }, [setAIs])
  const chats = useChats(refreshAIs)
  const ais = useCountdown(state?.ais, refreshAIs)
  useTheme(state?.settings.theme)

  if (problem)
    return (
      <main className="mx-auto max-w-[480px] px-5 py-[20vh]">
        <Notice kind="problem">{problem}</Notice>
        <Button className="mt-4" onClick={load}>
          Try again
        </Button>
      </main>
    )
  if (!state || !ais) return <p className="waiting pt-[40vh] text-center text-muted">Opening LLM Gateway</p>

  if (ais.length === 0 && screen === 'chat' && chats.list?.length === 0 && !chats.search)
    return <Setup kinds={state.kinds} onDone={setAIs} />

  const go = (to: Screen) => {
    setScreen(to)
    setMenu(false)
  }

  return (
    <div className="grid h-full min-[760px]:grid-cols-[248px_1fr]">
      <Side chats={chats} screen={screen} go={go} open={menu} close={() => setMenu(false)} />
      <main className="flex min-h-0 min-w-0 flex-col">
        <div className="flex items-center gap-2 border-b border-line px-3 py-2 min-[760px]:px-6">
          <IconButton label="Open the menu" icon="menu" className="min-[760px]:hidden" onClick={() => setMenu(true)} />
          <Lineup ais={ais} using={chats.current.messages.at(-1)?.about?.ai_id} open={() => go('ais')} />
        </div>
        <div className="min-h-0 flex-1">
          {screen === 'chat' && (
            <ChatScreen chats={chats} ready={ais.filter((a) => a.status === 'ready').map((a) => a.name)} openAIs={() => go('ais')} />
          )}
          {screen === 'ais' && <MyAIs ais={ais} kinds={state.kinds} onChange={setAIs} />}
          {screen === 'usage' && <UsageScreen />}
          {screen === 'connect' && <ConnectApps />}
          {screen === 'settings' && (
            <SettingsScreen
              settings={state.settings}
              version={state.version}
              onChange={(settings) => setState({ ...state, settings })}
              onDeleted={() => {
                chats.forgetAll()
                go('chat')
                load()
              }}
            />
          )}
        </div>
      </main>
    </div>
  )
}

/** Your AIs in the order they are tried. The one that answered this chat is marked. */
function Lineup({ ais, using, open }: { ais: AICard[]; using?: string; open: () => void }) {
  const main = ais.find((a) => a.id === using) ?? ais.find((a) => a.status === 'ready') ?? ais[0]
  if (!main)
    return (
      <Button look="quiet" onClick={open}>
        Add an AI to start chatting
      </Button>
    )
  return (
    <button
      type="button"
      onClick={open}
      title="Open My AIs"
      className="min-w-0 overflow-hidden rounded-control px-2 py-1 text-left hover:bg-soft"
    >
      <span className="sr-only">Your AIs, in the order they are tried: </span>
      <span className="flex items-center">
        {ais.map((ai, i) => {
          const now = ai.id === using && ai.status === 'ready'
          return (
            <span
              key={ai.id}
              className={`flex items-center gap-2 whitespace-nowrap ${ai === main ? '' : 'max-[760px]:hidden'} ${now ? 'text-accent' : ''}`}
            >
              {i > 0 && <span className="mx-3 h-px w-6 bg-edge max-[760px]:hidden" aria-hidden="true" />}
              <Icon name={ai.status} size={15} />
              <span className="font-semibold">{ai.name}</span>
              <span className={`text-sm tabular-nums ${now ? '' : 'text-muted'}`}>
                {now ? 'In use' : statusText(ai.status, ai.seconds_left)}
              </span>
            </span>
          )
        })}
      </span>
    </button>
  )
}

function groupByDay(list: ChatInfo[]) {
  const today = new Date().setHours(0, 0, 0, 0) / 1000
  const groups: [string, ChatInfo[]][] = [
    ['Today', list.filter((c) => c.changed >= today)],
    ['Yesterday', list.filter((c) => c.changed < today && c.changed >= today - 86400)],
    ['Earlier', list.filter((c) => c.changed < today - 86400)],
  ]
  return groups.filter(([, chats]) => chats.length)
}

function Side({ chats, screen, go, open, close }: {
  chats: Chats
  screen: Screen
  go: (s: Screen) => void
  open: boolean
  close: () => void
}) {
  const [deleting, setDeleting] = useState<ChatInfo | null>(null)
  useEffect(() => {
    if (!open) return
    const escape = (e: KeyboardEvent) => e.key === 'Escape' && close()
    addEventListener('keydown', escape)
    return () => removeEventListener('keydown', escape)
  }, [open, close])

  const row = 'min-w-0 flex-1 truncate rounded-control px-2.5 py-1.5 text-left hover:bg-soft'
  return (
    <>
      {open && <div className="fixed inset-0 z-10 bg-black/50 min-[760px]:hidden" onClick={close} />}
      <nav
        aria-label="Chats and screens"
        className={`z-20 flex min-h-0 flex-col gap-4 border-r border-line bg-bg px-3 py-4 max-[760px]:fixed max-[760px]:inset-y-0 max-[760px]:left-0 max-[760px]:w-[280px] ${open ? '' : 'max-[760px]:hidden'}`}
      >
        <div className="flex gap-2">
          <Button
            look="main"
            className="flex-1"
            onClick={() => {
              chats.newChat()
              go('chat')
            }}
          >
            New chat
          </Button>
          <IconButton label="Close the menu" icon="close" className="min-[760px]:hidden" onClick={close} />
        </div>
        <input
          type="search"
          value={chats.search}
          onChange={(e) => chats.setSearch(e.target.value)}
          placeholder="Search chats"
          aria-label="Search chats"
          className="min-h-9 w-full rounded-control border border-edge bg-surface px-2.5"
        />
        <div className="-mx-1 min-h-0 flex-1 overflow-y-auto px-1">
          {chats.problem && <Notice kind="problem">{chats.problem}</Notice>}
          {chats.list?.length === 0 && (
            <p className="px-2.5 text-muted">{chats.search ? 'No chat has these words.' : 'Your chats will be listed here.'}</p>
          )}
          {groupByDay(chats.list ?? []).map(([day, list]) => (
            <section key={day} className="mb-3">
              <h2 className="px-2.5 pb-1 text-sm text-muted">{day}</h2>
              <ul>
                {list.map((chat) => {
                  const here = screen === 'chat' && chat.id === chats.current.id
                  return (
                    <li key={chat.id} className={`group flex items-center rounded-control ${here ? 'bg-soft' : ''}`}>
                      <button
                        type="button"
                        aria-current={here ? 'page' : undefined}
                        title={chat.title}
                        className={`${row} ${here ? 'font-semibold' : ''}`}
                        onClick={() => {
                          chats.show(chat.id)
                          go('chat')
                        }}
                      >
                        {chat.title}
                      </button>
                      <IconButton
                        label={`Delete ${chat.title}`}
                        icon="trash"
                        className="opacity-0 group-focus-within:opacity-100 group-hover:opacity-100 [@media(hover:none)]:opacity-100"
                        onClick={() => setDeleting(chat)}
                      />
                    </li>
                  )
                })}
              </ul>
            </section>
          ))}
        </div>
        <ul className="border-t border-line pt-3">
          {Object.entries(SCREENS).map(([id, name]) => (
            <li key={id} className="flex">
              <button
                type="button"
                aria-current={screen === id ? 'page' : undefined}
                className={`${row} ${screen === id ? 'bg-soft font-semibold' : ''}`}
                onClick={() => go(id as Screen)}
              >
                {name}
              </button>
            </li>
          ))}
        </ul>
      </nav>
      {deleting && (
        <Confirm
          title="Delete this chat?"
          yes="Delete"
          onNo={() => setDeleting(null)}
          onYes={() => {
            chats.remove(deleting.id)
            setDeleting(null)
          }}
        >
          "{deleting.title}" is removed from this computer. You cannot undo it.
        </Confirm>
      )}
    </>
  )
}
