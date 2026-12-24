<script lang="ts">
  import { onMount, tick, untrack } from 'svelte'
  import { Dialog } from 'bits-ui'
  import {
    PanelLeft, SquarePen, Search, MessageSquare, Pin, PinOff, ChevronDown, Settings as Gear,
    Moon, Sun, X, ArrowUp, ArrowDown, Play, Pencil, Plus, ListPlus, Square, Send, LoaderCircle,
    ChevronRight, RotateCcw, Palette, SlidersHorizontal, ExternalLink, Cpu, Check, BookOpen,
    FolderOpen, ListChecks, Minimize, Maximize, Columns2, SquareTerminal, Command as CommandIcon,
    GitBranch, ShieldAlert, Quote, Paperclip, Globe, Puzzle, Expand, Download, Library,
    Ellipsis, Bookmark, BookmarkMinus, FileText, BookMarked, ScrollText
  } from '@lucide/svelte'
  import Mark from '../Mark.svelte'
  import AppearancePanel from './AppearancePanel.svelte'
  import { themes } from '../preferences'
  import { restore, persist, copyPrefs } from './appearance'
  import { savedEditTargets } from './agentOutcome'
  import { Session, type SearchChoice, type Thread, type RecoveryState } from './chat.svelte'
  import Recovery from './Recovery.svelte'
  import { storage, read, write, prefix, options } from './local.svelte'
  import Answer from './Answer.svelte'
  import ModelPicker from './ModelPicker.svelte'
  import ModelLibrary from './ModelLibrary.svelte'
  import PromptLibrary from './PromptLibrary.svelte'
  import ChatLibrary from './ChatLibrary.svelte'
  import Addons from './Addons.svelte'
  import AttachFiles from './AttachFiles.svelte'
  import type { Attachment } from './attachments'
  import { splitThinking } from './answer'
  import ResponseOptions from './ResponseOptions.svelte'
  import Activity from './ActivityPanel.svelte'
  import RawLogs from './RawLogs.svelte'
  import Comparison from './Comparison.svelte'
  import Workspace from './Workspace.svelte'
  import Commands from './Commands.svelte'
  import { commands, type Command } from './commands'
  import { planPrompt, folderName, type AccessCheck } from './workspace'
  import { getComparison, type BranchChoice } from './compare'
  import { problem } from './api'
  import type { ToolActivity } from './activity.svelte'
  import './live.css'
  import './customize.css'

  const session = new Session()
  const models = session.models
  const system = window.matchMedia('(prefers-color-scheme: dark)')
  const titles = {
    search:'Search chats',settings:'Appearance',model:'Local models',response:'Response settings',
    context:'Context usage', queue:'Edit queued prompt', consent:'Repeat web search?', nav:'Conversations',
    workspace:'Workspace', recovery:'Review changes', commands:'Commands', add:'Add', activity:'Workspace activity', 'raw-logs':'Raw logs',
    authorize:'Confirm workspace access', answer:'Answer actions', comparison:'Answers',
    chatLibrary:'Chat library', manage:'Manage chat', prompts:'Prompt library', downloads:'Get models',
    web:'Web search', addons:'Add-ons', expanded:'Expanded editor', files:'Attach files', file:'Attachment preview'
  }
  type Sheet = keyof typeof titles
  const initial = restore()
  let warning = $state(initial.warning)
  let saved = initial.prefs
  let prefs = $state(copyPrefs(saved))
  let prefersDark = $state(system.matches)
  let dark = $derived(prefs.mode === 'system' ? prefersDark : prefs.mode === 'dark')
  let theme = $derived(themes[prefs.theme])
  let color = $derived(prefs.custom[prefs.theme]?.[dark?'dark':'light'] ?? theme.colors[prefs.accents[prefs.theme]][dark?2:1])
  let active = $derived(session.active)
  let busy = $derived(session.busy)
  let queued = $derived(!active.agentMode && (busy || active.queue.length > 0))
  let elsewhere = $derived(session.runningId && !session.current)
  let pinned = $derived(session.chats.find(c=>c.id===active.id)?.pinned)
  let width = $state(window.innerWidth)
  let sheet = $state<Sheet>('model')
  let open = $state(false)
  let collapsed = $state<boolean|null>(null)
  let focus = $state(false)
  let panel = $state<Thread|null>(null)
  let reviewing = $derived(panel===active && !focus && width>=910 && prefs.review==='auto')
  let hideHistory = $derived((open && sheet==='settings' && prefs.history!==saved.history) || collapsed===null
    ? prefs.history==='collapsed' : collapsed)
  let sidebar = $derived(width >= 800 && !hideHistory && !focus && !reviewing)
  let split = $state(.44)
  let panelWidth = $derived(Math.max(420,Math.min(width-490,Math.round(width*split))))
  let pending = $derived(active.activity.pending)
  let hasActivity = $derived(!!active.activity.items.length)
  let latest = $derived(active.messages.findLast(m=>m.type==='assistant' && m.status==='complete'))
  let actions = $derived(commands(focus,!!latest,hasActivity))
  let shortcuts = $derived(prefs.shortcuts.flatMap(id=>actions.filter(a=>a.id===id)))
  let slash = $state(false)
  let highlighted = $state(0)
  let suggestions = $derived(slash && /^\/[a-z]*$/i.test(active.draft)
    ? actions.filter(a=>a.id.startsWith(active.draft.slice(1).toLowerCase()) && !('disabled' in a && a.disabled)) : [])
  let accessDetails = $state<AccessCheck>()
  let grantAccess: ((value:boolean)=>void)|undefined
  let selectedAnswer = $state('')
  let mode = $state<'compare'|'alternative'|'edit'|'regenerate'>('compare')
  let alternatives = $state<number|null>(null)
  let compareError = $state('')
  let branchDisabled = $derived(!session.canSend || !!session.current || !models.ready)
  let quote = $state('')
  let previous: HTMLElement|null
  let query = $state('')
  let webQuery = $state('')
  let filePicker:HTMLInputElement
  let files = $state.raw<File[]>([])
  let previewFile = $state<Attachment>()
  let dragging=$state(false)
  let dragDepth=0
  let canSubmit=$derived(session.canSend && !!(active.draft.trim() || active.files.length) && !active.missing &&
    !(active.agentMode && (busy || active.queue.length || models.status.agent?.version!==1)))
  let librarySheet=$derived(['downloads','prompts','chatLibrary','search','manage'].includes(sheet))
  let savedAnswer=$derived(active.messages.find(m=>m.id===selectedAnswer)?.bookmarked)
  let toast = $state('')
  let noticeTimer: ReturnType<typeof setTimeout>
  let transcript: HTMLElement
  let composer: HTMLTextAreaElement
  let appearanceButton: HTMLButtonElement
  let selection: {start:number;end:number;direction:'none'|'forward'|'backward';draft:string}|undefined
  let anchor: {node:Element;offset:number}|undefined
  let nearEnd = $state(true)
  let visibleMessages=$derived(active.messages.slice(active.firstVisible,active.endVisible ?? undefined))
  let ctrlEnter = $state(read('ctrlEnter') === true)
  let searchDetails = $state({query:'',destination:'',retry:false})
  let confirm: ((value:SearchChoice)=>void)|undefined
  let previousRun: string|null = null
  let starting = $derived(session.starting)
  let label = $derived(models.offline?'Offline':models.unloading?'Unloading':models.loading?'Loading':
    session.runningId?'Generating':models.status.status==='error'?'Model error':models.modelName?'Ready':
    !models.initialized?'Connecting':models.idle?'Unloaded after idle':'No model loaded')
  let lastUsage = $derived(active.messages.at(-1)?.metrics)
  let contextLimit = $derived(session.preview?.context_size || models.status.loaded_settings.context_size)
  let usage = $derived(session.preview?.prompt_tokens ?? (
    lastUsage?.model===models.modelName && lastUsage?.context_size===contextLimit ? Number(lastUsage?.context_used) : 0))
  let percent = $derived(contextLimit && usage ? Math.round(100 * usage / contextLimit) : 0)
  let modelLabel = $derived(models.modelName.replace(/\.gguf$/i,'') || 'Choose model')
  let hasHistory = $derived(!!session.chats.length)

  function notify(message:string) {
    toast=message
    clearTimeout(noticeTimer)
    noticeTimer=setTimeout(()=>toast='',2500)
  }
  async function copy(text:string) {
    try { await navigator.clipboard.writeText(text); notify('Copied to clipboard') }
    catch { notify('Clipboard unavailable. Select text to copy it.') }
  }
  let recovery=$state.raw<RecoveryState|null>(null)
  let recoveryRun=$state('')
  let recoveryError=$state('')
  let recovering=$state(false)
  let configuringRecovery=false
  let recoveryRequest=0
  async function reviewChanges(checkpoint?:string) {
    const t=active, run=t.last?.run_id
    if (!run || !t.last?.recoverable || recovering) return
    const request=++recoveryRequest
    const undo=checkpoint && recovery ? {version:recovery.version,checkpoint_id:checkpoint} : undefined
    if (!undo) recovery=null
    recoveryRun=run
    recoveryError=''
    show('recovery')
    if (!t.workspace) return
    recovering=true
    try {
      const result=await session.reviewChanges(t,run,undo)
      if (request===recoveryRequest && t===active && t.last?.run_id===run) recovery=result
    } catch(e) {
      if (request===recoveryRequest) {recovery=null; recoveryError=problem(e)}
    } finally {if (request===recoveryRequest) recovering=false}
  }
  function show(which:Sheet) {
    slash=false
    if (!open) previous=document.activeElement as HTMLElement
    if (which==='settings') {
      selection={start:composer.selectionStart,end:composer.selectionEnd,direction:composer.selectionDirection,draft:active.draft}
      const top=transcript.getBoundingClientRect().top
      const node=nearEnd?undefined:Array.from(transcript.querySelectorAll('.read > .bubble,.read > article'))
        .find(el=>el.getBoundingClientRect().bottom>top)
      anchor=node?{node,offset:node.getBoundingClientRect().top-top}:undefined
    }
    toast=''
    sheet=which
    query=''
    open=true
    if (which==='web') webQuery=active.search ?? ''
    if (which==='queue') webQuery=session.editing?.webQuery ?? ''
    if (['search','queue','commands','web','expanded'].includes(which)) tick().then(()=>document.getElementById('live-input')?.focus())
  }
  function dismiss() {
    configuringRecovery=false
    recoveryRequest++
    recovery=null
    recovering=false
    const customizing=sheet==='settings'
    if (customizing) prefs=copyPrefs(saved)
    if (sheet==='queue') session.editing=null
    if (sheet==='file') previewFile=undefined
    if (sheet==='files') files=[]
    confirm?.('cancel')
    confirm=undefined
    grantAccess?.(false)
    grantAccess=undefined
    const returnFocus=previous
    previous=null
    open=false
    tick().then(()=>{
      if (customizing) {
        if (selection && selection.draft===active.draft)
          composer.setSelectionRange(selection.start,selection.end,selection.direction)
        restorePosition()
        anchor=selection=undefined
      }
      const button=returnFocus?.isConnected?returnFocus:customizing?appearanceButton:null
      if (!open) button?.focus({preventScroll:true})
    })
  }
  function restorePosition() {
    if (!anchor?.node.isConnected) return
    transcript.scrollTop+=anchor.node.getBoundingClientRect().top-transcript.getBoundingClientRect().top-anchor.offset
    checkScroll()
  }
  // Reflow around the same turn when adjusting typography in a long conversation.
  $effect(()=>{
    if (open && sheet==='settings') {
      const {theme,preset,fontSize,lineHeight,width,typeface,density,metrics,history,review}=prefs
      void tick().then(restorePosition)
    }
  })
  function saveAppearance() {
    if (prefs.history!==saved.history) collapsed=null
    if (prefs.review==='sheet') panel=null
    saved=copyPrefs(prefs)
    warning=persist(saved)?'':'Appearance is only available in this tab. Browser storage is unavailable.'
  }
  function apply() {
    saveAppearance()
    dismiss()
    if (!warning) notify('Appearance saved')
  }
  function toggleTheme() {
    prefs.mode=dark?'light':'dark'
    saveAppearance()
  }
  session.consent=(query,destination,retry)=>new Promise(resolve=>{
    if (open) return resolve('cancel')
    searchDetails={query,destination,retry}
    confirm=resolve
    show('consent')
  })
  session.authorize=details=>new Promise(resolve=>{
    if (open) return resolve(false)
    accessDetails=details
    grantAccess=resolve
    show('authorize')
  })
  session.onApproval=t=>{
    session.stateText='A workspace action needs approval.'
    if (active===t && !open && !focus) openActivity()
  }
  session.onCompare=(t,id)=>{
    if (active===t && !open) compare('compare',id)
  }
  function openActivity() {
    if (width<910 || focus || prefs.review==='sheet') show('activity')
    else {
      if (open) dismiss()
      panel=active
    }
  }
  function closeActivity() {
    active.activity.selected=''
    if (open && sheet==='activity') dismiss()
    panel=null
  }
  function focusDraft() {
    tick().then(()=>{composer.focus();composer.setSelectionRange(composer.value.length,composer.value.length)})
  }
  function chooseMode(value:string) {
    const draft = active.draft
    active.agentMode = value==='agent'
    if (value==='plan' && !active.planning) active.edit(planPrompt+draft,true)
    else active.edit(active.planning && value!=='plan' && draft.startsWith(planPrompt)
      ? draft.slice(planPrompt.length) : draft,value==='plan')
    active.error=''
  }
  function addNote(text:string) {
    active.edit([active.draft,text].filter(Boolean).join('\n\n'))
    notify('Added to draft')
  }
  function actionSummary(calls:ToolActivity[]) {
    const {name,status,target}=calls[calls.length-1]
    const verb = name==='read_file'?'Read file':name==='list_files'?'List files':name==='search'?'Search':
      name==='edit_file'?'Edit file':name==='run_check'?'Run check':name==='web_search'?'Web search':name
    const result = status==='approval'?'Needs approval':status==='OK'?'Completed':status==='DENIED'?'Declined':
      status==='TIMED_OUT'?'Timed out':status[0]?.toUpperCase()+status.slice(1).toLowerCase()
    return [calls.length>1?calls.length+' actions':'',verb,target && name!=='web_search'?target:'',result].filter(Boolean).join(' · ')
  }
  function checkSelection() {
    const selection=window.getSelection()
    const node=selection?.anchorNode
    const prose=node?.parentElement?.closest('.assistant .prose')
    quote=prose && transcript?.contains(prose) && selection && prose.contains(selection.focusNode)
      ? selection.toString().trim() : ''
  }
  async function answerActions(id:string) {
    const t=active
    selectedAnswer=id
    alternatives=null
    compareError=''
    show('answer')
    try {
      const result=await getComparison(t.id,id)
      if (selectedAnswer===id && active===t) alternatives=result.alternatives.length
    } catch(e) {if (selectedAnswer===id && active===t) compareError=problem(e)}
  }
  function compare(action:typeof mode, id=selectedAnswer) {
    mode=action
    selectedAnswer=id
    show('comparison')
  }
  function branch(choice:BranchChoice) {
    if (branchDisabled) return
    active.scroll=transcript.scrollTop
    dismiss()
    panel=null
    void session.branch(choice)
  }
  function run(id:Command['id'], fromComposer=false) {
    slash=false
    if (fromComposer) active.edit('')
    if (id==='plan') {
      if (open) dismiss()
      active.agentMode=false; active.edit(active.planning?active.draft:planPrompt+active.draft,true)
      focusDraft()
    } else if (id==='focus') {
      if (open) dismiss()
      focus=!focus
      focusDraft()
    } else if (id==='compare') {
      if (latest) compare('compare',latest.id)
    } else if (id==='activity') openActivity()
    else show(id==='tune'?'response':id)
  }
  function resizePanel(e:PointerEvent) {
    if (e.buttons===1 && (e.currentTarget as HTMLElement).hasPointerCapture(e.pointerId))
      split=Math.min(width-490,Math.max(420,width-e.clientX))/width
  }
  function resizeKey(e:KeyboardEvent) {
    if (e.key==='ArrowLeft'||e.key==='ArrowRight') {
      e.preventDefault()
      split=(panelWidth+(e.key==='ArrowLeft'?24:-24))/width
    }
  }
  function changeNav() {
    if (width < 800 || reviewing || focus) show('nav')
    else collapsed=sidebar
  }
  function checkScroll() {
    nearEnd=transcript.scrollHeight-transcript.scrollTop-transcript.clientHeight<56
  }
  async function bottom() {
    const t=active
    if (t.endVisible!==null) t.showLatest()
    await tick()
    if (!transcript || t!==active) return
    transcript.scrollTop=transcript.scrollHeight
    nearEnd=true
  }
  async function extendHistory(earlier:boolean) {
    const t=active
    const marker=transcript.querySelector<HTMLElement>('[data-message-id]')
    const top=marker?.getBoundingClientRect().top
    if (earlier) t.showEarlier()
    else t.showNewer()
    await tick()
    if (active!==t) return
    if (marker?.isConnected && top!==undefined)
      transcript.scrollTop+=marker.getBoundingClientRect().top-top
    checkScroll()
  }
  session.onUpdate=(t,force)=>{ if (t===active && (force||nearEnd && t.endVisible===null)) void bottom() }
  function exportMarkdown() {
    const turns=active.messages.map(m=>m.type==='user'?'## You\n\n'+m.content:
      '## Assistant\n\n'+splitThinking(m.content).answer.trim())
    const data=['# '+active.title,...turns].join('\n\n')+'\n'
    const link=document.createElement('a')
    link.download='chat-'+active.id+'.md'
    link.href=URL.createObjectURL(new Blob([data],{type:'text/markdown;charset=utf-8'}))
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),10000)
  }
  async function select(id:string, messageId?:string) {
    if (open) dismiss()
    slash=false
    panel=null
    active.scroll=transcript.scrollTop
    await session.select(id)
    if (active.id===id && messageId) active.reveal(messageId)
    await tick()
    if (active.id!==id) return
    transcript.scrollTop=active.scroll ?? transcript.scrollHeight
    if (messageId) {
      const match=Array.from(transcript.querySelectorAll<HTMLElement>('[data-message-id]'))
        .find(node=>node.dataset.messageId===messageId)
      if (match) {
        match.scrollIntoView({block:'center'})
        match.tabIndex=-1
        match.focus({preventScroll:true})
        match.classList.add('located')
        setTimeout(()=>match.classList.remove('located'),3500)
      }
    }
    checkScroll()
    if (width>=800 && id==='new') composer.focus()
    if (active.activity.pending && !focus) openActivity()
  }
  function storageChange(e:StorageEvent) {
    const drafts=prefix+'draft.'
    if (e.key?.startsWith(drafts)) session.draftChanged(e.key.slice(drafts.length))
  }
  function pickFiles(selected:FileList|null) {
    if (!selected?.length) return
    files=Array.from(selected)
    show('files')
  }
  function drag(e:DragEvent) {
    if (!e.dataTransfer?.types.includes('Files')) return
    e.preventDefault()
    if (e.type==='drop') {
      dragging=false
      dragDepth=0
      if (!open) pickFiles(e.dataTransfer.files)
    } else if (!open) {
      if (e.type==='dragenter') dragDepth++
      if (e.type==='dragleave') dragDepth=Math.max(0,dragDepth-1)
      dragging=dragDepth>0
    }
  }
  function sendExpanded() {
    if (!canSubmit) return
    dismiss()
    session.submit()
    focusDraft()
  }
  function syncMode() { prefersDark=system.matches }
  onMount(()=>{
    void session.start().then(()=>{
      if (width>=800 && document.activeElement===document.body && !open) composer.focus()
      void bottom()
    })
    const resize = new ResizeObserver(()=>{
      if (nearEnd) transcript.scrollTop=transcript.scrollHeight
      else checkScroll()
    })
    resize.observe(transcript)
    system.addEventListener('change',syncMode)
    window.addEventListener('storage',storageChange)
    return ()=>{
      resize.disconnect()
      system.removeEventListener('change',syncMode)
      window.removeEventListener('storage',storageChange)
      clearTimeout(noticeTimer)
      session.clearPreview()
      models.stopPolling()
    }
  })

  $effect(()=>{
    const t=active
    const workspace=t.workspace
    const planning=t.planning
    const settings=options(t.options)
    const path=t.loaded && session.ready && !session.current && models.ready && !(open && sheet==='model')
      ? models.status.model_path : ''
    const draft=path?t.composed:''
    if (!t.agentMode) untrack(()=>session.schedulePreview(t,draft,settings,path,workspace,planning))
    else session.clearPreview()
  })
  // Another tab or a refresh can leave an active reply without a local reader.
  $effect(()=>{
    const remote = session.current ? null : models.status.active_chat_id
    if (previousRun && !remote && !session.current) {
      const id=previousRun
      untrack(()=>{
        void session.reloadIndex()
        const thread=active
        if (thread.id===id) void session.fetchThread(thread).then(()=>session.onUpdate(thread))
      })
    }
    previousRun=remote
  })
  function handleKeys(e:KeyboardEvent) {
    if (e.isComposing || e.repeat || e.defaultPrevented || open || !(e.ctrlKey || e.metaKey)) return
    if (e.key.toLowerCase()==='k') {e.preventDefault(); show('commands')}
    if (e.shiftKey && e.key.toLowerCase()==='x' && busy) {e.preventDefault(); void session.stop()}
  }
  function sendKey(e:KeyboardEvent) {
    if (suggestions.length && !e.isComposing && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
      if (e.key==='Escape') {e.preventDefault();slash=false;return}
      if (e.key==='ArrowDown' || e.key==='ArrowUp') {
        e.preventDefault()
        highlighted=(highlighted+suggestions.length+(e.key==='ArrowDown'?1:-1))%suggestions.length
        tick().then(()=>document.getElementById('slash-'+highlighted)?.scrollIntoView({block:'nearest'}))
        return
      }
      if (e.key==='Enter' && suggestions[highlighted]) {
        e.preventDefault()
        if (!e.repeat) run(suggestions[highlighted].id,true)
        return
      }
    }
    if (e.key!=='Enter'||e.isComposing||e.altKey||e.shiftKey||!!(e.ctrlKey||e.metaKey)!==ctrlEnter) return
    e.preventDefault()
    if (!e.repeat) session.submit()
  }
  function move(index:number,delta:number) {
    const q=active.queue
    const item=q.splice(index,1)[0]
    q.splice(index+delta,0,item)
    active.saveQueue()
  }
  function editQueue() {
    if (!session.editing || (!query.trim() && !session.editing.files?.length)) return
    if (session.editing.webQuery!==undefined) {
      if (!webQuery.trim() || webQuery.trim().length>500) return
      session.editing.webQuery=webQuery.trim()
    }
    session.editing.message=query.trim()
    active.saveQueue()
    dismiss()
  }
  function retryConnection() {
    void models.retry()
    void session.reloadIndex()
    if (!active.loaded) void session.fetchThread(active)
  }
