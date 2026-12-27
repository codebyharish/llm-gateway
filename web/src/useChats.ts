// Keeps every open chat. An answer keeps coming even if the user looks at another chat or screen.

import { useCallback, useEffect, useRef, useState } from 'react'
import { api, sayProblem, stream } from './api'
import type { ChatEvent, ChatInfo, Message } from './types'

export type Chat = {
  id: string
  messages: Message[]
  busy: false | 'waiting' | 'answering'
  waitingFor?: string
  failed?: { message: string; ask_ai: { id: string; name: string } | null }
}

const empty = (id: string): Chat => ({ id, messages: [], busy: false })

export function useChats(afterAnswer: () => void) {
  const [list, setList] = useState<ChatInfo[] | null>(null)
  const [search, setSearch] = useState('')
  const [open, setOpen] = useState<Record<string, Chat>>({})
  const [currentId, setCurrentId] = useState(() => crypto.randomUUID() as string)
  const [problem, setProblem] = useState<string | null>(null)
  const stops = useRef<Record<string, AbortController>>({})
  const after = useRef(afterAnswer)
  after.current = afterAnswer

  const change = useCallback((id: string, edit: (chat: Chat) => Chat) => {
    setOpen((all) => ({ ...all, [id]: edit(all[id] ?? empty(id)) }))
  }, [])

  const refresh = useCallback(async (words = search) => {
    try {
      setList(await api<ChatInfo[]>('GET', `/chats?search=${encodeURIComponent(words)}`))
      setProblem(null)
    } catch (error) {
      setProblem(sayProblem(error))
    }
  }, [search])

  useEffect(() => {
    const timer = setTimeout(() => refresh(search), search ? 200 : 0)
    return () => clearTimeout(timer)
  }, [search, refresh])

  async function show(id: string) {
    if (!open[id]) {
      try {
        const messages = await api<Message[]>('GET', `/chats/${id}`)
        change(id, () => ({ ...empty(id), messages }))
      } catch (error) {
        setProblem(sayProblem(error))
        return
      }
    }
    setCurrentId(id)
  }

  async function run(id: string, messages: Message[], fresh = false, ask_ai?: string) {
    const stop = new AbortController()
    stops.current[id] = stop
    change(id, () => ({ id, messages, busy: 'waiting' }))
    const answer: Message = { role: 'assistant', content: '', about: { state: 'stopped' } }
    let started = false
    let frame = 0
    // Words can arrive faster than the screen draws, so draw at most once per frame.
    const draw = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const copy = { ...answer, about: { ...answer.about } }
        change(id, (c) => ({ ...c, messages: [...messages, copy], busy: c.busy && 'answering' }))
      })
    }
    let failed: Chat['failed']
    try {
      const body = { chat_id: id, messages, fresh, ask_ai }
      for await (const event of stream<ChatEvent>('/chat', body, stop.signal)) {
        if (event.type === 'chat') refresh()
        else if (event.type === 'waiting') change(id, (c) => ({ ...c, waitingFor: event.name }))
        else if (event.type === 'started') {
          const { type: _, ...about } = event
          answer.about = about
          started = true
          after.current() // the note may mean that another AI is resting now
        } else if (event.type === 'said') {
          answer.content += event.text
          draw()
        } else if (event.type === 'finished') {
          answer.about = { ...answer.about, state: 'done', message: event.message }
        } else if (event.type === 'broke') {
          answer.about = { ...answer.about, state: 'broke', message: event.message }
        } else failed = { message: event.message, ask_ai: event.ask_ai }
      }
    } catch (error) {
      if (!stop.signal.aborted) failed = { message: sayProblem(error), ask_ai: null }
    }
    cancelAnimationFrame(frame)
    change(id, (c) => ({ ...c, messages: started ? [...messages, answer] : messages, busy: false, failed }))
    refresh()
    after.current()
  }

  const current = open[currentId] ?? empty(currentId)

  return {
    list,
    problem,
    search,
    setSearch,
    current,
    show,
    newChat: () => setCurrentId(crypto.randomUUID()),
    send: (text: string) => run(currentId, [...current.messages, { role: 'user', content: text }]),
    retry: (ask_ai?: string) => {
      const last = current.messages.at(-1)
      const kept = last?.role === 'assistant' ? current.messages.slice(0, -1) : current.messages
      run(currentId, kept, true, ask_ai)
    },
    stop: () => stops.current[currentId]?.abort(),
    remove: async (id: string) => {
      stops.current[id]?.abort()
      try {
        await api('DELETE', `/chats/${id}`)
      } catch (error) {
        setProblem(sayProblem(error))
        return
      }
      setOpen(({ [id]: _, ...rest }) => rest)
      if (id === currentId) setCurrentId(crypto.randomUUID())
      refresh()
    },
    forgetAll: () => {
      Object.values(stops.current).forEach((s) => s.abort())
      setOpen({})
      setCurrentId(crypto.randomUUID())
      refresh('')
    },
  }
}

export type Chats = ReturnType<typeof useChats>
