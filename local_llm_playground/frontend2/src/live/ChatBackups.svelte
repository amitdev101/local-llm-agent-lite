<script lang="ts">
  import { Download, RotateCcw } from '@lucide/svelte'
  import { api, problem } from './api'
  import { exportAppearance, parseAppearance, type Appearance } from './appearance'
  import type { Session } from './chat.svelte'
  import { prefix, readDraft } from './local.svelte'
  import { libraryKey, validateLibrary, type Library } from './prompts'

  let {session,prefs,applyPrefs,busy=$bindable(false)}:{
    session:Session; prefs:Appearance; applyPrefs:(p:Appearance)=>void; busy?:boolean
  }=$props()

  type History = {version:1;chats:{id:string;events:unknown[]}[];usage?:unknown[]}
  type Draft = {chat_id:string|null;text:string;planning?:boolean}
  type Backup = History & {format:'myllm-playground';library:Library;frontend2Appearance?:Appearance;drafts?:Draft[]}
  type Result = {restored:number;skipped:number;usage_added?:number;usage_skipped?:number}
  const limit=50*1024*1024
  const size=(library:Library)=>library.profiles.length+library.prompts.length+library.sets.length
  const localLibrary=()=>validateLibrary(JSON.parse(localStorage.getItem(libraryKey) || '{"profiles":[],"prompts":[],"sets":[]}'))
  let includeUsage=$state(false), includeDrafts=$state(false)
  let restoreUsage=$state(false), restoreDrafts=$state(false), restoreAppearance=$state(false)
  let selected=$state.raw<Backup>()
  let status=$state(''), error=$state('')
  let chooser:HTMLInputElement

  async function download() {
    busy=true
    status='Preparing backup…'
    error=''
    try {
      const data=await api<History>('/api/chat-backup'+(includeUsage?'?include_usage=true':''))
      const backup:Backup={...data,format:'myllm-playground',library:localLibrary(),frontend2Appearance:JSON.parse(exportAppearance(prefs))}
      if (includeDrafts) {
        backup.drafts=[]
        for (const chat_id of [null,...data.chats.map(chat=>chat.id)]) {
          const {text,planning}=readDraft(chat_id || 'new')
          if (text) backup.drafts.push({chat_id,text,planning})
        }
      }
      const blob=new Blob([JSON.stringify(backup)],{type:'application/json'})
      if (blob.size>limit) throw new Error('Backup exceeds 50 MiB. Try excluding drafts and usage.')
      const link=document.createElement('a')
      link.href=URL.createObjectURL(blob)
      link.download='myllm-playground-backup.json'
      link.click()
      setTimeout(()=>URL.revokeObjectURL(link.href),10000)
      status='Backup prepared for download.'
    } catch (e) { status=''; error=problem(e) }
    finally { busy=false }
  }

  async function preview(file?:File) {
    selected=undefined
    restoreUsage=restoreDrafts=restoreAppearance=false
    status=error=''
    if (!file) return
    busy=true
    try {
      if (file.size>limit) throw new Error('Choose a backup up to 50 MiB.')
      const data=JSON.parse(await file.text())
      if (data?.version!==1 || data.format!=='myllm-playground' || !Array.isArray(data.chats)
        || data.chats.some((chat:unknown)=>!chat || typeof chat!=='object' || !('id' in chat) || typeof chat.id!=='string'
          || !/^[0-9a-f-]{1,80}$/.test(chat.id) || !('events' in chat) || !Array.isArray(chat.events))
        || (data.drafts!==undefined && !Array.isArray(data.drafts))
        || (data.usage!==undefined && !Array.isArray(data.usage))) throw new Error('Choose a version 1 playground backup.')
      data.library=validateLibrary({sets:[],...data.library})
      if (data.frontend2Appearance!==undefined) data.frontend2Appearance=parseAppearance(JSON.stringify(data.frontend2Appearance))
      selected=data
    } catch (e) {
      if (chooser) chooser.value=''
      error=e instanceof SyntaxError?'Invalid backup JSON.':problem(e)
    }
    finally { busy=false }
  }

  function importLibrary(incoming:Library) {
    const existing=localLibrary()
    let added=0
    function merge<T extends {id:string;name:string}>(current:T[], items:T[]) {
      const ids=new Set(current.map(item=>item.id))
      const names=new Set(current.map(item=>item.name.toLowerCase()))
      const fresh=items.filter(item=>!ids.has(item.id) && !names.has(item.name.toLowerCase()))
      added+=fresh.length
      return current.concat(fresh)
    }
    const merged=validateLibrary({
      profiles:merge(existing.profiles,incoming.profiles),
      prompts:merge(existing.prompts,incoming.prompts),
      sets:merge(existing.sets,incoming.sets)
    })
    if (added) localStorage.setItem(libraryKey,JSON.stringify(merged))
    return added
  }

  function importDrafts(data:Backup) {
    const allowed=new Set([null,...data.chats.map(chat=>chat.id)])
    let added=0
    for (const draft of data.drafts || []) {
      if (!draft || !allowed.has(draft.chat_id) || typeof draft.text!=='string' || !draft.text || draft.text.length>100000) continue
      const id=draft.chat_id || 'new'
      const key=prefix+'draft.'+id
      const active=session.active
      if (localStorage.getItem(key)!==null || (active.id===id && (active.draft || active.planning ||
        active.files.length || active.search!==null || active.alternate!==null))) continue
      const planning=draft.planning===true
      localStorage.setItem(key,JSON.stringify(planning?{plan:draft.text}:draft.text))
      if (session.active.id===id) session.active.edit(draft.text,planning)
      else session.draftChanged(id)
      added++
    }
    return added
  }

  async function restoreBackup(data:Backup) {
    busy=true
    status='Restoring chats…'
    error=''
    try {
      // Only chat history and explicitly selected usage leave the browser.
      const result=await api<Result>('/api/chat-backup/restore',{
        version:data.version,chats:data.chats.map(({id,events})=>({id,events})),...(restoreUsage?{usage:data.usage}:{})
      })
      status='Chats restored '+result.restored+' · Already present '+result.skipped+'.'
      if (restoreUsage) status+=' Usage added '+result.usage_added+' · Skipped '+result.usage_skipped+'.'
      try {
        const items=importLibrary(data.library)
        status+=' Library items added '+items+' · Matching names or IDs skipped '+(size(data.library)-items)+'.'
        if (restoreDrafts && data.drafts) {
          const drafts=importDrafts(data)
          status+=' Drafts added '+drafts+' · Existing or invalid drafts skipped '+(data.drafts.length-drafts)+'.'
        }
        if (restoreAppearance && data.frontend2Appearance) applyPrefs(data.frontend2Appearance)
        selected=undefined
        if (chooser) chooser.value=''
      } catch (e) { error='Browser data could not be fully restored. '+problem(e) }
      await session.libraryChanged()
    } catch (e) { status=''; error=problem(e) }
    finally { busy=false }
  }
