import presets from '../../../frontendStandalone/presets.json'
import type { ResponseSettings } from './models.svelte'
import { options, prefix } from './local.svelte'

type Named = { id:string, name:string }
export type Profile = Named & { settings: ResponseSettings, description?:string }
export type Prompt = Named & { content:string }
export type PromptSet = Named & { prompts:string[] }
export type Library = { profiles:Profile[], prompts:Prompt[], sets:PromptSet[] }

export const libraryKey = prefix + 'library'
export const maxLength = 100_000
export const maxSteps = 20
export const starterPrompts = presets.prompts
export const builtins: Library = {
  profiles: presets.profiles.map(p => ({...p, settings:{lfm_thinking:null, ...p.settings}})),
  prompts: starterPrompts,
  sets: [{
    id:'learn', name:'Learn a topic',
    prompts:[
      'Explain {{topic}} for a beginner, using a concrete example.',
      'What are three common misconceptions about {{topic}}?',
      'Write five practice questions on {{topic}}. Put the answers at the end.'
    ]
  }]
}

function check(valid: unknown, message:string): asserts valid {
  if (!valid) throw new Error(message)
}
function record(value:unknown): value is Record<string,unknown> {
  return !!value && typeof value==='object' && !Array.isArray(value)
}
function content(value:unknown) {
  check(typeof value==='string' && value.trim(), 'Enter text for every prompt.')
  check(value.length<=maxLength, 'Each prompt can contain up to 100,000 characters.')
  return value
}

export const sampling = [
  ['temperature','Temperature',0,2], ['top_p','Top P',0,1], ['top_k','Top K',0,1000],
  ['min_p','Min P',0,1], ['repeat_penalty','Repeat penalty',0,2], ['seed','Seed',-1,Number.MAX_SAFE_INTEGER]
] as const
export function integer(key:string) {
  return key==='top_k' || key==='seed'
}
function settings(raw:unknown): ResponseSettings {
  check(record(raw) && typeof raw.system_prompt==='string' && raw.system_prompt.length<=maxLength
    && typeof raw.thinking==='boolean' && (typeof raw.lfm_thinking==='boolean' || raw.lfm_thinking===null),
    'Invalid response profile.')
  for (const [key,label,min,max] of sampling) {
    const value = raw[key]
    check(typeof value==='number' && value>=min && value<=max && (!integer(key) || Number.isInteger(value)),
      'Invalid ' + label + ' in response profile.')
  }
  // Never spread imported keys into a response.
  return options(raw as ResponseSettings)
}

export function validateLibrary(value:unknown): Library {
  check(record(value), 'Invalid prompt library.')
  function rows(kind:keyof Library, raw:unknown) {
    check(Array.isArray(raw), 'Missing ' + kind + ' in prompt library.')
    const ids = new Set(builtins[kind].map(item=>item.id))
    const names = new Set(builtins[kind].map(item=>item.name.trim().toLowerCase()))
    return raw.map((item:unknown)=>{
      check(record(item) && typeof item.id==='string' && /^[\w-]{1,100}$/.test(item.id)
        && !ids.has(item.id), 'Duplicate or invalid library ID.')
      check(typeof item.name==='string' && item.name.trim() && item.name.trim().length<=80,
        'Enter a name of up to 80 characters.')
      const name = item.name.trim()
      check(!names.has(name.toLowerCase()), 'That name is already in use. Choose another name.')
      ids.add(item.id)
      names.add(name.toLowerCase())
      return { identity:{id:item.id,name}, item }
    })
  }
  return {
    profiles: rows('profiles',value.profiles).map(({identity,item})=>({...identity,settings:settings(item.settings)})),
    prompts: rows('prompts',value.prompts).map(({identity,item})=>({...identity,content:content(item.content)})),
    sets: rows('sets',value.sets).map(({identity,item})=>{
      check(Array.isArray(item.prompts) && item.prompts.length>0 && item.prompts.length<=maxSteps,
        'Use between 1 and 20 prompts in a set.')
      return {...identity,prompts:item.prompts.map(content)}
    })
  }
}

const variable = /\{\{\s*([A-Za-z_][\w-]{0,39})\s*\}\}/g
export function fields(steps:string[]) {
  const names = new Set<string>()
  for (const step of steps) {
    for (const match of step.matchAll(variable)) names.add(match[1])
  }
  return [...names]
}

export function fill(steps:string[], names:string[], inputs:string[]) {
  const values = new Map(names.map((name,i)=>[name,inputs[i]]))
  const ready = names.every(name=>values.get(name)?.trim())
  const messages:string[] = []
  for (const step of steps) {
    // Check before expanding repeated placeholders into a large payload.
    let length = step.length
    for (const [match,name] of step.matchAll(variable)) {
      const value = values.get(name)
      if (value) length += value.length - match.length
    }
    if (length>maxLength) return {ready:false, messages:[], tooLong:true}
    messages.push(step.replace(variable, (match,name)=>values.get(name) || match))
  }
  return {ready, messages, tooLong:false}
}
