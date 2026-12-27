// Talks to the app core on this computer. The window gets a random token when it opens, after the # in its
// address. That part of an address is never sent anywhere.

const start = new URLSearchParams(location.hash.slice(1))
if (start.get('token')) {
  sessionStorage.setItem('token', start.get('token')!)
  history.replaceState(null, '', location.pathname)
}
export const startTheme = start.get('theme')

export class Problem extends Error {}

const CLOSED = 'The app stopped working. Close it and open it again.'

async function send(method: string, path: string, body?: unknown, signal?: AbortSignal) {
  let reply: Response
  try {
    reply = await fetch(`/api${path}`, {
      method,
      signal,
      headers: { 'content-type': 'application/json', 'x-app-token': sessionStorage.getItem('token') ?? '' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new Problem(CLOSED)
  }
  if (!reply.ok) {
    const said = await reply.json().catch(() => null)
    throw new Problem(said?.error?.message ?? CLOSED)
  }
  return reply
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  return (await send(method, path, body)).json()
}

/** Reads one JSON object per line, as they arrive. */
export async function* stream<T>(path: string, body: unknown, signal?: AbortSignal): AsyncGenerator<T> {
  const reply = await send('POST', path, body, signal)
  const reader = reply.body!.pipeThrough(new TextDecoderStream()).getReader()
  let rest = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    const lines = (rest + value).split('\n')
    rest = lines.pop()!
    for (const line of lines) if (line) yield JSON.parse(line)
  }
}

export const openLink = (url: string) => api('POST', '/open', { url })

export const sayProblem = (error: unknown) => (error instanceof Problem ? error.message : CLOSED)
