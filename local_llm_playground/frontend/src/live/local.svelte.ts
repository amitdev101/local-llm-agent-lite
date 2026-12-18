import type { ResponseSettings } from './models.svelte'
import type { Attachment } from './attachments'

export const prefix = 'playground.frontend2.live.v1.'
export const storage = $state({ warning: '' })
export function read(key: string, session = false): unknown {
  try {
    return JSON.parse((session ? sessionStorage : localStorage).getItem(prefix+key) || 'null')
  } catch {
    storage.warning = 'Could not restore browser data. Keep this tab open or copy your draft.'
    return null
  }
}
export function write(key: string, value: unknown, session = false) {
  try {
    const store = session ? sessionStorage : localStorage
    if (value === null) store.removeItem(prefix+key)
    else store.setItem(prefix+key, JSON.stringify(value))
  } catch {
    storage.warning = 'Browser storage unavailable. Keep this tab open or copy your draft.'
  }
}

export type Pending = {
  message: string
  request_id: string
  expected_model_path: string
  options: ResponseSettings
  submitted?: boolean
  planning?: boolean
  scope?: 'read'|'ask'
  files?: Attachment[]
  webQuery?: string
}
type Draft = {text:string;planning:boolean;files:Attachment[];search:string|null}
export function readDraft(id:string):Draft {
  const value = read('draft.'+id)
  const empty = {files:[],search:null}
  if (value && typeof value==='object' && 'plan' in value && typeof value.plan==='string')
    return {...empty,text:value.plan,planning:true}
  if (value && typeof value==='object' && 'text' in value && typeof value.text==='string') {
    const draft=value as Partial<Draft>
    const files:Attachment[]=[]
    if (Array.isArray(draft.files)) for (const file of draft.files) {
      if (typeof file?.name!=='string' || typeof file.id!=='string') continue
      const data=read('file.'+file.id,true)
      files.push({name:file.name,id:file.id,contents:typeof data==='string'?data:undefined})
    }
    return {text:value.text,planning:draft.planning===true,files,
      search:typeof draft.search==='string'?draft.search:null}
  }
  return {...empty,text:typeof value==='string'?value:'',planning:false}
}
export function forgetChat(id:string) {
  for (const f of readDraft(id).files) write('file.'+f.id,null,true)
  write('draft.'+id,null)
  write('options.'+id,null)
  write('queue.'+id,null,true)
  try {
    for (const key of Object.keys(localStorage)) {
      if (key.startsWith(prefix+'plan.'+id+'.')) localStorage.removeItem(key)
    }
  } catch {storage.warning='Could not remove browser data for this chat.'}
}
export function readQueue(id: string): Pending[] {
  const rows = read('queue.'+id, true)
  if (!Array.isArray(rows)) return []
  return rows.filter(item => item && typeof item.message === 'string' && typeof item.request_id === 'string'
    && typeof item.expected_model_path === 'string' && item.options && typeof item.options === 'object'
    && (item.webQuery===undefined || typeof item.webQuery==='string')
    && (item.files===undefined || Array.isArray(item.files) && item.files.every((f:Attachment)=>
      typeof f?.name==='string' && typeof f.contents==='string')))
}

// Settings and messages from history/storage are never spread into the wire payload.
export function options(s: ResponseSettings): ResponseSettings {
  return {
    system_prompt: s.system_prompt, thinking: s.thinking, lfm_thinking: s.lfm_thinking,
    temperature: s.temperature, top_p: s.top_p, top_k: s.top_k, min_p: s.min_p,
    repeat_penalty: s.repeat_penalty, seed: s.seed
  }
}
