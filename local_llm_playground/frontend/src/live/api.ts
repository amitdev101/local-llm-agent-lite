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

export type AgentReference = {id:string; action_id:string; path:string; start_line:number; end_line:number}
export type AgentLogEntry = {
  step:number; time:number; kind:'output'|'reasoning'|'decision'|'tool'|'status'|'warning'; text:string
}
export type AgentEvent =
  | {type:'start'; run_id:string; message_id:string; control_token:string}
  | ({type:'agent_log'; run_id:string} & AgentLogEntry)
  | {type:'agent_step'; run_id:string; step:number; max_steps:number; phase:string}
  | {type:'tool_activity'; run_id:string; id:string; name:string; status:string; target?:string; output?:string; fingerprint?:string}
  | {type:'tool_wait'; run_id:string}
  | {type:'done'; run_id:string; answer:string; references:AgentReference[]; metrics:Record<string,unknown>|null}
  | {type:'stopped'; run_id:string; metrics:Record<string,unknown>|null}
  | {type:'error'; run_id:string; message:string; code:string}

const agentString = (value:unknown, max=4096): value is string => typeof value==='string' && value.length>0 && value.length<=max
const agentText = (value:unknown, max:number): value is string => typeof value==='string' && value.length<=max
const metricsValid = (value:unknown) => value===null || (!!value && typeof value==='object' && !Array.isArray(value))
function agentDecode(line:string):AgentEvent {
  const v=JSON.parse(line)
  if (!v || typeof v!=='object' || Array.isArray(v) || !agentString(v.run_id,256)) throw new Error('Invalid Agent event.')
  const keys=(allowed:string[]) => Object.keys(v).every(k=>allowed.includes(k))
  const common=['type','run_id']
  switch(v.type) {
    case 'start': if (keys([...common,'message_id','control_token']) && agentString(v.message_id,256) && agentString(v.control_token,512)) return v; break
    case 'agent_log':
      if (keys([...common,'step','time','kind','text']) && Number.isSafeInteger(v.step) && v.step>=0 && v.step<=1000
          && Number.isSafeInteger(v.time) && v.time>=0 && v.time<=8640000000000000
          && ['output','reasoning','decision','tool','status','warning'].includes(v.kind)
          && agentString(v.text,16384)) return v
      break
    case 'agent_step': if (keys([...common,'step','max_steps','phase']) && Number.isSafeInteger(v.step) && Number.isSafeInteger(v.max_steps) && v.step>0 && v.step<=v.max_steps && v.max_steps<=1000 && agentString(v.phase,256)) return v; break
    case 'tool_wait': if (keys(common)) return v; break
    case 'tool_activity':
      if (keys([...common,'id','name','status','target','output','fingerprint']) && agentString(v.id,128)
          && ['list_files','search','read_file','edit_file','run_check'].includes(v.name)
          && ['running','approval','OK','FAILED','REJECTED','CANCELLED','CONFLICT','TIMED_OUT','UNAVAILABLE','DECLINED'].includes(v.status)
          && (v.target===undefined || agentText(v.target,4096))
          && (v.output===undefined || agentText(v.output,65536))
          && (v.fingerprint===undefined || (typeof v.fingerprint==='string' && /^[0-9a-f]{64}$/.test(v.fingerprint)))
          && (v.status!=='approval' || (['edit_file','run_check'].includes(v.name) && agentString(v.target,4096) && agentText(v.output,65536) && typeof v.fingerprint==='string'))) return v
      break
    case 'done': if (keys([...common,'answer','references','metrics']) && agentText(v.answer,1000000) && Array.isArray(v.references) && v.references.length<=1000 && v.references.every((r:AgentReference)=>r && Object.keys(r).every(k=>['id','action_id','path','start_line','end_line'].includes(k)) && agentString(r.id,256) && agentString(r.action_id,256) && agentString(r.path,4096) && !/^(?:[\\/]|[a-z]:)/i.test(r.path) && !r.path.split(/[\\/]/).includes('..') && Number.isSafeInteger(r.start_line) && Number.isSafeInteger(r.end_line) && r.start_line>0 && r.end_line>=r.start_line) && metricsValid(v.metrics)) return v; break
    case 'stopped': if (keys([...common,'metrics']) && metricsValid(v.metrics)) return v; break
    case 'error': if (keys([...common,'message','code']) && agentString(v.message,16384) && agentString(v.code,256)) return v; break
  }
  throw new Error('Invalid Agent event.')
}