</script>

<svelte:window bind:innerWidth={width} onkeydown={handleKeys} ondragenter={drag} ondragover={drag} ondragleave={drag} ondrop={drag}/>
<svelte:document onselectionchange={checkSelection}/>

{#snippet navigation()}
  <nav aria-label="Chat history">
    <div class="brand">
      <span class="logo"><Mark theme={prefs.theme}/></span>{theme.brand}
      <button class="icon" aria-label="Collapse sidebar" onclick={()=>open?dismiss():changeNav()}><PanelLeft size={18}/></button>
    </div>
    <button class="new row" aria-label="New chat" onclick={()=>select('new')}>
      {#if prefs.theme==='claude'||prefs.theme==='github-copilot'}<Plus size={17}/>{:else}<SquarePen size={17}/>{/if}
      New chat
    </button>
    <button class="row search" aria-label="Commands" onclick={()=>show('commands')}><CommandIcon size={17}/> Commands <kbd>Ctrl K</kbd></button>
    <button class="row history-search" onclick={()=>show('search')}><Search size={17}/> Search chats</button>
    <button class="row history-search" onclick={()=>show('chatLibrary')}><Library size={17}/> Chat library</button>
    <div class="history">
      {#if session.indexError}
        <p class="info error">{session.indexError}</p>
        <button class="row" onclick={()=>session.reloadIndex()}>Reload history</button>
      {:else if !hasHistory && session.ready}
        <p class="info">Your conversations will appear here.</p>
      {/if}
      {#each ['Needs approval','Running','Pinned','Recent'] as category}
        {@const group=session.chats.filter(c=>(session.runningId===c.id
          ? session.current?.activity.pending?'Needs approval':'Running'
          : c.pinned?'Pinned':'Recent')===category)}
        {#if group.length}
          <h2>{#if category==='Pinned'}<Pin size={13}/>{:else if category==='Needs approval'}<ShieldAlert size={14}/>{/if}{category}</h2>
          {#each group as c (c.id)}
            <button class="row item" aria-label={c.title} title={c.title} aria-current={c.id===active.id?'page':undefined} onclick={()=>select(c.id)}>
              <MessageSquare size={16}/><span>{c.title}</span>
              {#if session.runningId===c.id}<LoaderCircle size={15} class="spin"/>{/if}
            </button>
          {/each}
        {/if}
      {/each}
    </div>
    <a href="/classic/" target="_blank" rel="noopener" class="original">Original playground <ExternalLink size={14}/></a>
    <div class="sidefoot">
      <button class="row" onclick={()=>show('settings')}><Gear size={18}/>Settings</button>
      <button class="icon" aria-label={dark?'Use light mode':'Use dark mode'} onclick={toggleTheme}>
        {#if dark}<Sun size={18}/>{:else}<Moon size={18}/>{/if}
      </button>
    </div>
  </nav>
{/snippet}

{#snippet author(name:unknown)}
  <div class="author"><span class="logo"><Mark theme={prefs.theme}/></span>
    <strong title={typeof name==='string'?name:''}>{typeof name==='string'?name.replace(/\.gguf$/i,''):'Assistant'}</strong>
  </div>
{/snippet}

{#snippet modePicker()}
  <select class="mode-picker" aria-label="Mode" disabled={busy || starting}
    value={active.agentMode?'agent':active.planning?'plan':'chat'} onchange={e=>chooseMode(e.currentTarget.value)}>
    <option value="chat">Chat</option>
    <option value="plan">Plan</option>
    {#if models.status.agent?.version===1 || active.agentMode}
      <option value="agent" disabled={models.status.agent?.version!==1}>Agent</option>
    {/if}
  </select>
{/snippet}

{#snippet latestActions(t:Thread)}
  {#if t.last?.mode==='agent' && !session.runningId && t.loaded && !t.loading}
    {#if t.last.recoverable && t.last.run_id}
      <button class="row continue" onclick={()=>reviewChanges()}><RotateCcw size={14}/> Review changes</button>
    {/if}
    {#if t.agentMode}
      <button class="row continue" onclick={()=>{chooseMode('chat');focusDraft()}}>
        <MessageSquare size={14}/> Back to Chat
      </button>
    {/if}
    {#if models.status.agent?.version===1 && !t.draft && t.last.request?.message}
      <button class="row continue" onclick={()=>{chooseMode('agent');t.edit(t.last?.request?.message ?? '',false);focusDraft()}}>
        <Pencil size={14}/> Edit task
      </button>
    {/if}
  {/if}
  {#if t.last && t.last.mode!=='agent' && !session.runningId && t.loaded && !t.loading}
    {#if t.last.type==='user' || t.last.status!=='complete'}
      <button class="row retry" disabled={!session.canSend} onclick={()=>session.retry(t)}>
        <RotateCcw size={14}/>{t.last.type==='user'?'Resume':'Retry'}
      </button>
      {#if t.workspace && !t.last.request?.web_query}
        <button class="row continue" disabled={!session.canSend} onclick={()=>session.retry(t,true)}>
          <FolderOpen size={14}/>Retry with read access
        </button>
      {/if}
    {:else}
      <button class="row continue" disabled={!session.canSend} onclick={()=>session.continueChat(t)}>
        <Play size={13}/> Continue
      </button>
      {#if models.status.agent?.version===1 && !t.draft && t.last.request_id && read('plan.'+t.id+'.'+t.last.request_id)===true}
        <button class="row continue" onclick={()=>{
          chooseMode('agent')
          t.edit(splitThinking(t.last?.content ?? '').answer,false)
          focusDraft()
        }}><ListChecks size={14}/> Start from plan</button>
      {/if}
    {/if}
  {/if}
{/snippet}

{#snippet activityView(t:Thread)}
  {#key t.id}
    <Activity activity={t.activity} chatId={t.id} prompt={t.messages.findLast(m=>m.type==='user')?.content || ''}
      collapseReads={prefs.collapseReads} syntaxHighlighting={prefs.syntaxHighlighting}
      busy={!!session.runningId || models.busy || models.offline || t.loading}
      note={addNote} close={closeActivity} refresh={()=>session.fetchThread(t)}
      revise={()=>{closeActivity();focusDraft()}}/>
  {/key}
{/snippet}

<div class="workspace live" data-mode={dark?'dark':'light'} data-theme={prefs.theme} data-preset={prefs.preset}
    data-typeface={prefs.typeface} data-density={prefs.density} data-corners={prefs.corners}
    data-metrics={String(prefs.metrics)}
    style:--accent={color} style:--font-size={prefs.fontSize+'px'} style:--leading={prefs.lineHeight}
    style:--reading-width={prefs.width+'ch'}>
  {#if sidebar}{@render navigation()}{/if}
  <input hidden type="file" multiple bind:this={filePicker} onchange={e=>{pickFiles(e.currentTarget.files);e.currentTarget.value=''}}/>
  {#if dragging}<div class="fileDrop" role="status"><Paperclip size={20}/> Drop to attach files to this draft</div>{/if}
  <main>
    <header class="bar">
      {#if !sidebar}<button class="icon" aria-label="Open sidebar" onclick={changeNav}><PanelLeft size={19}/></button>{/if}
      {#if focus}<button class="icon" aria-label="Exit focus" title="Exit focus" onclick={()=>run('focus')}><Minimize size={18}/></button>{/if}
      <h1>{active.title}</h1>
      {#if pinned!==undefined}
        <button class="icon pin" title={pinned?'Unpin chat':'Pin chat'} aria-label={pinned?'Unpin chat':'Pin chat'} onclick={()=>session.pin()}>
          {#if pinned}<PinOff size={15}/>{:else}<Pin size={15}/>{/if}
        </button>
        <button class="icon manage-chat" title="Manage chat" aria-label="Manage chat" onclick={()=>show('manage')}><Ellipsis size={18}/></button>
      {/if}
      <button class="row status" class:connected={!!models.modelName && !models.offline} onclick={()=>show('model')} title={models.modelName || label}>
        {#if models.loading || session.runningId}<LoaderCircle size={14} class="spin"/>{:else}<i></i>{/if}
        <span>Local · </span>{label}
      </button>
      {#if hasActivity}
        <button class="row activity-trigger" aria-label="Activity" class:pending={!!pending} title="Workspace activity" onclick={()=>reviewing?closeActivity():openActivity()}>
          <SquareTerminal size={17}/><span>Activity</span>
        </button>
      {/if}
      {#if active.rawLogs.runs.length || (active.agentMode && models.status.agent?.raw_logs)}
        <button class="row activity-trigger log-trigger" aria-label="Raw logs" aria-haspopup="dialog"
          class:recording={active.rawLogs.runs[0]?.running} title="Agent raw logs" onclick={()=>show('raw-logs')}>
          <ScrollText size={17}/><span>Raw logs</span>
        </button>
      {/if}
      <button class="row theme-trigger" bind:this={appearanceButton} aria-label="Appearance settings" title="Change theme" onclick={()=>show('settings')}><Palette size={17}/><span>{theme.name}</span></button>
    </header>
    <button class="skip-draft row" onclick={()=>composer.focus()}>Skip to message</button>
    <!-- svelte-ignore a11y_no_noninteractive_tabindex (keyboard scrolling in a named region) -->
    <section class="transcript" aria-label="Conversation" tabindex="0" bind:this={transcript} onscroll={checkScroll}>
      <div class="read">
        {#if active.loading && !active.loaded}
          <div class="empty"><LoaderCircle class="spin" size={24}/>Opening chat…</div>
        {:else if !active.messages.length}
          <div class="empty">
            <span class="logo"><Mark theme={prefs.theme}/></span>
            {#if models.loading || !session.ready}
              <h2>{label}…</h2>
              {#if models.loading && !models.unloading}<button class="row" onclick={()=>models.unload()}>Cancel load</button>{/if}
            {:else if !models.modelName}
              <h2>Choose a local model</h2>
              <p>{models.list.length?'Load a GGUF model to start chatting.':'Place a GGUF file in the models folder or download one from Get models.'}</p>
              <button class="row primary" onclick={()=>show('model')}><Cpu size={17}/> Browse models</button>
            {:else}
              <h2>{theme.welcome}</h2>
              <div>
                <button class="row" onclick={()=>show('response')}><SlidersHorizontal size={16}/>Response settings</button>
                <button class="row" onclick={()=>show('prompts')}><BookMarked size={16}/>Prompt library</button>
                {#if hasHistory}<button class="row" onclick={()=>show('search')}><BookOpen size={16}/>Open recent</button>{/if}
              </div>
            {/if}
          </div>
        {:else}
          {#if active.firstVisible}
            <button class="row more-turns" onclick={()=>extendHistory(true)}><ArrowUp size={15}/>Show earlier messages · {active.firstVisible}</button>
          {/if}
          {#each visibleMessages as m (m.type+':'+m.id)}
            {#if m.type==='user'}
              <div class="bubble" data-message-id={m.id}>{m.content}</div>
            {:else}
              {@const calls=m.status==='streaming' ? active.activity.items.filter(i=>i.run===m.id) : m.tool_activity}
              {@const savedEdits=m.mode==='agent' && m.status==='interrupted' ? savedEditTargets(calls) : []}
              <article class="assistant" data-message-id={m.id}>
                {@render author(m.mode==='agent'?'Agent':m.metrics?.model)}
                {#if m.bookmarked}<div class="saved-answer"><Bookmark size={13} fill="currentColor"/>Bookmarked</div>{/if}
                {#if calls?.length}
                  <button class="row call-log" onclick={openActivity}>
                    <SquareTerminal size={16}/>{actionSummary(calls)}
                    <ChevronRight size={14}/>
                  </button>
                {/if}
                {#if m.status==='streaming' && m.mode==='agent'}
                  <div class="working"><LoaderCircle class="spin" size={15}/> {session.stateText}</div>
                {:else if !calls?.length && m.status==='streaming' && !m.content}
                  <div class="working"><LoaderCircle class="spin" size={15}/> Waiting for first token…</div>
                {/if}
                {#if m.content || m.status!=='streaming'}
                  <Answer content={m.content} streaming={m.status==='streaming'} metrics={m.metrics} {copy}
                    syntaxHighlighting={prefs.syntaxHighlighting}
                    actions={m.status==='complete' && m.mode!=='agent'?()=>answerActions(m.id):undefined}/>
                {/if}
                {#each m.references ?? [] as ref}
                  {@const available=active.activity.items.some(item=>item.run===m.id && item.id===ref.action_id && item.output)}
                  <button class="row agent-source" title={available?'Show source excerpt':'Show saved source location'}
                    onclick={()=>{active.activity.selected=m.id+":"+ref.action_id;openActivity()}}>
                    <FileText size={14}/><span>{ref.path}</span> · {ref.start_line}–{ref.end_line}<ChevronRight size={14}/>
                  </button>
                {/each}
                {#if m.status==='interrupted' || m.status==='error'}
                  <p class="interruption">{m.error || (m.interruption_reason==='stopped'?'Response stopped':'Response interrupted')}</p>
                  {#each savedEdits as target}<p class="interruption">Saved {target}.</p>{/each}
                {/if}
              </article>
            {/if}
          {/each}
          {#if active.endVisible!==null}
            <button class="row more-turns" onclick={()=>extendHistory(false)}><ArrowDown size={15}/>Show newer messages · {active.messages.length-active.endVisible}</button>
          {:else}
            {@render latestActions(active)}
          {/if}
        {/if}
      </div>
    </section>
    <div class="dock">
      {#if !nearEnd || active.endVisible!==null}<button class="jump icon" aria-label="Jump to latest" title="Jump to latest" onclick={bottom}><ArrowDown size={17}/></button>{/if}
      {#if quote}
        <button class="row quote" onmousedown={e=>e.preventDefault()} onclick={()=>{
          addNote(quote.split('\n').map(line=>'> '+line).join('\n')+'\n\n')
          window.getSelection()?.removeAllRanges()
          focusDraft()
        }}><Quote size={15}/>Quote selection</button>
      {/if}
      {#if storage.warning}<p class="info" role="alert">{storage.warning}</p>{/if}
      {#if warning}
        <div class="banner" role="alert"><span>{warning}</span><button class="icon" aria-label="Dismiss appearance warning" onclick={()=>warning=''}><X size={15}/></button></div>
      {/if}
      {#if active.alternate!==null}
        <div class="banner">Draft changed in another tab.
          <button onclick={()=>active.resolveDraft(true)}>Use other draft</button>
          <button onclick={()=>active.resolveDraft(false)}>Keep mine</button>
        </div>
      {/if}
      {#if active.error || models.error}
        <div class="banner error" role="alert">
          <span>{active.error || models.error}</span>
          {#if models.error || !active.loaded}<button onclick={retryConnection}>Reconnect</button>{/if}
          {#if active.error && active.loaded}<button class="icon" aria-label="Dismiss error" onclick={()=>active.error=''}><X size={16}/></button>{/if}
        </div>
      {/if}
      {#if active.agentMode && active.needsEditReview && !busy}
        <div class="banner edit-hint" role="alert">
          {#if models.status.agent?.reviewable?.includes('edit_file')}
            <span>To create or change files, enable <strong>Review file edits</strong> and resend. You’ll approve each change.</span>
            <button onclick={()=>show('workspace')}>Open workspace</button>
          {:else}
            <span>This server only supports read access for files. Restart with the updated backend to review edits.</span>
          {/if}
          {#if active.workspace}<button onclick={()=>session.submit(true)}>Send read-only</button>{/if}
        </div>
      {/if}
      {#if session.runningId && session.runningId!==active.id}
        <button class="background row" onclick={()=>select(session.runningId!)}>{session.current?.activity.pending?'Needs approval':'Reply running'} · Return to chat <ChevronRight size={16}/></button>
      {:else if pending && !reviewing}
        <div class="banner" role="status"><ShieldAlert size={17}/><span>Waiting for your decision</span><button onclick={openActivity}>Review action</button></div>
      {:else if elsewhere}
        <div class="banner">The server is generating a reply. This tab will reload it when ready.</div>
      {:else if session.waiting}
        <div class="banner">Finishing context preview… <button onclick={()=>session.cancelSend()}>Cancel send</button></div>
      {:else if !models.loading && models.pending && models.modelName}
        <div class="banner"><span>Load {models.selectedName} or reselect the active model to send.</span><button onclick={()=>show('model')}>Models</button></div>
      {:else if active.notice}
        <div class="banner">{active.notice}<button class="icon" aria-label="Dismiss notice" onclick={()=>active.notice=''}><X size={15}/></button></div>
      {/if}
      {#if active.queue.length}
        <div class="queue">
          {#each active.queue as prompt,i (prompt.request_id)}
            <div class="queued">
              {#if !busy && !i}<button class="icon" aria-label="Resume queue" title="Resume queue" disabled={!session.canSend} onclick={()=>session.resume(active)}><Play size={14} fill="currentColor"/></button>
              {:else}<ListPlus size={16}/>{/if}
              <b>{i===0&&!busy?'Paused':'Queued'}</b><span title={prompt.message}>{prompt.planning?'Plan · ':prompt.scope?'Workspace · ':''}{prompt.webQuery?'Search · ':''}{prompt.files?.length?prompt.files.length+' attached · ':''}{prompt.message}</span>
              {#if active.queue.length>1}
                <button class="icon" aria-label="Move up" disabled={!i||starting||prompt.submitted||active.queue[i-1]?.submitted} onclick={()=>move(i,-1)}><ArrowUp size={15}/></button>
                <button class="icon" aria-label="Move down" disabled={i===active.queue.length-1||starting||prompt.submitted||active.queue[i+1]?.submitted} onclick={()=>move(i,1)}><ArrowDown size={15}/></button>
              {/if}
              <button class="icon" aria-label="Edit queued prompt" disabled={starting||prompt.submitted} onclick={()=>{session.editing=prompt;show('queue');query=prompt.message}}><Pencil size={14}/></button>
              <button class="icon" aria-label="Remove queued prompt" disabled={starting||prompt.submitted} onclick={()=>{active.queue.splice(i,1);active.saveQueue()}}><X size={16}/></button>
            </div>
          {/each}
        </div>
      {/if}
      <div class="composer">
        {#if suggestions.length && !open}
          <div class="slash" role="group" aria-label="Slash commands">
            {#each suggestions as a,i}
              <button class="row" id={'slash-'+i} class:highlighted={i===highlighted} onclick={()=>run(a.id,true)}>
                <a.icon size={17}/><strong>/{a.id}</strong>{a.detail}
              </button>
            {/each}
          </div>
        {/if}
        {#if shortcuts.length}
          <div class="shortcuts">
            {#each shortcuts as a (a.id)}
              <button class="row" aria-label={'Shortcut · '+a.name} title={a.detail}
                disabled={'disabled' in a && a.disabled} onclick={()=>run(a.id)}><a.icon size={15}/>{a.name}</button>
            {/each}
          </div>
        {/if}
        {#if width<950 || active.workspace || active.planning || active.agentMode}
          <div class="access">
            {#if width<950}{@render modePicker()}{/if}
            {#if active.agentMode && !active.workspace}
              <button class="row" onclick={()=>show('workspace')}><FolderOpen size={15}/>Choose folder · Read only</button>
            {/if}
            {#if active.workspace}
              <button class="row" aria-label="Workspace access" title={active.workspace.path} onclick={()=>show('workspace')}>
                <FolderOpen size={15}/><strong>{folderName(active.workspace.path)}</strong>
                <span>{active.agentMode ? (active.workspace.allow_edits && active.workspace.allow_checks ? 'Review edits and checks' : active.workspace.allow_edits ? 'Review edits' : active.workspace.allow_checks ? 'Review checks' : 'Read only') : active.planning||!active.workspace.allow_changes?'Read only':'Ask before changes'}</span><ChevronDown size={14}/>
              </button>
            {/if}
            {#if active.planning}
              <button class="row" title="Exit plan" aria-label="Exit plan" onclick={()=>active.edit(active.draft,false)}><ListChecks size={16}/>Plan<X size={13}/></button>
            {/if}
          </div>
        {/if}
        {#if active.files.length || active.search!==null}
          <div class="fileChips">
            {#if active.search!==null}
              <div class="fileChip">
                <button class="row" title={active.search || 'Use the typed prompt'} onclick={()=>show('web')}><Globe size={14}/><span>Web search{active.search?' · '+active.search:''}</span></button>
                <button class="icon" aria-label="Turn off search" onclick={()=>active.setSearch(null)}><X size={14}/></button>
              </div>
            {/if}
            {#each active.files as file (file.id)}
              <div class="fileChip" class:missing={file.contents===undefined}>
                <button class="row" aria-label={'Preview '+file.name} title={file.name} onclick={()=>{previewFile=file;show('file')}}>
                  <FileText size={14}/><span>{file.contents===undefined?'Missing · ':''}{file.name}</span>
                </button>
                <button class="icon" aria-label={'Remove '+file.name} onclick={()=>active.removeFile(file.id)}><X size={14}/></button>
              </div>
            {/each}
          </div>
          {#if active.missing}<p class="info" role="alert">Reattach or remove missing files before sending.</p>{/if}
        {/if}
        <div class="draftEditor">
        <textarea aria-label="Message" placeholder={active.agentMode?'Ask about this project…':queued?'Queue a follow-up…':active.messages.length?'Ask a follow-up…':'Ask anything…'} rows="1" bind:this={composer} value={active.draft} oninput={e=>{
          active.edit(e.currentTarget.value)
          slash=active.draft.startsWith('/')
          highlighted=0
        }} onkeydown={sendKey}></textarea>
        <button class="icon" aria-label="Attach files" title="Attach text, code, PDF or Office files" onclick={()=>filePicker.click()}><Paperclip size={17}/></button>
        <button class="icon" aria-label="Expand editor" title="Expand editor" onclick={()=>show('expanded')}><Expand size={16}/></button>
        </div>
        <div class="controls">
          <button class="icon insert" aria-label="Add" title="Add files, search, prompts or tools" onclick={()=>show('add')}><Plus size={17}/></button>
          {#if width>=950}{@render modePicker()}{/if}
          <button class="row model" aria-label="Local models" title={models.status.model_path || 'Local models'} onclick={()=>show('model')}>
            <Cpu size={16}/><span>{modelLabel}</span><ChevronDown size={14}/>
          </button>
          <button class="icon" aria-label="Tune response" title="Response settings" onclick={()=>show('response')}><SlidersHorizontal size={17}/></button>
          <button class="row usage" aria-label="Context usage" title="Context usage" onclick={()=>show('context')}><i style:--used={Math.min(percent,100)+'%'}></i>{usage?percent+'%':'Context'}</button>
          {#if busy}
            <button class="icon stop" title="Stop" aria-label="Stop reply" disabled={session.stopping} onclick={()=>session.stop()}><Square size={14} fill="currentColor"/></button>
          {/if}
          <button class="icon send" title={queued?'Queue prompt':'Send'} aria-label={queued?'Queue prompt':'Send'} disabled={!canSubmit} onclick={()=>{session.submit();composer.focus()}}>
            {#if starting}<LoaderCircle class="spin" size={17}/>{:else if queued}<ListPlus size={19}/><span>Queue</span>{:else if prefs.theme==='github-copilot'}<Send size={17}/>{:else}<ArrowUp size={21}/>{/if}
          </button>
        </div>
      </div>
      <small class="foot">{session.preview?.trimmed_messages ? session.preview.trimmed_messages+' older messages will be omitted' : models.reload?'Model changes pending reload':ctrlEnter?'Ctrl / Cmd + Enter to send':'Enter to send · Shift + Enter for a new line'}</small>
    </div>
  </main>
  {#if reviewing}
    <button class="split" aria-label="Resize activity panel" title="Drag or use arrow keys to resize. Press Enter to reset."
      onpointerdown={e=>e.currentTarget.setPointerCapture(e.pointerId)} onpointermove={resizePanel}
      onkeydown={resizeKey} onclick={e=>{if (!e.detail || e.detail===2) split=.44}}></button>
    <aside class="inspector" style:width={panelWidth+'px'} aria-label="Workspace activity">{@render activityView(active)}</aside>
  {/if}
  <div class="sr-only" role="status">{session.stateText}</div>
  <div class="sr-only" role="status" aria-atomic="true">
    {#if suggestions[highlighted] && !open}
      {@const command=suggestions[highlighted]}
      {command.name}, {command.detail}. {highlighted+1} of {suggestions.length}
    {/if}
  </div>
  <div class="toast" role="status" class:visible={!!toast}>{toast}</div>
  <Dialog.Root {open} onOpenChange={v=>{if(!v)dismiss()}}>
    <Dialog.Overlay class="overlay"/>
    <Dialog.Content class={'sheet '+(librarySheet?'library':(['workspace','queue','model'].includes(sheet)?'sheet-':'')+sheet)} onCloseAutoFocus={e=>e.preventDefault()}>
      {#if sheet==='nav'}
        <Dialog.Title class="sr-only">Conversations</Dialog.Title>
        {@render navigation()}
      {:else if sheet==='model'}
        <ModelPicker {models} disabled={!!session.current || !!models.status.active_chat_id} close={dismiss} library={()=>show('downloads')}/>
      {:else if sheet==='downloads'}
        <Dialog.Title class="sr-only">Get models</Dialog.Title>
        <ModelLibrary {models} close={dismiss} pick={path=>{if (models.selected!==path) models.select(path);show('model')}}/>
      {:else if sheet==='chatLibrary'||sheet==='search'||sheet==='manage'}
        <Dialog.Title class="sr-only">Chat library</Dialog.Title>
        <ChatLibrary {session} initial={sheet==='chatLibrary'?'bookmarks':sheet} close={dismiss} openChat={select}
          {exportMarkdown} {prefs} applyPrefs={value=>{prefs=copyPrefs(value);saveAppearance()}}/>
      {:else if sheet==='prompts'}
        <Dialog.Title class="sr-only">Prompt library</Dialog.Title>
        <PromptLibrary values={active.options} draft={active.draft} canRun={!branchDisabled} close={dismiss}
          insert={text=>{active.edit(text);dismiss();focusDraft()}}
          applyProfile={value=>{active.setOptions(value);dismiss();notify('Profile applied')}}
          runSet={messages=>{active.scroll=transcript.scrollTop;dismiss();panel=null;void session.startSet(messages)}}/>
      {:else if sheet==='activity'}
        <Dialog.Title class="sr-only">Workspace activity</Dialog.Title>
        {@render activityView(active)}
      {:else if sheet==='raw-logs'}
        <Dialog.Title class="sr-only">Raw logs</Dialog.Title>
        <button class="icon close-logs" aria-label="Close" onclick={dismiss}><X size={20}/></button>
        <RawLogs logs={active.rawLogs} pending={!!pending} review={openActivity}/>
      {:else if sheet==='comparison'}
        <Dialog.Title class="sr-only">Answer comparison and alternatives</Dialog.Title>
        {#key active.id+':'+selectedAnswer+':'+mode}
          <Comparison chatId={active.id} messageId={selectedAnswer} {mode} {models} values={active.options}
            syntaxHighlighting={prefs.syntaxHighlighting}
            disabled={branchDisabled} {branch} close={dismiss} openChat={select}/>
        {/key}
      {:else}
        <div class="sheetTop">
          <Dialog.Title>{sheet==='consent' && !searchDetails.retry?'Confirm web search':titles[sheet]}</Dialog.Title>
          <button class="icon" aria-label="Close" onclick={dismiss}><X size={20}/></button>
        </div>
        {#if sheet==='settings'}
          <AppearancePanel bind:prefs {dark} cancel={dismiss} {apply}/>
        {:else if sheet==='commands'}
          <Commands {actions} chats={session.chats} {select} {run}/>
        {:else if sheet==='add'}
          <button class="row option" onclick={()=>{dismiss();filePicker.click()}}><Paperclip size={18}/> Attach files <ChevronRight size={15}/></button>
          <button class="row option" onclick={()=>show('web')}><Globe size={18}/> Web search <ChevronRight size={15}/></button>
          <button class="row option" onclick={()=>show('prompts')}><BookMarked size={18}/> Prompt library <ChevronRight size={15}/></button>
          <button class="row option" onclick={()=>show('workspace')}><FolderOpen size={18}/> Workspace <ChevronRight size={15}/></button>
          <button class="row option" onclick={()=>run('plan')}><ListChecks size={18}/> Plan <kbd>/plan</kbd></button>
          <button class="row option" onclick={()=>run('focus')}><Maximize size={18}/>{focus?'Exit focus':'Focus'}<kbd>/focus</kbd></button>
          <button class="row option" onclick={()=>show('commands')}><CommandIcon size={18}/> Commands <kbd>Ctrl K</kbd></button>
          <div class="menuDivider"></div>
          <button class="row option" onclick={()=>show('downloads')}><Download size={18}/> Get models <ChevronRight size={15}/></button>
          <button class="row option" onclick={()=>show('addons')}><Puzzle size={18}/> Add-ons <ChevronRight size={15}/></button>
        {:else if sheet==='addons'}
          <Addons {models} close={dismiss}/>
        {:else if sheet==='files'}
          <AttachFiles selection={files} addons={()=>{files=[];show('addons')}} close={dismiss} add={items=>{
            for (const item of items) active.attach(item)
            dismiss()
            focusDraft()
          }}/>
        {:else if sheet==='file' && previewFile}
          <p>{previewFile.name} · {previewFile.contents?.length.toLocaleString() || 0} characters</p>
          <pre class="previewText">{previewFile.contents ?? 'Reattach this file in the current tab or remove it before sending.'}</pre>
          <div class="actions">
            <button class="row" onclick={()=>{if (previewFile) active.removeFile(previewFile.id);dismiss()}}>Remove</button>
            <button class="row primary" onclick={dismiss}>Done</button>
          </div>
        {:else if sheet==='expanded'}
          <textarea id="live-input" aria-label="Expanded message" value={active.draft} oninput={e=>active.edit(e.currentTarget.value)}
            onkeydown={e=>{if (e.key==='Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing && !e.repeat) {e.preventDefault();sendExpanded()}}}></textarea>
          <p>{active.draft.length.toLocaleString()} characters · {active.files.length} attached{active.search!==null?' · Web search':''}{active.workspace?' · Workspace':''}{active.planning?' · Plan':''}</p>
          <div class="actions"><span>Ctrl / Cmd + Enter to {queued?'queue':'send'}</span>
            <button class="row" onclick={()=>{dismiss();focusDraft()}}>Done</button>
            <button class="row primary" disabled={!canSubmit} onclick={sendExpanded}>{queued?'Queue prompt':'Send'}</button>
          </div>
        {:else if sheet==='web'}
          <p>Search once with SearXNG. Leave the query blank to use your typed prompt. Attachments and history stay out of the search.</p>
          <label>Search query<textarea id="live-input" placeholder="Use typed prompt" rows="3" maxlength="500" bind:value={webQuery}></textarea></label>
          {#if models.settings.searxng_enabled && models.settings.searxng_url}
            <p>You’ll review the query before it goes to {models.settings.searxng_url}. Search engines may also receive it.</p>
          {:else}
            <p>Set up SearXNG in Add-ons before sending.</p>
          {/if}
          <div class="actions">
            <button class="row" onclick={()=>show('addons')}>Add-ons</button>
            {#if active.search!==null}<button class="row" onclick={()=>{active.setSearch(null);dismiss()}}>Turn off</button>{/if}
            <button class="row primary" onclick={()=>{active.setSearch(webQuery.trim());dismiss();focusDraft()}}>Use search</button>
          </div>
        {:else if sheet==='recovery'}
          <Recovery folder={active.workspace?.path ?? ''} task={active.last?.request?.message ?? ''}
            data={recovery} pending={recovering} error={recoveryError} allowEdits={!!active.workspace?.allow_edits}
            configure={()=>{configuringRecovery=true;active.agentMode=true;show('workspace')}}
            undo={checkpoint=>void reviewChanges(checkpoint)}
            resume={()=>{
              if (!recovery || !recovery.can_resume || recovering) return
              session.resumeAgent(active,recoveryRun,recovery.version)
              dismiss()
            }}/>
        {:else if sheet==='workspace'}
          <Workspace current={active.workspace} planning={active.planning} agent={active.agentMode} reviewable={models.status.agent?.reviewable ?? []} save={value=>{
            active.workspace=value
            active.needsEditReview=false
            if (configuringRecovery && value) {
              configuringRecovery=false
              void reviewChanges()
              return
            }
            dismiss()
            focusDraft()
          }}/>
        {:else if sheet==='authorize' && accessDetails}
          <p>{accessDetails.retry?'Retry this turn':'Send this queued prompt'} with access to <strong>{accessDetails.workspace.path}</strong>?</p>
          <blockquote>{accessDetails.message}</blockquote>
          <p>{accessDetails.planning?'Plan · ':''}{accessDetails.workspace.allow_changes?'Ask before changes. Each edit or check needs approval.':'Read only. The model can list, search and read files.'}</p>
          <div class="actions">
            <button class="row" onclick={dismiss}>Cancel</button>
            <button class="row primary" onclick={()=>{grantAccess?.(true);dismiss()}}>Send with access</button>
          </div>
        {:else if sheet==='answer'}
          <button class="row option" onclick={()=>{void session.bookmark(selectedAnswer);dismiss()}}>
            {#if savedAnswer}<BookmarkMinus size={17}/>Remove bookmark{:else}<Bookmark size={17}/>Bookmark{/if}
          </button>
          <button class="row option" disabled={!alternatives} onclick={()=>compare('compare')}><Columns2 size={17}/>Compare answers</button>
          {#if compareError}<p role="alert">{compareError}</p>
          {:else if !alternatives}<p class="info">{alternatives===0?'No matching alternatives yet. Run one to compare answers.':'Looking for saved alternatives…'}</p>{/if}
          <button class="row option" disabled={branchDisabled} onclick={()=>compare('alternative')}><GitBranch size={17}/>Run alternative</button>
          <button class="row option" disabled={branchDisabled} onclick={()=>compare('regenerate')}><RotateCcw size={17}/>Regenerate</button>
          <button class="row option" disabled={branchDisabled} onclick={()=>compare('edit')}><Pencil size={17}/>Edit prompt</button>
          {#if branchDisabled}<p class="info">Load a model and wait for it to be idle to create a branch.</p>{/if}
        {:else if sheet==='response'}
          <ResponseOptions {models} values={active.options} {ctrlEnter} cancel={dismiss}
            save={(value,shortcut)=>{active.setOptions(value);ctrlEnter=shortcut;write('ctrlEnter',shortcut);dismiss()}}/>
        {:else if sheet==='context'}
          {#if contextLimit}
            <p>{usage?'About '+usage.toLocaleString()+' of ':''}{contextLimit.toLocaleString()} tokens {usage?'used':'available to the loaded model'}</p>
            {#if usage}<progress aria-label="Context usage" max={contextLimit} value={usage}></progress>{/if}
            {#if session.preview}<p>Estimated for the current draft. {session.preview.trimmed_messages} older messages would be excluded.</p>
              {#if session.preview.tool_tokens}<p>Includes {session.preview.tool_tokens.toLocaleString()} tool tokens.</p>{/if}
              {#if active.search!==null}<p>Search results are added only after confirmation.</p>{/if}
              <details>
                <summary>Preview draft context</summary>
                {#each session.preview.messages as turn}
                  <strong>{turn.role}</strong>
                  <pre class="previewText">{turn.content}</pre>
                {/each}
              </details>
            {:else}<p>{usage?'Based on the last response. ':''}An estimate appears when you type a draft and the model is idle.</p>{/if}
            {#if session.previewError}<p>{session.previewError}</p>{/if}
          {:else}<p>Load a model to see context usage.</p>{/if}
        {:else if sheet==='queue'}
          <form onsubmit={e=>{e.preventDefault();editQueue()}}>
            <textarea id="live-input" rows="4" aria-label="Queued prompt" bind:value={query}></textarea>
            {#each session.editing?.files ?? [] as file}
              <details><summary>{file.name}</summary><pre class="previewText">{file.contents}</pre></details>
            {/each}
            {#if session.editing?.webQuery!==undefined}
              <label>Queued search query<textarea rows="2" maxlength="500" bind:value={webQuery}></textarea></label>
              <p class="info">Editing the prompt keeps this query. You’ll confirm it before it’s sent.</p>
            {/if}
            <button class="row option" disabled={(!query.trim() && !session.editing?.files?.length) || (session.editing?.webQuery!==undefined && !webQuery.trim())}>Save changes <Check size={17}/></button>
          </form>
        {:else if sheet==='consent'}
          {#if searchDetails.destination}
            <p>{searchDetails.retry?'Retrying will send this saved query':'Send this query'} to <bdi>{searchDetails.destination}</bdi>. SearXNG may forward it to other search engines.</p>
          {:else}
            <p>This prompt used web search. Configure SearXNG under Add → Add-ons to repeat it, or add the prompt to your draft without search.</p>
          {/if}
          <blockquote>{searchDetails.query}</blockquote>
          <div class="actions">
            <button class="row" onclick={dismiss}>Cancel</button>
            {#if searchDetails.retry}<button class="row" onclick={()=>{confirm?.('draft');dismiss()}}>Add to draft without search</button>{/if}
            {#if searchDetails.destination}<button class="row primary" onclick={()=>{confirm?.('search');dismiss()}}>{searchDetails.retry?'Search again':'Search and send'}</button>{/if}
          </div>
        {/if}
      {/if}
    </Dialog.Content>
  </Dialog.Root>
</div>
