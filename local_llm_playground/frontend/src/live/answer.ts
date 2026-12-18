import { lexer, type Token } from 'marked'

// A backtick fence cannot contain backticks in its info string.
const openingFence = /^ {0,3}(`{3,}(?=[^`\r\n]*(?:\r|\n|$))|~{3,})/

function closesFence(line: string, marker: string) {
  return /^ {0,3}(`{3,}|~{3,})[ \t]*$/.exec(line)?.[1].startsWith(marker) ?? false
}

// Marked also emits code tokens for an indented block or a fence stopped at EOF.
export function isClosedFence(raw: string): boolean {
  const marker = openingFence.exec(raw)?.[1]
  if (!marker) return false
  const end = raw.endsWith('\n') ? raw.length - 1 : raw.length
  const lastBreak = raw.lastIndexOf('\n', end - 1)
  return lastBreak >= 0 && closesFence(raw.slice(lastBreak + 1, end).replace(/\r$/, ''), marker)
}

type FenceState = { marker?: string, containers: string[], indent?: string }

// Follow list indentation and blockquote prefixes without lexing live Markdown.
// An unclosed fence ends when its enclosing list item or quote ends.
function fencedLine(line: string, state: FenceState, reasoning: boolean) {
  if (/^[ \t]*$/.test(line)) return Boolean(state.marker)
  // Only measure indentation here. Preserve the original tabs in the answer.
  if (line.includes('\t')) {
    line = line.replace(/^[ \t]+/, prefix => {
      let columns = 0
      for (const char of prefix) columns += char === '\t' ? 4 - columns % 4 : 1
      return ' '.repeat(columns)
    })
  }
  const { containers } = state
  for (let i = 0; i < containers.length; i++) {
    const prefix = containers[i]
    const indent = prefix === '>' ? /^ {0,3}>[ \t]?/.exec(line)?.[0] : prefix
    if (!indent || !line.startsWith(indent)) {
      containers.length = i
      state.marker = undefined
      break
    }
    line = line.slice(indent.length)
  }
  if (state.marker) {
    // Some models put the reasoning boundary directly after a closing fence.
    const boundary = line.search(reasoning ? /<\/think>/i : /<think>/i)
    if (boundary >= 0 && closesFence(line.slice(0, boundary), state.marker)) {
      state.marker = undefined
      state.indent = undefined
      return false
    }
    if (closesFence(line, state.marker)) state.marker = undefined
    return true
  }
  return opensFence(line, state)
}

function opensFence(line: string, state: FenceState) {
  for (;;) {
    const item = /^ {0,3}(?:(>)[ \t]?|(?:[-+*]|\d{1,9}[.)])[ \t]{1,4}(?![ \t]))/.exec(line)
    if (!item) break
    state.containers.push(item[1] ?? ' '.repeat(item[0].length))
    line = line.slice(item[0].length)
  }
  // Remember a possible fence position when reasoning interrupts a list or quote.
  state.indent = /^ {0,3}(?=<think>)/i.exec(line)?.[0]
  state.marker = openingFence.exec(line)?.[1]
  return Boolean(state.marker)
}

// Work from the same accumulated content for live updates and saved messages.
export function splitThinking(raw: string, streaming = false) {
  const lastTag = raw.lastIndexOf('<')
  if (lastTag < 0) return { answer: raw, thinking: '', inProgress: false }
  const suffix = streaming && raw.length - lastTag < 8 ? raw.slice(lastTag).toLowerCase() : ''
  const pending = '<think'.startsWith(suffix) || '</think'.startsWith(suffix) ? suffix : ''
  let answer = '', thinking = '', depth = 0, offset = 0
  const answerState: FenceState = { containers: [] }
  let state = answerState
  for (const row of raw.matchAll(/[^\r\n]+/g)) {
    if (row.index > lastTag) break
    // A partial reasoning tag after a closing fence must not keep that fence open.
    const line = pending && row.index + row[0].length === raw.length ? row[0].slice(0, -pending.length) : row[0]
    if (fencedLine(line, state, depth > 0) || !line.includes('<')) continue
    for (const match of row[0].matchAll(/<\/?think>/gi)) {
      const closing = match[0][1] === '/'
      if (closing && !depth) continue
      const index = row.index + match.index
      const text = raw.slice(offset, index)
      if (depth) thinking += text
      else {
        answer += text
        if (thinking) thinking += '\n\n'
      }
      depth += closing ? -1 : 1
      offset = index + match[0].length
      // A reasoning example has its own Markdown context. Resume the answer at
      // the original indentation if a fence follows the closing tag directly.
      if (!closing && depth === 1) {
        state = { containers: [] }
        if (fencedLine(line.slice(offset - row.index), state, true)) break
      } else if (!depth) {
        state = answerState
        if (state.indent !== undefined && opensFence(state.indent + line.slice(offset - row.index), state)) break
      }
    }
  }

  let tail = raw.slice(offset)
  if (pending && !state.marker && lastTag >= offset && (depth || !pending.startsWith('</'))) {
    // Keep a possible tag prefix off screen until it resolves into a tag or text.
    tail = raw.slice(offset, lastTag)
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
