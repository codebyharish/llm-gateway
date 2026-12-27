import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { Answer } from '../Answer'
import { App } from '../App'
import type { AICard } from '../types'
import { roundUp } from '../UsageScreen'

const card = (id: string, name: string, more: Partial<AICard> = {}): AICard => ({
  id, name, maker: name, model: `${id}-1`, needs_key: true, free_plan: true, last_four: '9876',
  status: 'ready', seconds_left: null, why: null, ...more,
})
const kinds = [
  { id: 'gemini', name: 'Gemini', maker: 'Google', needs_key: true, key_page: 'https://key.page', steps: ['One'], good_to_know: '' },
  { id: 'ollama', name: 'This computer', maker: 'Ollama', needs_key: false, key_page: null, steps: [], good_to_know: '' },
]
const settings = { theme: 'light', save_chats: true, hide_private: false, reuse_answers: false, daily_limit: null }

let calls: { method: string; path: string; body?: any }[]
let ais: AICard[]
let chat: () => Response | Promise<Response>
const lines = (...events: object[]) => new Response(events.map((e) => `${JSON.stringify(e)}\n`).join(''))

beforeEach(() => {
  calls = []
  ais = [card('gemini', 'Gemini'), card('ollama', 'This computer')]
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
  Element.prototype.scrollTo = () => {}
  HTMLDialogElement.prototype.showModal = function () { this.open = true }
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
    const call = { method: init.method!, path: path.replace('/api', ''), body: init.body && JSON.parse(String(init.body)) }
    calls.push(call)
    if (call.path === '/chat') return chat()
    if (call.path === '/state') return Response.json({ version: '1', ais, kinds, settings })
    if (call.path.startsWith('/chats')) return Response.json([])
    if (call.method === 'POST' && call.path === '/ais')
      return Response.json({ error: { message: 'This key was refused. Check that you copied all of it.' } }, { status: 400 })
    if (call.method === 'PUT') ais = call.body.ids.map((id: string) => ais.find((a) => a.id === id)!)
    return Response.json(ais)
  })
})

async function ask(text: string) {
  await userEvent.type(await screen.findByRole('textbox', { name: /your message/i }), `${text}{Enter}`)
}

test('a switch is shown in plain words, with who answered', async () => {
  chat = () =>
    lines(
      { type: 'chat', chat_id: 'x', saved: true },
      { type: 'started', ai_id: 'ollama', ai_name: 'This computer', note: "Gemini's limit is over, so this computer answered." },
      { type: 'said', text: 'Hello **you**' },
      { type: 'finished', message: null },
    )
  render(<App />)
  await ask('hi')
  expect(await screen.findByText("Gemini's limit is over, so this computer answered.")).toBeVisible()
  expect((await screen.findByText('you')).tagName).toBe('STRONG')
  expect(screen.getByText(/Answered by This computer/)).toBeVisible()
})

test('a failure keeps the message and offers another AI', async () => {
  chat = () => lines({ type: 'failed', message: 'Too long.', ask_ai: { id: 'gemini', name: 'Gemini' } })
  render(<App />)
  await ask('my long text')
  expect(await screen.findByRole('alert')).toHaveTextContent('Too long.')
  expect(screen.getByText('my long text')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Ask Gemini' }))
  await waitFor(() => expect(calls.filter((c) => c.path === '/chat').at(-1)!.body.ask_ai).toBe('gemini'))
})

test('retry throws the old answer away and never joins two answers', async () => {
  chat = () =>
    lines({ type: 'started', ai_id: 'gemini', ai_name: 'Gemini' }, { type: 'said', text: 'Half' }, { type: 'broke', message: 'It stopped.' })
  render(<App />)
  await ask('hi')
  expect(await screen.findByText('It stopped.')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
  await waitFor(() => expect(calls.filter((c) => c.path === '/chat')).toHaveLength(2))
  expect(calls.filter((c) => c.path === '/chat')[1].body.messages).toEqual([{ role: 'user', content: 'hi' }])
})

test('a new user sees two choices, and a wrong key gets a clear answer', async () => {
  ais = []
  render(<App />)
  expect(await screen.findByRole('button', { name: /an AI on this computer/ })).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: /free online AI/ }))
  const box = screen.getByLabelText('Gemini key')
  expect(box).toHaveAttribute('type', 'password')
  await userEvent.type(box, 'wrong-key')
  await userEvent.click(screen.getByRole('button', { name: 'Test key' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('This key was refused.')
})

test('the order can be changed with buttons', async () => {
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'My AIs' }))
  await userEvent.click(screen.getByRole('button', { name: 'Move This computer up' }))
  await waitFor(() => expect(calls.at(-1)!.body).toEqual({ ids: ['ollama', 'gemini'] }))
  const cards = within(screen.getByRole('main')).getAllByRole('heading', { level: 2 })
  expect(cards.map((c) => c.textContent)).toEqual(['This computer', 'Gemini'])
})

