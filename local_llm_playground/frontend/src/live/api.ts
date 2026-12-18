import type { ToolActivity } from './activity.svelte'

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message) }
}

async function request(path: string, body?: unknown, method = body === undefined ? 'GET' : 'POST') {
  const response = await fetch(path, {
    method, cache: 'no-store',
    ...(body === undefined ? {} : { headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) })
  })
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail
    const message = Array.isArray(detail)
      ? detail.map(item => [item.loc?.at(-1), item.msg].filter(Boolean).join(' — ')).join(', ')
      : typeof detail === 'string' ? detail : response.statusText
    throw new ApiError(message || 'Request failed', response.status)
  }
  return response
}

export async function api<T>(path: string, body?: unknown, method?: string): Promise<T> {
  const response = await request(path, body, method)
  return response.json()
}

export function problem(error: unknown) {
  if (error instanceof TypeError && /fetch|network/i.test(error.message))
    return 'Cannot reach the playground. Check that the Python server is running.'
  return error instanceof Error ? error.message : 'Unexpected error'
}

export type StreamEvent =
  | {type:'start'; message_id:string}
  | {type:'token'; text:string}
  | ({type:'tool_activity'} & ToolActivity)
  | {type:'tool_wait'}
  | {type:'context_trimmed'; message:string}
  | {type:'error'; message:string}
  | {type:'stopped'|'done'; metrics:Record<string,unknown>|null}

function decode(line: string): StreamEvent {
  const item = JSON.parse(line)
  switch (item?.type) {
    case 'start': if (typeof item.message_id === 'string') return item; break
    case 'token': if (typeof item.text === 'string') return item; break
    case 'error':
    case 'context_trimmed': if (typeof item.message === 'string') return item; break
    case 'tool_activity':
      if (typeof item.id==='string' && typeof item.name==='string' && typeof item.status==='string') return item
      break
    case 'done': case 'stopped': case 'tool_wait': return item
  }
  throw new Error('Unexpected event in the model response.')
}

// An HTTP chunk can contain a fraction of a character or several records.
export async function* records(stream: ReadableStream<Uint8Array>) {
  const reader = stream.getReader()
  const decoder = new TextDecoder('utf-8',{fatal:true})
  let pending = ''
  try {
    while (true) {
      const {value, done} = await reader.read()
      if (done) break
      const lines = (pending + decoder.decode(value, {stream:true})).split('\n')
      pending = lines.pop()!
      for (const line of lines) if (line.trim()) yield decode(line)
    }
    pending += decoder.decode()
    if (pending.trim()) yield decode(pending)
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

export async function generate(chatId: string, body: unknown, onEvent: (event: StreamEvent) => void) {
  const response = await request('/api/chats/' + encodeURIComponent(chatId) + '/generate', body)
  if (!response.body || !response.headers.get('content-type')?.includes('application/x-ndjson'))
    throw new Error('Missing model response stream.')
  let started = false
  for await (const item of records(response.body)) {
    if ((item.type === 'start') === started) throw new Error('Invalid start of response.')
    started = true
    onEvent(item)
    if (item.type === 'error' || item.type === 'stopped' || item.type === 'done') return item
  }
  throw new Error('Connection ended before the response finished. Checking the saved chat.')
}
