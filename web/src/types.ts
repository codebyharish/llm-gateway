export type Status = 'ready' | 'resting' | 'key_problem' | 'paused'

export type AICard = {
  id: string
  name: string
  maker: string
  model: string
  needs_key: boolean
  free_plan: boolean
  last_four: string | null
  status: Status
  seconds_left: number | null
  why: string | null
}

export type Kind = {
  id: string
  name: string
  maker: string
  needs_key: boolean
  key_page: string | null
  steps: string[]
  good_to_know: string
}

export type Settings = {
  theme: 'system' | 'light' | 'dark'
  save_chats: boolean
  hide_private: boolean
  reuse_answers: boolean
  daily_limit: number | null
}

export type AppState = { version: string; ais: AICard[]; kinds: Kind[]; settings: Settings }

export type ConnectedApp = {
  id: string
  name: string
  last_four: string
  tokens_per_minute: number
  created: number
}

export type UsageRow = {
  id: number
  at: number
  app: string
  outcome: 'ok' | 'stopped' | 'broke' | 'failed'
  ai_name: string | null
  model: string | null
  input_tokens: number | null
  output_tokens: number | null
  cost: number | null
  first_word_ms: number | null
  backup: number
  saved_answer: number
  why: string | null
}

export type Day = { day: string; requests: number; tokens: number }

export type Usage = {
  requests: number
  input_tokens: number
  output_tokens: number
  cost: number
  unknown_costs: number
  rescues: number
  first_word_ms: number | null
  days: Day[]
  recent: UsageRow[]
}

export type About = {
  state?: 'done' | 'stopped' | 'broke'
  ai_id?: string
  ai_name?: string
  model?: string
  note?: string | null
  at?: number
  saved?: boolean
  hidden?: { text: string; label: string }[]
  message?: string | null
}

export type Message = { role: 'user' | 'assistant'; content: string; about?: About }

export type ChatInfo = { id: string; title: string; changed: number }

export type ChatEvent =
  | { type: 'chat'; chat_id: string; saved: boolean }
  | { type: 'waiting'; name: string }
  | ({ type: 'started' } & About)
  | { type: 'said'; text: string }
  | { type: 'finished'; message: string | null }
  | { type: 'broke'; message: string }
  | { type: 'failed'; message: string; ask_ai: { id: string; name: string } | null }

export type OllamaFacts = {
  found: boolean
  running: boolean
  installed: string[]
  memory_gb: number
  free_gb: number
  similar: { model: string; ready: boolean }
  choices: { id: string; download_gb: number; about: string; problem: string | null }[]
}