</script>

<div class="panels">
  <section>
    <h3>Download a backup</h3>
    <p>Includes chats in all folders, saved tool results, prompt library and appearance. Keep this file private.</p>
    <label><input type="checkbox" bind:checked={includeDrafts} disabled={busy}/>Include unsent draft text</label>
    <label><input type="checkbox" bind:checked={includeUsage} disabled={busy}/>Include token usage</label>
    <button class="row primary" onclick={download} disabled={busy}><Download size={16}/>Download backup</button>
  </section>
  <section>
    <h3>Restore from JSON</h3>
    <p>Merge missing chats and library items. Existing entries stay in place. Draft attachments and workspace access are excluded.</p>
    <input aria-label="Choose backup" type="file" accept=".json,application/json" bind:this={chooser} disabled={busy}
      onchange={event=>preview(event.currentTarget.files?.[0])}/>
    {#if selected}
      {@const data=selected}
      <p>{data.chats.length} chats · {size(data.library)} library items</p>
      {#if data.drafts?.length}<label><input type="checkbox" bind:checked={restoreDrafts} disabled={busy}/>Restore draft text ({data.drafts.length})</label>{/if}
      {#if data.usage?.length}<label><input type="checkbox" bind:checked={restoreUsage} disabled={busy}/>Restore usage ({data.usage.length})</label>{/if}
      {#if data.frontend2Appearance}<label><input type="checkbox" bind:checked={restoreAppearance} disabled={busy}/>Replace appearance</label>{/if}
      <button class="row primary" disabled={busy} onclick={()=>restoreBackup(data)}><RotateCcw size={16}/>Restore backup</button>
    {/if}
  </section>
</div>
{#if status}<p role="status">{status}</p>{/if}
{#if error}<p class="error" role="alert">{error}</p>{/if}

<style>
  .panels {display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(270px,100%),1fr))}
  section {border:1px solid var(--line);padding:16px;border-radius:var(--radius);min-width:0}
  h3 {font-size:17px;margin:0}
  p {color:var(--muted);font-size:15px;margin:8px 0 12px}
  label {display:flex;align-items:center;gap:8px;min-height:33px}
  section label input[type=checkbox] {width:17px;height:17px;margin:0;accent-color:var(--accent)}
  section input[type=file] {font-size:14px;margin-block:8px}
  button {margin-top:16px}
  .error {padding-left:10px}
</style>