// Agent events use their own protocol and never fall back to chat generation.
export async function* agentRecords(stream:ReadableStream<Uint8Array>) {
  const reader=stream.getReader(), decoder=new TextDecoder('utf-8',{fatal:true})
  let pending=''
  try {
    while (true) {
      const {value,done}=await reader.read()
      if (done) break
      pending+=decoder.decode(value,{stream:true})
      if (pending.length>1200000) throw new Error('Agent response record too large.')
      const lines=pending.split('\n'); pending=lines.pop()!
      for (const line of lines) if (line.trim()) yield agentDecode(line)
    }
    pending+=decoder.decode()
    if (pending.trim()) yield agentDecode(pending)
  } finally { await reader.cancel().catch(()=>{}); reader.releaseLock() }
}
export async function agentGenerate(chatId:string, body:unknown, signal:AbortSignal, onEvent:(event:AgentEvent)=>void, review:{allow_edits?:boolean; allow_checks?:boolean}={}) {
  const response=await fetch('/api/chats/'+encodeURIComponent(chatId)+'/agent/runs', {method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal})
  if (!response.ok) throw new ApiError('Agent request failed',response.status)
  if (!response.body || !response.headers.get('content-type')?.includes('application/x-ndjson')) throw new Error('Missing Agent response stream.')
  const rawLogs = (body as {raw_logs?:boolean} | null)?.raw_logs === true
  let run='', terminal=false, successfulReview=false
  const reads = new Map<string, {path:string; start:number; end:number}>()
  const approvals = new Map<string, string>()
  for await (const event of agentRecords(response.body)) {
    if (terminal || (!run && event.type!=='start') || (run && (event.type==='start' || event.run_id!==run))) throw new Error('Invalid Agent event order.')
    if (!run) run=event.run_id
    if (event.type==='agent_log' && !rawLogs) throw new Error('Unexpected Agent logs.')
    if (event.type==='tool_activity') {
      if ((event.name==='edit_file' && !review.allow_edits) || (event.name==='run_check' && !review.allow_checks) || (event.status==='approval' && !['edit_file','run_check'].includes(event.name))) throw new Error('Unexpected Agent review action.')
      if (event.status==='approval') {
        if (approvals.has(event.id)) throw new Error('Duplicate Agent review action.')
        approvals.set(event.id,event.name)
      }
      if (['edit_file','run_check'].includes(event.name) && event.status==='OK') {
        if (approvals.get(event.id)!==event.name) throw new Error('Agent action lacks review.')
        successfulReview=true
        reads.clear()
      }
      if (event.name==='read_file' && event.status==='OK' && event.target && event.output) {
        const lines=event.output.split('\n')
        const numbers=lines.map(line => /^(\d+): /.exec(line)?.[1])
        const start=Number(numbers[0])
        if (Number.isSafeInteger(start) && start>0 && numbers.every((n,i)=>n!==undefined && Number(n)===start+i && Number.isSafeInteger(Number(n))))
          reads.set(event.id, {path:event.target,start,end:start+lines.length-1})
        else reads.delete(event.id)
      }
      else if (event.status!=='running') reads.delete(event.id)
    }
    if (event.type==='done' && !event.references.length && !successfulReview) throw new Error('Agent answer has no evidence.')
    if (event.type==='done' && event.references.some(ref => {
      const read=reads.get(ref.action_id)
      return !read || read.path!==ref.path || ref.start_line<read.start || ref.end_line>read.end
    })) throw new Error('Agent reference does not match a successful read.')
    terminal=['done','stopped','error'].includes(event.type)
    onEvent(event)
  }
  if (!terminal) throw new Error('Agent connection ended before completion.')
}
