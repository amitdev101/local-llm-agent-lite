import { api } from './api'
import type { ResponseSettings } from './models.svelte'

export type BranchChoice = {
  chatId: string
  messageId: string
  message?: string
  response_settings?: ResponseSettings
  compare?: boolean
}

type SavedPrompt = Partial<ResponseSettings> & { request_id:string; message:string; web_query?:string }
export type Card = {
  chat_id:string
  message_id:string
  title:string
  visibility:string
  content:string
  request:SavedPrompt
  metrics?:Record<string,unknown>|null
}
export type ComparisonGroup = {original:Card; alternatives:Card[]}
type Call = { name:string; target?:string; status:string }
type Conversation = Pick<Card,'title'|'visibility'> & {
  messages: (Pick<Card,'request'|'metrics'|'content'> & {
    id:string; type:string; status?:string; tool_activity?:Call[]
  })[]
}
const path = (id:string) => '/api/chats/'+encodeURIComponent(id)

export async function getComparison(chatId:string, messageId:string):Promise<ComparisonGroup> {
  const {original, alternatives} = await api<ComparisonGroup>(path(chatId)+'/compare/'+encodeURIComponent(messageId))
  // Only direct matches are comparable. An edited prompt has its own request ID.
  const matches = alternatives.filter(card =>
    card.request.request_id===original.request.request_id && card.request.message===original.request.message)
  return {original, alternatives:matches}
}

async function savedAnswer(chatId:string, messageId:string) {
  const chat = await api<Conversation>(path(chatId))
  const message = chat.messages.find(m=>m.type==='assistant' && m.id===messageId)
  if (!message?.request || (message.status ?? 'complete')!=='complete')
    throw new Error('This saved answer is no longer available.')
  return {chat,message}
}

// Editing and regenerating target the selected chat, even when it is an alternative.
export async function getBranchSource(chatId:string, messageId:string):Promise<Card> {
  const {chat,message} = await savedAnswer(chatId,messageId)
  return {
    chat_id:chatId, message_id:messageId, title:chat.title, visibility:chat.visibility,
    content:message.content, request:message.request, metrics:message.metrics
  }
}

export async function getCalls(card:Card):Promise<Call[]> {
  const {message} = await savedAnswer(card.chat_id,card.message_id)
  return message.tool_activity ?? []
}

export const fields = [
  ['temperature','Temperature'], ['top_p','Top P'], ['top_k','Top K'], ['min_p','Min P'],
  ['repeat_penalty','Repeat penalty'], ['seed','Seed'], ['thinking','Thinking'],
  ['lfm_thinking','LFM thinking'], ['system_prompt','System instructions'], ['web_query','Search query']
] as const

export function setting(card:Card, key:typeof fields[number][0]) {
  const value=card.request[key]
  if (key==='web_query' && !value) return 'None'
  if (key==='lfm_thinking' && value===null) return 'Model default'
  if (value===undefined || value===null) return 'Unknown'
  if (typeof value==='boolean') return value?'On':'Off'
  return value===''?'None':String(value)
}

export function savedModel(card:Card) {
  const name=card.metrics?.model
  return typeof name==='string' && name ? name : 'Unknown'
}
