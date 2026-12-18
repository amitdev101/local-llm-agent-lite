import { lexer, type Token } from 'marked'

// Work from the same accumulated content for live updates and saved messages.
export function splitThinking(raw: string, streaming = false) {
  let answer = '', thinking = '', depth = 0, offset = 0
  for (const match of raw.matchAll(/<\/?think>/gi)) {
    const closing = match[0][1] === '/'
    if (closing && !depth) continue
    const text = raw.slice(offset, match.index)
    if (depth) thinking += text
    else {
      answer += text
      if (thinking) thinking += '\n\n'
    }
    depth += closing ? -1 : 1
    offset = match.index + match[0].length
  }

  let tail = raw.slice(offset)
  if (streaming) {
    // Keep a possible tag prefix off screen until it resolves into a tag or text.
    const start = tail.lastIndexOf('<')
    if (start >= 0 && tail.length - start < 8) {
      const pending = tail.slice(start).toLowerCase()
      if ('<think>'.startsWith(pending) || (depth && '</think>'.startsWith(pending))) {
        tail = tail.slice(0, start)
      }
    }
  }
  if (depth) thinking += tail
  else answer += tail
  return { answer, thinking, inProgress: depth > 0 }
}

export function markdownTokens(answer: string): Token[] {
  try {
    return lexer(answer, { gfm: true, breaks: true })
  } catch {
    // Deeply nested or malformed input should still be readable and copyable.
    return [{ type: 'text', raw: answer, text: answer }]
  }
}

export function webLink(href: string) {
  if (!/^https?:\/\//i.test(href)) return
  try {
    const url = new URL(href)
    if (!url.username && !url.password) return url.href
  } catch { /* Leave malformed links as text. */ }
}

const number = new Intl.NumberFormat()

export function responseDetails(metrics: Record<string, unknown>) {
  const rows: [string, string][] = []
  const estimate = metrics.token_counts_estimated === true ? '≈ ' : ''
  function add(label: string, value: unknown, unit = '', prefix = '') {
    if (typeof value !== 'number' || !Number.isFinite(value)) return
    const display = prefix + number.format(value) + unit
    rows.push([label, display])
    return display
  }
  if (typeof metrics.model === 'string' && metrics.model) rows.push(['Model', metrics.model])
  add('First token', metrics.first_token_seconds, ' s')
  add('Total time', metrics.total_seconds, ' s')
  const speed = add('Speed', metrics.tokens_per_second, ' tokens/s', estimate)
  add('Prompt tokens', metrics.prompt_tokens, '', estimate)
  add('Response tokens', metrics.completion_tokens, '', estimate)
  add('Context used', metrics.context_used, ' tokens', estimate)
  add('Context size', metrics.context_size, ' tokens')
  add('Temperature', metrics.temperature)
  if (typeof metrics.thinking === 'boolean') rows.push(['Thinking', metrics.thinking ? 'On' : 'Off'])
  return { rows, speed, estimated: Boolean(estimate) }
}
