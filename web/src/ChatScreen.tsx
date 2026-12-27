import { type FormEvent, type KeyboardEvent, memo, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Answer, CopyButton } from './Answer'
import type { Message } from './types'
import { Button, Icon, Notice } from './ui'
import type { Chats } from './useChats'

const Turn = memo(({ message, coming, retry }: { message: Message; coming: boolean; retry?: () => void }) => {
  if (message.role === 'user')
    return (
      <div className="max-w-[85%] self-end rounded-xl rounded-br-sm bg-soft px-3.5 py-2.5 wrap-anywhere whitespace-pre-wrap">
        <span className="sr-only">You: </span>
        {message.content}
      </div>
    )
  const about = message.about ?? {}
  const unfinished = coming ? null : about.state === 'stopped' ? 'You stopped this answer.' : about.message
  return (
    <div>
      {about.note && <Handover text={about.note} />}
      {!!about.hidden?.length && <HiddenDetails items={about.hidden} from={about.ai_name!} />}
      <Answer text={message.content} />
      {unfinished && (
        <div className="mt-3">
          <Notice kind={about.state === 'broke' ? 'problem' : 'info'}>{unfinished}</Notice>
        </div>
      )}
      <div className="mt-2 flex flex-wrap items-center gap-x-1 text-sm text-muted">
        <span className="flex-1">
          {about.saved && <strong className="font-semibold text-ink">Saved answer. </strong>}
          Answered by {about.ai_name ?? 'an AI you removed'}
          {about.saved && about.at && ` on ${new Date(about.at * 1000).toLocaleDateString('en-IN', { day: 'numeric', month: 'long' })}`}
          {about.model && <span className="max-sm:hidden">, {about.model}</span>}
        </span>
        <CopyButton text={() => message.content} />
        {retry && (
          <Button look="quiet" className="px-2 text-sm" onClick={retry}>
            {about.saved ? 'Ask again' : 'Retry'}
          </Button>
        )}
      </div>
    </div>
  )
})

/** The line across the chat that marks where one AI took over from another. */
function Handover({ text }: { text: string }) {
  return (
    <p className="mb-6 flex items-center gap-3.5 text-center text-sm font-semibold text-accent before:h-px before:min-w-4 before:flex-1 before:bg-accent/45 after:h-px after:min-w-4 after:flex-1 after:bg-accent/45">
      {text}
    </p>
  )
}

function HiddenDetails({ items, from }: { items: { text: string; label: string }[]; from: string }) {
  return (
    <details className="mb-4 text-sm text-muted">
      <summary className="cursor-pointer">
        {items.length === 1 ? '1 private detail was' : `${items.length} private details were`} hidden from {from}
      </summary>
      <ul className="mt-1.5 flex flex-col gap-1 pl-4">
        {items.map(({ text, label }) => (
          <li key={label} className="wrap-anywhere">
            <span className="text-ink">{text}</span> was sent as <span className="text-ink">{label}</span>
          </li>
        ))}
      </ul>
    </details>
  )
}