test('status is written in words, not only colour', async () => {
  ais = [card('gemini', 'Gemini', { status: 'resting', seconds_left: 200, why: "Gemini's limit is over." })]
  render(<App />)
  expect(await screen.findByText('Resting, 4 min')).toBeVisible()
})

test('an answer cannot run code, load pictures or open strange links', () => {
  const bad = [
    '<script>window.hacked = 1</script><img src=x onerror="window.hacked = 1">',
    '![a](https://evil.com/spy.png)',
    '[click](javascript:window.hacked=1)',
  ].join('\n\n')
  const { container } = render(<Answer text={bad} />)
  expect(container.querySelector('script, img, iframe')).toBeNull()
  expect(container.querySelector('a')?.getAttribute('href') || '').not.toContain('javascript')
  expect((window as any).hacked).toBeUndefined()
})

test('the chart top is a round number just above the biggest bar', () => {
  expect([0, 5, 6, 32, 50, 51, 999].map(roundUp)).toEqual([5, 5, 8, 40, 50, 80, 1000])
})

test('a saved answer is labelled, and Ask again asks the AI', async () => {
  chat = () =>
    lines(
      { type: 'chat', chat_id: 'x', saved: true },
      { type: 'started', ai_id: 'gemini', ai_name: 'Gemini', at: 1766842800, saved: true },
      { type: 'said', text: 'It calls itself.' },
      { type: 'finished', message: null },
    )
  render(<App />)
  await ask('What is recursion?')
  expect(await screen.findByText(/Saved answer/)).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Ask again' }))
  await waitFor(() => expect(calls.filter((c) => c.path === '/chat').map((c) => c.body.fresh)).toEqual([false, true]))
})

test('what was hidden is shown', async () => {
  chat = () =>
    lines(
      { type: 'chat', chat_id: 'x', saved: true },
      { type: 'started', ai_id: 'gemini', ai_name: 'Gemini', hidden: [{ text: 'a@x.com', label: '[email 1]' }] },
      { type: 'said', text: 'Done' },
      { type: 'finished', message: null },
    )
  render(<App />)
  await ask('I am a@x.com')
  await userEvent.click(await screen.findByText('1 private detail was hidden from Gemini'))
  expect(screen.getByText('[email 1]')).toBeVisible()
})

test('an answer that is still coming is not called stopped', async () => {
  let end = () => {}
  chat = () =>
    new Response(
      new ReadableStream({
        start(c) {
          const say = (e: object) => c.enqueue(new TextEncoder().encode(`${JSON.stringify(e)}\n`))
          say({ type: 'started', state: 'stopped', ai_id: 'gemini', ai_name: 'Gemini' })
          say({ type: 'said', text: 'Half of it' })
          end = () => (say({ type: 'finished', message: null }), c.close())
        },
      }),
    )
  render(<App />)
  await ask('hi')
  expect(await screen.findByText('Half of it')).toBeVisible()
  expect(screen.queryByText('You stopped this answer.')).toBeNull()
  end()
  expect(await screen.findByRole('button', { name: 'Retry' })).toBeVisible()
  expect(screen.queryByText('You stopped this answer.')).toBeNull()
})
