<script lang="ts">
  import { untrack } from 'svelte'
  import { Archive, Bookmark, BookmarkMinus, ChartColumn, ChevronRight, Download, GitBranch,
    HardDrive, ListFilter, Pencil, Pin, PinOff, RotateCcw, Search, Trash2, X } from '@lucide/svelte'
  import { api, problem } from './api'
  import type { Session } from './chat.svelte'
  import type { Appearance } from './appearance'
  import { chatPath, filterByModel, findHits, matches, type Chat, type Hit, type LibraryTab, type Visibility } from './chatLibrary'
  import ChatBackups from './ChatBackups.svelte'
  import ChatUsage from './ChatUsage.svelte'

  let {session,initial,close,openChat,exportMarkdown,prefs,applyPrefs}:{
    session:Session; initial:LibraryTab; close:()=>void; openChat:(id:string,messageId?:string)=>void
    exportMarkdown:()=>void; prefs:Appearance; applyPrefs:(p:Appearance)=>void
  }=$props()
  const sections=[
    ['search','Search',Search], ['bookmarks','Bookmarks',Bookmark], ['archived','Archived',Archive],
    ['trash','Trash',Trash2], ['usage','Usage',ChartColumn], ['backup','Backups',HardDrive], ['manage','Manage',Pencil]
  ] as const
  let tab=$state<LibraryTab>(untrack(()=>initial))
  let chats=$state.raw<Chat[]>()
  let index=$derived(new Map(chats?.map(chat=>[chat.id,chat])))
  let active=$derived(index.get(session.active.id))
  let hits=$state.raw<Hit[]>([])
  let query=$state(''), model=$state(''), from=$state(''), to=$state('')
  let filters=$state(false), limited=$state(false)
  let title=$state(untrack(()=>session.active.title))
  let busy=$state(false), loading=$state(false)
  let status=$state(''), error=$state(''), loadError=$state('')
  let undo=$state.raw<{chat:Chat;visibility:Visibility}>()
  let deleting=$state.raw<Chat>()
  let revision=$state(0)
  const models=new Map<string,string[]>()

  function resetFilters() {
    model=from=to=''
    filters=false
  }
  function visit(next:LibraryTab) {
    deleting=undefined
    status=error=query=''
    undo=undefined
    resetFilters()
    if (next==='manage') title=session.active.title
    if (next==='backup' || next==='usage') {
      chats=undefined
      models.clear()
    }
    tab=next
  }

  $effect(()=>{
    const section=tab
    revision
    if (section==='usage' || section==='backup') return
    const q=query.trim(), name=model.trim(), start=from, end=to
    let stale=false
    const saved=untrack(()=>chats)
    loadError=''
    loading=true
    deleting=undefined
    async function load() {
      try {
        const rows=saved || await api<Chat[]>('/api/chats')
        if (stale) return
        chats=rows
        if (section==='manage') return
        if (start && end && start>end) throw new Error('The end date must be on or after the start date.')
        let found=await findHits(rows,section,q)
        if (stale) return
        limited=!!q && found.length===60
        const dates=new Map(rows.map(chat=>[chat.id,chat.updated_at.slice(0,10)]))
        found=found.filter(hit=>{
          const date=dates.get(hit.id)
          return date!==undefined && (!start || date>=start) && (!end || date<=end)
        })
        if (name) found=await filterByModel(found,name,models,()=>stale)
        if (!stale) hits=found
      } catch (e) { if (!stale) loadError=problem(e) }
      finally { if (!stale) loading=false }
    }
    const timer=setTimeout(load,(q || name)?200:0)
    return ()=>{stale=true;clearTimeout(timer)}
  })

  function reload() {
    chats=undefined
    models.clear()
    revision++
  }

  async function change(chat:Chat,path:string,body:unknown,message:string,moving=false) {
    if (busy) return
    busy=true
    status=error=''
    undo=deleting=undefined
    try {
      const result=await api<{previous_visibility?:Visibility}>(chatPath(chat.id)+path,body,body===undefined?'DELETE':'PATCH')
      status=message
      if (moving && result.previous_visibility) undo={chat,visibility:result.previous_visibility}
      if ((moving || body===undefined) && tab==='manage') tab='search'
      await session.libraryChanged(chat.id,body===undefined)
      reload()
    } catch (e) { error=problem(e) }
    finally { busy=false }
  }

  function move(chat:Chat,visibility:Visibility) {
    const label=visibility==='active'?'Restored':visibility==='archived'?'Archived':'Moved to Trash'
    return change(chat,'/visibility',{visibility},label+' · '+chat.title,true)
  }

  async function deleteChat(chat:Chat) {
    // A different tab may have restored this conversation during confirmation.
    busy=true
    try {
      const latest=await api<Chat>(chatPath(chat.id))
      if (latest.visibility!=='trashed' || latest.updated_at!==chat.updated_at || latest.title!==chat.title) {
        throw new Error('Chat changed since you opened Trash. Review it before deleting.')
      }
    } catch (e) {
      error=problem(e)
      deleting=undefined
      reload()
      await session.reloadIndex()
      return
    }
    finally { busy=false }
    await change(chat,'',undefined,'Permanently deleted · '+chat.title)
  }