export function ChatScreen({ chats, ready, openAIs }: {
  chats: Chats
  ready: string[]
  openAIs: () => void
}) {
  const { current } = chats
  const area = useRef<HTMLDivElement>(null)
  const follow = useRef(true)
  const [behind, setBehind] = useState(false)

  const toEnd = () => {
    follow.current = true
    setBehind(false)
    area.current?.scrollTo({ top: area.current.scrollHeight })
  }
  // Follow the answer as it grows, but only while the user is already at the end.
  useLayoutEffect(() => {
    if (follow.current) area.current?.scrollTo({ top: area.current.scrollHeight })
    else setBehind(true)
  }, [current.messages, current.busy, current.failed])
  useLayoutEffect(toEnd, [current.id])

  const last = current.messages.length - 1

  const lastSaid = current.messages[last]?.role === 'assistant'

  return (
    <div className="flex h-full flex-col">
      <div className="relative min-h-0 flex-1">
        <div
          ref={area}
          className="h-full overflow-y-auto px-4 py-8 [scrollbar-gutter:stable_both-edges] sm:px-6"
          onScroll={(e) => {
            const a = e.currentTarget
            follow.current = a.scrollHeight - a.scrollTop - a.clientHeight < 40
            if (follow.current) setBehind(false)
          }}
        >
          <div className="mx-auto flex max-w-[700px] flex-col gap-6">
            {last < 0 && (
              <div className="pt-[18vh] text-center">
                <h1 className="text-xl font-semibold">What do you want to ask?</h1>
                <p className="mt-2 text-muted">
                  {ready.length > 1 && `${ready[0]} will answer first. If it cannot, the next AI takes over.`}
                  {ready.length === 1 && `${ready[0]} will answer.`}
                  {ready.length === 0 && 'None of your AIs is ready right now. Open My AIs to see why.'}
                </p>
              </div>
            )}
            {current.messages.map((message, i) => (
              <Turn
                key={i}
                message={message}
                coming={i === last && !!current.busy}
                retry={i === last && !current.busy ? () => chats.retry() : undefined}
              />
            ))}
            {current.busy === 'waiting' && !lastSaid && (
              <p className="waiting text-muted">
                {current.waitingFor ? `${current.waitingFor} is thinking` : 'Waiting for an answer'}
              </p>
            )}
            {current.failed && (
              <div className="flex flex-col gap-3">
                <Notice kind="problem">{current.failed.message}</Notice>
                <div className="flex flex-wrap gap-2">
                  {current.failed.ask_ai && (
                    <Button look="main" onClick={() => chats.retry(current.failed!.ask_ai!.id)}>
                      Ask {current.failed.ask_ai.name}
                    </Button>
                  )}
                  <Button onClick={() => chats.retry()}>Retry</Button>
                  <Button onClick={openAIs}>Open My AIs</Button>
                </div>
              </div>
            )}
          </div>
        </div>
        {behind && (
          <Button className="absolute bottom-3 left-1/2 -translate-x-1/2 bg-surface text-sm" onClick={toEnd}>
            <Icon name="down" size={16} /> Newest
          </Button>
        )}
      </div>
      <p className="sr-only" role="status">
        {current.busy ? 'An answer is coming.' : lastSaid ? 'The answer is finished.' : ''}
      </p>
      <Writer
        key={current.id}
        busy={!!current.busy}
        onSend={(text) => {
          follow.current = true
          chats.send(text)
        }}
        onStop={chats.stop}
      />
    </div>
  )
}

function Writer({ busy, onSend, onStop }: {
  busy: boolean
  onSend: (text: string) => void
  onStop: () => void
}) {
  const [text, setText] = useState('')
  const box = useRef<HTMLTextAreaElement>(null)
  useEffect(() => box.current?.focus(), [])
  useLayoutEffect(() => {
    const b = box.current!
    b.style.height = 'auto'
    b.style.height = `${Math.min(b.scrollHeight, 200)}px`
  }, [text])

  const send = (e: FormEvent | KeyboardEvent) => {
    e.preventDefault()
    if (busy || !text.trim()) return
    onSend(text.trim())
    setText('')
    box.current?.focus()
  }

  return (
    <form onSubmit={send} className="px-4 pb-4 sm:px-6 sm:pb-5">
      <div className="mx-auto flex max-w-[700px] items-end gap-2 rounded-xl border border-edge bg-surface p-2 focus-within:border-accent">
        <textarea
          ref={box}
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) send(e)
          }}
          placeholder="Ask anything"
          aria-label="Your message. Press Enter to send, or Shift and Enter for a new line."
          className="min-w-0 flex-1 resize-none bg-transparent px-2 py-1.5 outline-none"
        />
        {busy ? (
          <Button onClick={onStop}>Stop</Button>
        ) : (
          <Button look="main" type="submit" disabled={!text.trim()}>
            Send
          </Button>
        )}
      </div>
    </form>
  )
}
