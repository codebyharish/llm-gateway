// Shows an AI's Markdown safely. react-markdown never turns HTML from an answer into real page code.

import { memo, useState } from 'react'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { openLink } from './api'
import { Button } from './ui'

export async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}

export function CopyButton({ text, label = 'Copy' }: { text: () => string; label?: string }) {
  const [state, setState] = useState(label)
  return (
    <Button
      look="quiet"
      className="px-2 text-sm"
      onClick={async () => {
        setState((await copyText(text())) ? 'Copied' : 'Could not copy')
        setTimeout(() => setState(label), 1600)
      }}
    >
      <span aria-live="polite">{state}</span>
    </Button>
  )
}

type Node = { type?: string; value?: string; children?: Node[]; properties?: { className?: unknown } }
const textOf = (node?: Node): string => node?.value ?? (node?.children ?? []).map(textOf).join('')

const parts: Components = {
  a: ({ href, children }) => (
    <a
      href={href}
      title={href}
      onClick={(e) => {
        e.preventDefault() // the app window must never leave the app
        if (href) openLink(href).catch(() => {})
      }}
      onAuxClick={(e) => e.preventDefault()}
    >
      {children}
    </a>
  ),
  // Loading a picture from the internet could tell a stranger what was said here, so show only its name.
  img: ({ alt }) => <em>[Picture: {alt || 'no description'}]</em>,
  table: ({ children }) => (
    <div className="table">
      <table>{children}</table>
    </div>
  ),
  pre: ({ node, children }) => {
    const code = (node as Node | undefined)?.children?.[0]
    const names = code?.properties?.className
    const language = Array.isArray(names) ? String(names[0] ?? '').replace('language-', '') : ''
    return (
      <div className="rounded-panel border border-line bg-surface">
        <div className="flex items-center justify-between border-b border-line py-0.5 pr-1 pl-4 text-sm text-muted">
          <span>{language || 'Code'}</span>
          <CopyButton label="Copy code" text={() => textOf(code).replace(/\n$/, '')} />
        </div>
        <pre tabIndex={0} className="overflow-x-auto px-4 py-3 font-mono text-sm leading-relaxed">
          {children}
        </pre>
      </div>
    )
  },
}

export const Answer = memo(({ text }: { text: string }) => (
  <div className="answer">
    <Markdown remarkPlugins={[remarkGfm]} components={parts}>
      {text}
    </Markdown>
  </div>
))