</script>

<div class="sheetTop">
  <h2>Chat library</h2>
  <button class="icon" aria-label="Close chat library" onclick={close}><X size={19}/></button>
</div>
<div class="tabs" role="group" aria-label="Chat library sections">
  {#each sections as [id,label,Icon]}
    {#if id!=='manage' || session.active.id!=='new'}
      <button class="row" aria-pressed={tab===id} disabled={busy} onclick={()=>visit(id)}><Icon size={16}/>{label}</button>
    {/if}
  {/each}
</div>

{#snippet highlight(text:string)}
  {#each matches(text,query.trim()) as part,i}
    {#if i%2}<mark>{part}</mark>{:else}{part}{/if}
  {/each}
{/snippet}

{#snippet restore(chat:Chat)}
  <button class="row" disabled={busy || session.runningId===chat.id} onclick={()=>move(chat,'active')}><RotateCcw size={15}/>Restore chat</button>
{/snippet}

{#snippet related(chat:Chat,relation:string,messageId?:string)}
  <div class="entry">
    <button class="chat-link" disabled={busy || chat.visibility!=='active'} onclick={()=>openChat(chat.id,messageId)}>
      <small>{relation}{chat.visibility==='archived'?' · Archived':chat.visibility==='trashed'?' · Trash':''}</small>
      <strong>{chat.title}</strong>
    </button>
    {#if chat.visibility!=='active'}{@render restore(chat)}{/if}
  </div>
{/snippet}

{#if status}
  <div class="banner" role="status"><span>{status}</span>
    {#if undo}
      {@const previous=undo}
      <button disabled={busy} onclick={()=>move(previous.chat,previous.visibility)}>Undo</button>
    {/if}
  </div>
{/if}
{#if error}<p role="alert" class="error">{error}</p>{/if}

{#if tab==='usage'}
  <ChatUsage active={session.active.id}/>
{:else if tab==='backup'}
  <ChatBackups {session} {prefs} {applyPrefs} bind:busy/>
{:else}
  {#if tab!=='manage' && tab!=='bookmarks'}
    <div class="findbar">
      <input id="live-input" type="search" aria-label="Search titles and messages" maxlength="120"
        placeholder={tab==='search'?'Search titles and messages…':tab==='archived'?'Search archived chats…':'Search Trash…'} bind:value={query}/>
      <button class="row" aria-expanded={filters} onclick={()=>filters?resetFilters():filters=true}><ListFilter size={16}/>Filters</button>
    </div>
    {#if filters}
      <div class="filters">
        <label>Updated from<input type="date" bind:value={from}/></label>
        <label>Updated through<input type="date" bind:value={to}/></label>
        <label>Model name<input placeholder="Any model" bind:value={model} maxlength="120"/></label>
      </div>
    {/if}
  {/if}

  {#if loadError}
    <p role="alert" class="error">{loadError}</p><button class="row" onclick={reload}>Retry</button>
  {:else if loading}
    <p class="info" role="status">{model.trim()?'Checking model names…':'Loading chats…'}</p>
  {:else if tab==='manage'}
    {#if active}
      {@const chat=active}
      {@const pinned=session.chats.find(item=>item.id===chat.id)?.pinned}
      {@const source=chat.branch_of && index.get(chat.branch_of.chat_id)}
      {@const children=chats?.filter(item=>item.branch_of?.chat_id===chat.id) || []}
      <form onsubmit={e=>{e.preventDefault();change(chat,'',{title:title.trim()},'Chat renamed.')}}>
        <label>Chat title<input maxlength="100" bind:value={title} required/></label>
        <button class="row primary" disabled={busy || !title.trim() || title.trim()===chat.title}>Rename</button>
      </form>
      <div class="choices">
        {#if pinned!==undefined}
          <button class="row" disabled={busy} onclick={()=>{close();void session.pin()}}>
            {#if pinned}<PinOff size={16}/>Unpin chat{:else}<Pin size={16}/>Pin chat{/if}
          </button>
        {/if}
        <button class="row" disabled={busy} onclick={exportMarkdown}><Download size={16}/>Export Markdown</button>
        <button class="row" disabled={busy || session.runningId===chat.id} onclick={()=>move(chat,'archived')}><Archive size={16}/>Archive chat</button>
        <button class="row" disabled={busy || session.runningId===chat.id} onclick={()=>move(chat,'trashed')}><Trash2 size={16}/>Move to Trash</button>
      </div>
      {#if session.runningId===chat.id}<p class="info">Stop the response before moving this chat.</p>{/if}
      {#if source || children.length}
        <h3><GitBranch size={16}/>Branches</h3>
        {#if source}{@render related(source,'Source response',chat.branch_of?.message_id)}{/if}
        {#each children as child}{@render related(child,'Branch')}{/each}
      {/if}
    {:else}
      <p class="info">Open a saved chat to manage it.</p>
    {/if}
  {:else}
    {#if limited}<p class="info">Showing matches from the latest 60 results. Narrow the search to see more.</p>{/if}
    {#if tab==='trash'}<p class="info">Restore a chat to open it. Permanent deletion keeps token usage totals.</p>{/if}
    {#if deleting}
      {@const target=deleting}
      <div class="confirm">
        <p role="alert">Permanently delete “{target.title}” and its messages? You can’t undo this action.</p>
        <div class="actions">
          <button class="row" disabled={busy} onclick={()=>deleting=undefined}>Cancel</button>
          <button class="row danger" disabled={busy} onclick={()=>deleteChat(target)}>Delete permanently</button>
        </div>
      </div>
    {/if}
    <div class="results">
      {#each hits as hit}
        {@const chat=index.get(hit.id)}
        {#if chat}
          {@const canOpen=chat.visibility==='active'}
          <div class="entry">
            <button class="chat-link" disabled={!canOpen || busy} onclick={()=>openChat(chat.id,hit.message_id || undefined)}>
              <small>
                {new Date(chat.updated_at).toLocaleDateString()}
                {hit.role==='assistant'?' · Answer':hit.role==='user'?' · You':''}
                {tab==='bookmarks' && !canOpen?' · Archived':''}
              </small>
              <strong>{@render highlight(chat.title)}</strong>
              {#if hit.snippet}<span>{@render highlight(hit.snippet)}</span>{/if}
            </button>
            <div class="choices">
              {#if !canOpen}{@render restore(chat)}{/if}
              {#if tab==='bookmarks' && hit.message_id}
                {@const messageId=hit.message_id}
                <button class="row" disabled={busy} onclick={()=>change(chat,'/bookmark/'+encodeURIComponent(messageId),{value:false},'Bookmark removed.')}>
                  <BookmarkMinus size={16}/>Remove bookmark
                </button>
              {:else if tab==='archived'}
                <button class="row" disabled={busy} onclick={()=>move(chat,'trashed')}><Trash2 size={16}/>Move to Trash</button>
              {:else if tab==='trash'}
                <button class="row" disabled={busy || !!deleting} onclick={()=>deleting=chat}><Trash2 size={16}/>Delete</button>
              {:else if canOpen}<ChevronRight size={16}/>{/if}
            </div>
          </div>
        {/if}
      {:else}
        <p class="info" role="status">
          {query || model || from || to?'No matching conversations.':tab==='bookmarks'?'Bookmark a completed answer to find it here.':
            tab==='trash'?'Trash is empty.':tab==='archived'?'No archived chats.':'No conversations yet.'}
        </p>
      {/each}
    </div>
  {/if}
{/if}

<style>
  h2 {font-size:22px;letter-spacing:-.45px;font-weight:620}
  h3,.tabs,.findbar,.choices,.entry,form {display:flex;align-items:center;gap:6px}
  h3 {margin:20px 0 5px;font-size:16px}
  .tabs,.choices {flex-wrap:wrap;font-size:15px}
  .tabs {gap:3px;border-bottom:1px solid var(--line);padding-bottom:12px;margin-bottom:16px;color:var(--muted)}
  .tabs button,.choices button {gap:6px;padding-inline:9px}
  button[aria-pressed=true],button[aria-expanded=true] {color:var(--accent);background:var(--tint);font-weight:580}
  .findbar {margin-bottom:10px}
  .findbar input[type=search],form label input {margin:0;min-width:0}
  .filters {display:grid;gap:9px;grid-template-columns:repeat(auto-fit,minmax(min(170px,100%),1fr))}
  .filters label {font-size:14px;color:var(--muted);min-width:0}
  .filters label input {color:var(--text);margin-top:4px;min-width:0}
  form {align-items:flex-end;margin:8px 0 16px;gap:12px}
  form label {flex:1;min-width:0;font-size:15px}
  form label input {margin-top:6px;font-size:16px}
  form button {min-height:44px}
  .error {padding-left:10px;margin-block:10px}
  .results {max-height:50dvh;overflow:auto;padding-inline:4px}
  .entry {padding:7px 0;border-bottom:1px solid var(--line);font-size:15px}
  .entry:last-child {border-bottom:0}
  .chat-link {display:grid;flex:1;min-width:0;text-align:left;border-radius:8px;padding:5px 8px;overflow-wrap:anywhere}
  .chat-link:not(:disabled):hover {background:var(--hover)}
  .chat-link:disabled {opacity:1}
  .chat-link small,.chat-link span {color:var(--muted)}
  .chat-link strong {font-size:16px;font-weight:600}
  mark {background:color-mix(in srgb,var(--accent) 22%,transparent);color:var(--text);border-radius:3px}
  .confirm {padding:12px;border-radius:12px;background:var(--side);margin:8px 0;overflow-wrap:anywhere}
  .confirm .actions {margin-top:8px}
  .danger {background:#a52c2c;color:white}
  @media(max-width:640px){
    .entry:has(.row) {flex-wrap:wrap}
    .entry:has(.row) .chat-link {flex-basis:100%}
    .tabs button {font-size:14px}
    .tabs button :global(svg) {display:none}
    .results {max-height:43dvh}
  }
</style>
