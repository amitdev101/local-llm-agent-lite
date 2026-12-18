import { api } from './api'

export type LibraryTab = 'search'|'bookmarks'|'archived'|'trash'|'usage'|'backup'|'manage'
export type Visibility = 'active'|'archived'|'trashed'
export type Chat = {
  id:string
  title:string
  visibility:Visibility
  updated_at:string
  branch_of?: {chat_id:string;message_id:string} | null
}
export type Hit = {
  id:string
  message_id?:string|null
  role?:'user'|'assistant'|null
  snippet?:string
}
type Bookmark = {chat_id:string;message_id:string;snippet:string}
type Detail = {settings:{model?:string};messages:{metrics?:{model?:string}}[]}
export const chatPath = (id:string) => '/api/chats/'+encodeURIComponent(id)

export async function findHits(chats:Chat[], tab:LibraryTab, query:string) {
  if (tab==='bookmarks') {
    const saved = await api<Bookmark[]>('/api/bookmarks')
    return saved.map(({chat_id,message_id,snippet})=>({id:chat_id,message_id,snippet}))
  }
  const visibility = tab==='trash'?'trashed':tab==='archived'?'archived':'active'
  if (query) return api<Hit[]>('/api/chat-search?'+new URLSearchParams({q:query,visibility}))
  return chats.filter(chat=>chat.visibility===visibility).map(({id})=>({id} as Hit))
}

// The index has no model field. Inspect only candidate chats when that filter
// is in use, limit simultaneous reads and retain names instead of transcripts.
export async function filterByModel(hits:Hit[], model:string, cache:Map<string,string[]>, stale:()=>boolean) {
  const ids = [...new Set(hits.map(hit=>hit.id))].filter(id=>!cache.has(id))
  async function worker() {
    while (ids.length && !stale()) {
      const id=ids.pop()!
      const detail=await api<Detail>(chatPath(id))
      const names=new Set<string>()
      for (const name of [detail.settings.model,...detail.messages.map(m=>m.metrics?.model)]) {
        if (typeof name==='string') names.add(name.split(/[\\/]/).at(-1)!.toLowerCase())
      }
      if (!stale()) cache.set(id,[...names])
    }
  }
  await Promise.all(Array.from({length:Math.min(4,ids.length)},worker))
  return hits.filter(hit=>cache.get(hit.id)?.some(name=>name.includes(model.toLowerCase())))
}

export function matches(text:string, query:string) {
  if (!query) return [text]
  const escaped=query.replace(/[.*+?^$(){}|[\]\\]/g,'\\$&')
  return text.split(new RegExp('('+escaped+')','iu'))
}
