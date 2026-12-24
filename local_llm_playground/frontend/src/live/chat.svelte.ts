import { api, generate, agentGenerate, problem, type AgentReference } from './api'
import { ModelsState, type ResponseSettings } from './models.svelte'
import { forgetChat, options, read, readDraft, readQueue, write, type Pending } from './local.svelte'
import { compose, type Attachment } from './attachments'
import { ActivityState, type ToolActivity } from './activity.svelte'
import { RawLogState } from './rawLogState.svelte'
import { access, asksForFileEdit, scope, type Workspace, type AccessCheck } from './workspace'
import type { BranchChoice } from './compare'
import { restoreAgentDraft } from './agentOutcome'

type Summary = {id:string; title:string; visibility:string; pinned:boolean}
type SavedRequest = ResponseSettings & {request_id:string; message:string; web_query?:string}
export type Message = {
  type:'user'|'assistant'; id:string; content:string; status:string
  request?:SavedRequest; request_id?:string; error?:string; interruption_reason?:string
  metrics?:Record<string,unknown>|null
  tool_activity?:ToolActivity[]
  mode?:string; run_id?:string; references?:AgentReference[]
  bookmarked?:boolean
  recoverable?:boolean
}
export type RecoveryState = {
  edits:{path:string; created:boolean; undone:boolean; checkpoint_id:string}[]
  latest_checkpoint_id:string|null; can_resume:boolean; version:string
}
type Detail = Summary & {messages:Message[]; settings:Partial<ResponseSettings>}
type Preview = {prompt_tokens:number; context_size:number; trimmed_messages:number; tool_tokens:number;
  messages:{role:string;content:string}[]}
type Intent = 'send'|'retry'|'continue'|'queue'
export type SearchChoice = 'cancel'|'draft'|'search'
const path = (id:string) => '/api/chats/'+encodeURIComponent(id)
const requestId = (m:Message) => m.request_id || m.request?.request_id
const pageSize=40

export class Thread {
  id = $state('')
  title = $state('New chat')
  messages = $state<Message[]>([])
  draft = $state('')
  files = $state<Attachment[]>([])
  search = $state<string|null>(null)
  get missing() {return this.files.some(f=>f.contents===undefined)}
  get composed() {return this.missing?'':compose(this.draft,this.files)}
  planning = $state(false)
  agentMode = $state(false)
  needsEditReview = $state(false)
  workspace = $state.raw<Workspace|null>(null)
  activity = new ActivityState()
  rawLogs = new RawLogState()
  alternate = $state<string|null>(null)
  revision = 0
  options = $state<ResponseSettings>({} as ResponseSettings)
  customized = false
  queue = $state<Pending[]>([])
  error = $state('')
  notice = $state('')
  loaded = $state(false)
  loading = $state(false)
  version = 0
  scroll?: number
  firstVisible=$state(0)
  endVisible=$state<number|null>(null)
  private visited=false

  // Mount recent messages first. A deep link opens a local range without
  // rendering every turn between the result and the end of the chat.
  private startAt(index:number) {
    let start=Math.max(0,index)
    while (start>0 && this.messages[start]?.type==='assistant') start--
    this.firstVisible=start
  }
  showLatest() {
    this.endVisible=null
    this.startAt(this.messages.length-pageSize)
  }
  reveal(id:string) {
    const index=this.messages.findIndex(message=>message.id===id)
    if (index<0 || (index>=this.firstVisible && index<(this.endVisible ?? this.messages.length))) return
    this.startAt(index-pageSize/2)
    this.endVisible=this.firstVisible
    this.showNewer()
  }
  showEarlier() { this.startAt(this.firstVisible-pageSize) }
  showNewer() {
    if (this.endVisible===null) return
    let end=this.endVisible+pageSize
    while (this.messages[end]?.type==='assistant') end++
    this.endVisible=end>=this.messages.length?null:end
  }

  constructor(id:string, defaults:ResponseSettings) {
    this.id = id
    this.loaded = id === 'new'
    const draft = readDraft(id)
    this.draft = draft.text
    this.planning = draft.planning
    this.search = draft.search
    this.files = draft.files
    this.queue = readQueue(id)
    const stored = read('options.'+id)
    this.customized = !!stored && typeof stored === 'object'
    this.options = options({...defaults, ...(this.customized ? stored as ResponseSettings : {})})
  }

  saveDraft() {
    write('draft.'+this.id, this.files.length || this.search!==null
      ? {text:this.draft, planning:this.planning, search:this.search, files:this.files.map(({id,name})=>({id,name}))}
      : this.planning ? {plan:this.draft} : this.draft || null)
  }
  attach(file:Attachment) {
    // A restored draft in a different tab needs its files reselected.
    const index=this.files.findIndex(f=>f.name===file.name && f.contents===undefined)
    if (index>=0) this.files[index]=file
    else this.files.push(file)
    write('file.'+file.id,file.contents,true)
    this.edit(this.draft)
  }
  removeFile(id:string) {
    this.files=this.files.filter(f=>f.id!==id)
    write('file.'+id,null,true)
    this.edit(this.draft)
  }
  setSearch(value:string|null) {
    this.search=value
    this.edit(this.draft)
  }
  edit(value:string, planning=this.planning) {
    this.needsEditReview = false
    this.draft = value
    this.planning = planning
    this.revision++
    if (this.alternate === null) this.saveDraft()
  }
  syncDraft() {
    const other = readDraft(this.id)
    this.alternate = other.text === this.draft && other.planning===this.planning && other.search===this.search &&
      this.files.length===other.files.length && this.files.every((f,i)=>f.id===other.files[i].id) ? null : other.text
  }
  resolveDraft(useOther:boolean) {
    this.syncDraft()
    if (useOther && this.alternate !== null) {
      const other=readDraft(this.id)
      for (const file of this.files) if (!other.files.some(f=>f.id===file.id)) write('file.'+file.id,null,true)
      this.needsEditReview = false
      this.draft = other.text
      this.planning = other.planning
      this.files = other.files
      this.search = other.search
      this.revision++
    } else if (!useOther) this.saveDraft()
    this.alternate = null
  }
  clearDraft() {
    // Acceptance can race an edit in a second tab, before its storage event arrives.
    this.syncDraft()
    for (const file of this.files) write('file.'+file.id,null,true)
    this.files=[]
    this.search=null
    this.edit('',false)
    this.syncDraft()
  }
  setOptions(value:ResponseSettings) {
    this.options = options(value)
    this.customized = true
    write('options.'+this.id, this.options)
  }
  saveQueue() {
    write('queue.'+this.id, this.queue.length ? this.queue : null, true)
  }
  receive(chat:Detail, defaults:ResponseSettings) {
    if (chat.visibility !== 'active') {
      this.workspace=null
      throw new Error('This chat is archived or in Trash. Restore it in Chat library.')
    }
    this.title = chat.title
    this.messages = chat.messages
    if (!this.visited || this.firstVisible>=chat.messages.length) this.showLatest()
    this.visited=true
    this.activity.history(chat.messages)
    if (!this.customized) this.options = options({...defaults,...chat.settings})
    this.loaded = true
  }
  get last() { return this.messages.at(-1) }
}

export class Session {
  models = new ModelsState()
  chats = $state<Summary[]>([])
  indexError = $state('')
  active = $state(new Thread('new',this.models.settings))
  private threads = new Map<string,Thread>([['new',this.active]])
  current = $state<Thread|null>(null)
  starting = $state(false)
  stopping = $state(false)
  editing = $state<Pending|null>(null)
  preview = $state<Preview|null>(null)
  previewError = $state('')
  private agentControl?: {abort:AbortController; run?:string; token?:string; stopRequested:boolean}
  private previewTask?: Promise<void>
  private previewVersion = 0
  private timer?: ReturnType<typeof setTimeout>
  private cancelWait?: () => void
  private indexVersion = 0
  waiting = $state(false)
  ready = $state(false)
  stateText = $state('')
  onUpdate: (thread:Thread, force?:boolean)=>void = () => {}
  consent: (query:string,destination:string,retry:boolean)=>Promise<SearchChoice> = async () => 'cancel'
  authorize: (details:AccessCheck)=>Promise<boolean> = async () => false
  onCompare: (thread:Thread,messageId:string)=>void = () => {}
  onApproval: (thread:Thread)=>void = () => {}

  get runningId() { return this.current?.id || this.models.status.active_chat_id }
  get busy() { return this.current === this.active && (!this.starting || !!this.agentControl) }
  get canSend() {
    return this.ready && this.active.loaded && !this.active.loading && !this.active.activity.undoing && !this.starting &&
      !this.stopping && !this.models.loading && !this.models.pending && !this.models.offline &&
      (this.busy || (!this.runningId && this.models.ready))
  }

  async start() {
    const original = this.active
    const previous = location.hash.slice(1) || read('last')
    await Promise.all([this.reloadIndex(),this.models.start()])
    if (!original.customized) original.options = options(this.models.settings)
    if (this.active === original && original.revision === 0 && typeof previous === 'string' &&
        this.chats.some(c=>c.id === previous)) await this.select(previous)
    this.ready = true
  }
  async reloadIndex() {
    const v = ++this.indexVersion
    try {
      const rows = await api<Summary[]>('/api/chats')
      if (v !== this.indexVersion) return
      this.chats = rows.filter(c=>c.visibility==='active')
      const ids = new Set(this.chats.map(c=>c.id))
      for (const [id,t] of this.threads) {
        if (id!=='new' && !ids.has(id)) {
          t.workspace=null
          t.rawLogs.runs=[]
        }
      }
      this.indexError = ''
    } catch (e) { if (v === this.indexVersion) this.indexError = problem(e) }
  }
  private remember(t:Thread) {
    write('last', t.id)
    if (location.hash !== '#'+t.id) history.replaceState(null,'','#'+t.id)
  }
  draftChanged(id:string) {
    this.threads.get(id)?.syncDraft()
  }
  // Selecting a saved chat always refetches it. Keep local composition state
  // and scroll, but release inactive transcripts and invalidate late reads.
  private release(t:Thread) {
    if (t===this.active || t===this.current || t.id==='new') return
    t.version++
    t.loaded=t.loading=false
    t.messages=[]
    t.activity.history([])
  }
  async libraryChanged(id?:string, deleted=false) {
    await this.reloadIndex()
    if (id && deleted) {
      forgetChat(id)
      this.threads.delete(id)
    }
    const t=this.active
    if (t.id==='new' || t===this.current) return
    if ((deleted && t.id===id) || (!this.indexError && !this.chats.some(c=>c.id===t.id))) {
      t.workspace=null
      await this.select('new')
    } else if (!id || id===t.id) await this.fetchThread(t)
  }
  async bookmark(id:string) {
    const t=this.active
    const m=t.messages.find(m=>m.id===id)
    if (!m) return
    try {
      const saved=await api<{bookmarked:boolean}>(path(t.id)+'/bookmark/'+encodeURIComponent(id),{value:!m.bookmarked},'PATCH')
      const current=t.messages.find(m=>m.id===id)
      if (current) current.bookmarked=saved.bookmarked
    } catch(e) {t.error=problem(e)}
  }
  async select(id:string) {
    let t = this.threads.get(id)
    if (!t) {
      t = new Thread(id,this.models.settings)
      t.title = this.chats.find(c=>c.id===id)?.title || 'Conversation'
      this.threads.set(id,t)
    } else t.syncDraft()
    const previous=this.active
    this.active = t
    this.release(previous)
    this.remember(t)
    this.clearPreview()
    if (id==='new' && !t.customized) t.options=options(this.models.settings)
    if (t.id !== 'new' && t !== this.current) {
      await this.fetchThread(t)
      // A library result may be from a chat created or restored in another tab.
      if (t.loaded && !this.chats.some(c=>c.id===id)) await this.reloadIndex()
    }
  }
  async fetchThread(t:Thread) {
    if (t!==this.active && t!==this.current) return
    const version = ++t.version
    t.loading = true
    try {
      const data = await api<Detail>(path(t.id))
      if (t.version !== version) return
      t.receive(data,this.models.settings)
      t.error = ''
      // A reload may have interrupted the gap between submission and acknowledgement.
      // Reconcile the ID even when the captured model is no longer installed.
      const head = t.queue[0]
      if (head?.submitted && !this.current && !this.models.offline && !this.models.status.active_chat_id) {
        if (t.messages.some(m=>requestId(m)===head.request_id)) {
          t.queue.shift()
          t.notice='This prompt was already saved. Review the conversation before resuming.'
        } else head.submitted=false
        t.saveQueue()
      }
    } catch (e) {
      if (t.version === version) { t.error = problem(e); t.loaded = false }
    } finally { if (t.version === version) t.loading = false }
  }
  async pin() {
    const t = this.active
    const item = this.chats.find(c=>c.id===t.id)
    if (!item) return
    try {
      await api(path(t.id)+'/pin',{value:!item.pinned},'PATCH')
      await this.reloadIndex()
    } catch (e) { t.error = problem(e) }
  }
  clearPreview() {
    clearTimeout(this.timer)
    this.previewVersion++
    this.preview = null
    this.previewError = ''
  }
  schedulePreview(t:Thread, draft:string, settings:ResponseSettings, model:string, workspace:Workspace|null, planning:boolean) {
    this.clearPreview()
    if (!draft.trim() || !model) return
    const version = this.previewVersion
    this.timer = setTimeout(async () => {
      await this.previewTask
      if (version !== this.previewVersion || this.current) return
      this.previewTask = api<Preview>('/api/context-preview', {
        ...settings, message:draft, expected_model_path:model, chat_id:t.id==='new'?null:t.id,
        ...access(workspace,{scope:scope(workspace,planning),planning})
      }).then(result => {
        if (version === this.previewVersion) this.preview = result
      }).catch(e => {
        if (version === this.previewVersion) this.previewError = problem(e)
      }).finally(() => { this.previewTask = undefined })
    }, 420)
  }
  cancelSend() { this.cancelWait?.() }
  private async waitForPreview() {
    if (!this.previewTask) return true
    this.waiting = true
    try {
      return await Promise.race([
        this.previewTask.then(()=>true),
        new Promise<boolean>(resolve=>this.cancelWait=()=>resolve(false))
      ])
    } finally { this.waiting=false; this.cancelWait=undefined }
  }
  private pending(t:Thread,message:string): Pending {
    return {message,request_id:crypto.randomUUID(),expected_model_path:this.models.status.model_path,
      options:options(t.options)}
  }
  submit(readOnly=false) {
    const t = this.active
    const text = t.draft.trim()
    if (!this.canSend || (!text && !t.files.length) || t.missing) return
    if (t.agentMode) { void this.runAgent(t,text,readOnly); return }
    const item = this.pending(t,text)
    if (t.search!==null) {
      item.webQuery=t.search.trim() || text
      if (!item.webQuery || item.webQuery.length>500) {
        t.error='Enter a web search query of 1 to 500 characters, or turn off search.'
        return
      }
    }
    if (t.files.length) item.files=t.files.map(file=>({...file}))
    item.planning = t.planning
    item.scope = scope(t.workspace,t.planning)
    if (this.busy || t.queue.length) {
      t.queue.push(item)
      t.saveQueue()
      t.clearDraft()
      return
    }
    void this.dispatch(t,item,'send')
  }
  async reviewChanges(t:Thread, run:string, undo?:{version:string;checkpoint_id:string}) {
    const workspace=t.workspace, model=this.models.status
    if (!workspace || !model.agent?.model_instance_id || !this.models.ready)
      throw new Error('Load the original model and reconnect the workspace.')
    if (this.current || t.last?.run_id!==run) throw new Error('The conversation changed. Review the latest run.')
    const {grant}=await api<{grant:string}>(path(t.id)+'/agent/grants',{
      path:workspace.path, expected_model_path:model.model_path, model_instance_id:model.agent.model_instance_id,
      allow_edits:!!undo && workspace.allow_edits===true, allow_checks:false
    })
    if (t!==this.active || workspace!==t.workspace || run!==t.last?.run_id)
      throw new Error('The workspace changed. Review changes again.')
    const endpoint=path(t.id)+'/agent/runs/'+encodeURIComponent(run)+(undo?'/undo':'/recovery')
    const data=await api<RecoveryState>(endpoint,{grant,...undo})
    if (undo) await this.fetchThread(t)
    return data
  }
  resumeAgent(t:Thread, run:string, version:string) {
    const task=t.last?.request?.message
    if (!task || t!==this.active || run!==t.last?.run_id || !t.workspace?.allow_edits || !this.canSend) {
      t.error='Check the current model, task and workspace before resuming.'
      return
    }
    t.agentMode=true
    void this.runAgent(t,task,false,{resume_from:run,recovery_version:version})
  }
  private async runAgent(t:Thread, task:string, readOnly:boolean, resume?:{resume_from:string;recovery_version:string}) {
    if (this.current || this.runningId || t.queue.length) {
      t.error='Wait for the current reply and clear the queue before starting Agent.'
      return
    }
    if (t.files.length || t.search!==null) { t.error='Remove attachments and web search, or continue in Chat.'; return }
    if (!readOnly && !t.workspace?.allow_edits && asksForFileEdit(task)) {
      t.error=''
      t.needsEditReview=true
      return
    }
    if (!t.workspace) { t.error='Choose and check a folder before starting Agent.'; return }
    t.needsEditReview=false

    const workspace=t.workspace, revision=t.revision, item=this.pending(t,task)
    const instance=this.models.status.agent?.model_instance_id
    const control={abort:new AbortController(), stopRequested:false} as {abort:AbortController; run?:string; token?:string; stopRequested:boolean}
    this.agentControl=control
    this.current=t
    this.starting=true
    this.clearPreview()
    t.error=t.notice=''
    let submitted=false, clearedRevision:number|undefined, failure='', outcome=''
    let failedActivity:ToolActivity[] | undefined
    try {
      const status=await this.models.refresh()
      if (status.agent?.version!==1 || !instance || status.agent.model_instance_id!==instance ||
          status.active_chat_id || !this.models.ready || status.model_path!==item.expected_model_path)
        throw new Error('The loaded model changed or is unavailable. Review the model and try again.')
      if (control.stopRequested) return
      if (t.id==='new') await this.create(t,item)
      if (workspace!==t.workspace) throw new Error('Workspace changed. Review the folder and try again.')
      if (control.stopRequested) return

      const supported=(status.agent as {reviewable?:string[]}|undefined)?.reviewable ?? []
      const allow_edits=!readOnly && workspace.allow_edits === true && supported.includes('edit_file')
      const allow_checks=!readOnly && workspace.allow_checks === true && supported.includes('run_check')
      const response=await fetch(path(t.id)+'/agent/grants',{
        method:'POST', cache:'no-store', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({path:workspace.path,expected_model_path:status.model_path,model_instance_id:instance,...(allow_edits || allow_checks ? {allow_edits,allow_checks} : {})}),
        signal:control.abort.signal
      })
      if (!response.ok) {
        const detail=(await response.json().catch(()=>null))?.detail
        throw new Error(typeof detail==='string' ? detail : 'Could not obtain read-only workspace access.')
      }
      const {grant}=await response.json() as {grant:string}
      if (workspace!==t.workspace) throw new Error('Workspace changed. Review the folder and try again.')
      if (control.stopRequested) return
      submitted=true
      const rawLogs=status.agent.raw_logs===true
      await agentGenerate(t.id,{request_id:item.request_id,task,expected_model_path:status.model_path,model_instance_id:instance,grant,
        ...(rawLogs ? {raw_logs:true} : {}),...resume},control.abort.signal,event=>{
        if (event.type==='start') {
          control.run=event.run_id
          control.token=event.control_token
          if (rawLogs) t.rawLogs.start(event.run_id)
          t.activity.start(t.id,allow_edits || allow_checks,event.message_id,workspace.path,{run:event.run_id,token:event.control_token,active:()=>!control.stopRequested && this.agentControl===control})
          t.messages.push({id:item.request_id,type:'user',content:task,status:'complete',request_id:item.request_id,mode:'agent',run_id:event.run_id})
          t.messages.push({id:event.message_id,type:'assistant',content:'',status:'streaming',request_id:item.request_id,mode:'agent',run_id:event.run_id})
          if (t.revision===revision && (!resume || t.draft.trim()===task)) { t.clearDraft(); clearedRevision=t.revision }
          this.starting=false
          this.stateText='Agent started'
          this.onUpdate(t,true)
          if (control.stopRequested) void this.stopAgent(t,control).catch(e=>{failure=problem(e)})
        } else if (event.type==='agent_log') {
          t.rawLogs.append(event.run_id, event)
          return
        } else if (event.type==='agent_step') {
          this.stateText=`${event.phase} · Step ${event.step} of ${event.max_steps}`
        } else if (event.type==='tool_activity') {
          t.activity.event(event)
          if (event.status==='approval' && t.activity.pending) this.onApproval(t)
        } else if (event.type==='done') {
          outcome='complete'
          t.rawLogs.finish(event.run_id, outcome)
          const message=t.messages.find(m=>m.run_id===event.run_id && m.type==='assistant')
          if (message) { message.content=event.answer; message.references=event.references; message.metrics=event.metrics; message.status='complete' }
        } else if (event.type==='stopped' || event.type==='error') {
          outcome=event.type==='error'?'error':'interrupted'
          t.rawLogs.finish(event.run_id, outcome, event.type==='error'?event.message:undefined)
          const message=t.messages.find(m=>m.run_id===event.run_id && m.type==='assistant')
          if (message) {
            message.status=outcome
            message.tool_activity=t.activity.items.filter(i=>i.run===message.id).map(({run,...activity})=>activity)
            if (event.type==='error') message.error=event.message
            else message.interruption_reason='stopped'
          }
          if (event.type==='error') failure=event.message
        }
        this.onUpdate(t)
      },{allow_edits,allow_checks})
    } catch(e) {
      if (!control.stopRequested) failure=problem(e)
      if (submitted) {
        try {
          const result=await api<{status:'running'|'complete'|'interrupted'|'error';run_id:string;message_id:string}>(path(t.id)+'/agent/requests/'+encodeURIComponent(item.request_id))
          outcome=result.status
          t.notice=result.status==='running' ? 'The Agent run is still active. Reopen this chat to check its outcome.' :
            result.status==='complete' ? 'The Agent run completed. Reload the chat to see the saved answer.' :
            result.status==='interrupted' ? 'The Agent run was interrupted.' : 'The Agent run failed. Review the saved outcome.'
        } catch {
          t.notice='The Agent outcome could not be confirmed. Reopen the chat to check before sending again.'
        }
      }
    } finally {
      if (control.run) t.rawLogs.finish(control.run, outcome)
      t.activity.end()
      if (submitted) {
        await this.fetchThread(t)
        await this.reloadIndex()
        const saved=t.messages.find(m=>m.type==='assistant' && m.mode==='agent' && m.request_id===item.request_id)
        if (saved && t.loaded && saved.status!=='streaming') {
          if (failure && saved.status==='complete') t.notice='Recovered the saved Agent answer after the connection dropped.'
          failure=''
          outcome=saved.status
          if (saved.status==='error') failedActivity=saved.tool_activity
        }
      }
      if (failure) t.error=failure
      const unchanged=clearedRevision!==undefined && t.revision===clearedRevision && !t.draft
      if (restoreAgentDraft(failedActivity, unchanged, !!resume)) t.edit(task)
      await this.models.refresh().catch(()=>null)
      this.agentControl=undefined
      this.current=null
      this.starting=this.stopping=false
      this.release(t)
    }
  }
  private async stopAgent(t:Thread, control:{abort:AbortController;run?:string;token?:string;stopRequested:boolean}) {
    control.stopRequested=true
    if (!control.run || !control.token) { control.abort.abort(); return }
    await api(path(t.id)+'/agent/runs/'+encodeURIComponent(control.run)+'/stop',{control_token:control.token})
  }
  retry(t:Thread, withAccess=false) {
    const req = t.last?.request
    if (!req || t.last?.mode==='agent' || this.current || !this.canSend) return
    const planning = read('plan.'+t.id+'.'+req.request_id)===true
    const item:Pending = {...this.pending(t,req.message),request_id:req.request_id,planning}
    if (withAccess && t.workspace && !req.web_query) item.scope='read'
    void this.dispatch(t,item,'retry')
  }
  continueChat(t:Thread) {
    if (this.canSend && !this.current && t.last?.mode!=='agent' && t.last?.type === 'assistant' && t.last.status==='complete')
      void this.dispatch(t,this.pending(t,'Continue.'),'continue')
  }
  resume(t:Thread) {
    if (this.current || !t.queue.length || this.editing) return
    void this.dispatch(t,t.queue[0],'queue')
  }
  async startSet(messages:string[]) {
    if (!this.canSend || this.current || !this.models.ready || !messages.length ||
        messages.length>20 || messages.some(m=>!m.trim())) return
    const source=this.active
    const items=messages.map(message=>this.pending(source,message))
    this.current=source
    this.starting=true
    this.clearPreview()
    let target:Thread|undefined
    try {
      if (!await this.waitForPreview() || this.active!==source) return
      const status=await this.models.refresh()
      if (status.active_chat_id || !this.models.ready || items[0].expected_model_path!==status.model_path)
        throw new Error('Check the loaded model before starting a prompt set.')
      if (this.active!==source) return
      const chat=await api<Detail>('/api/chats',items[0].options)
      target=new Thread(chat.id,items[0].options)
      target.receive(chat,items[0].options)
      target.queue=items
      target.saveQueue()
      this.threads.set(chat.id,target)
      void this.reloadIndex()
      if (this.active!==source) return
      this.active=target
      this.remember(target)
      this.onUpdate(target,true)
    } catch (e) {
      source.error=problem(e)
      return
    } finally {
      this.current=null
      this.starting=false
      this.release(source)
      if (target) this.release(target)
    }
    this.resume(target)
  }
  async branch(choice:BranchChoice) {
    if (!this.canSend || this.current || !this.models.ready) return
    const source = this.active
    const model = this.models.status.model_path
    this.current=source
    this.starting=true
    this.clearPreview()
    let branch:Thread|undefined
    try {
      if (!await this.waitForPreview() || this.active!==source) return
      const status = await this.models.refresh()
      if (status.active_chat_id || !this.models.ready || model!==status.model_path)
        throw new Error('Check the loaded model before creating a branch.')
      const data = await api<Detail>(path(choice.chatId)+'/branch',{
        message_id:choice.messageId, message:choice.message,
        response_settings:choice.response_settings && options(choice.response_settings)
      })
      branch = new Thread(data.id,this.models.settings)
      branch.receive(data,this.models.settings)
      this.threads.set(data.id,branch)
      void this.reloadIndex()
      // An interrupted branch stays accessible as an unanswered prompt.
      if (this.active!==source) return
      this.active=branch
      this.remember(branch)
      this.onUpdate(branch,true)
    } catch(e) {
      source.error=problem(e)
      return
    } finally {
      this.current=null
      this.starting=false
      this.release(source)
      if (branch) this.release(branch)
    }
    const req = branch.last?.request
    if (!req || branch.last?.type!=='user') {
      branch.error='The branch has no prompt to resume.'
      return
    }
    await this.dispatch(branch,{message:req.message,request_id:req.request_id,
      expected_model_path:model,options:options(req)},'retry')
    const answer = branch.messages.at(-1)
    if (choice.compare && this.active===branch && answer?.type==='assistant' && answer.status==='complete'
        && requestId(answer)===req.request_id) this.onCompare(branch,answer.id)
  }
  private async create(t:Thread,item:Pending) {
    const chat = await api<Detail>('/api/chats',options(item.options))
    this.threads.delete('new')
    t.syncDraft()
    if (t.alternate===null) write('draft.new',null)
    t.alternate = null
    t.id = chat.id
    t.title = chat.title
    this.threads.set(t.id,t)
    t.saveDraft()
    if (t.customized) t.setOptions(t.options)
    write('options.new',null)
    if (this.active===t) this.remember(t)
    await this.reloadIndex()
  }
  private async dispatch(t:Thread,item:Pending,intent:Intent) {
    if (this.current || !t.loaded || t.loading) return
    const revision = t.revision
    const grant = t.workspace
    const lastId = t.last?.id
    const paused = intent !== 'queue' && t.queue.length > 0
    this.current=t
    this.starting=true
    t.error=t.notice=''
    this.clearPreview()
    let advance=false
    let submitted=false
    let failure=''
    let stream: Message|undefined
    let text=''
    let frame=0
    const flush = () => {
      frame=0
      if (stream) stream.content=text
      this.onUpdate(t)
    }
    try {
      if (!await this.waitForPreview()) return
      const status = await this.models.refresh()
      if (status.active_chat_id) throw new Error('Wait for the running reply to finish before sending.')
      if (t.id !== 'new') {
        const data=await api<Detail>(path(t.id))
        t.receive(data,this.models.settings)
      }

      const existing = t.messages.find(m=>m.type==='user' && requestId(m)===item.request_id)
      const completed = t.messages.some(m=>m.type==='assistant' && requestId(m)===item.request_id && m.status==='complete')
      if (completed) {
        if (intent==='queue') { t.queue.shift(); t.saveQueue(); advance=true }
        return
      }
      if (intent==='continue' && (lastId!==t.last?.id || t.last?.status!=='complete'))
        throw new Error('The conversation changed. Review the latest answer before continuing.')
      if (intent==='retry' && (!existing || !t.last || requestId(t.last)!==item.request_id))
        throw new Error('The conversation changed. Only the latest response can be retried.')
      if (intent==='queue' && existing) {
        t.queue.shift()
        t.saveQueue()
        t.notice='This prompt was saved. Review the last turn before retrying.'
        return
      }
      if (item.submitted) {
        item.submitted=false
        t.saveQueue()
      }
      if (item.expected_model_path!==status.model_path)
        throw new Error('Load '+item.expected_model_path.split(/[\\/]/).pop()+' to send this prompt.')
      if (!this.models.ready) throw new Error('Load the selected model and wait for it to be idle before sending.')
      const message=compose(item.message,item.files ?? [])
      const query=existing?.request?.web_query || item.webQuery
      let destination:string|undefined
      if (query) {
        await this.models.refreshSettings()
        destination=this.models.settings.searxng_enabled ? this.models.settings.searxng_url : undefined
        if (!destination && !existing)
          throw new Error('Configure SearXNG under Add → Add-ons before searching.')
        if (this.active!==t) return
        const choice = await this.consent(query,destination || '',!!existing)
        if (choice==='draft' && existing?.request) {
          t.setSearch(null)
          t.edit([t.draft,existing.request.message].filter(Boolean).join('\n\n'))
          t.notice='Prompt added to your draft. Review it before sending without search.'
        }
        if (!destination || choice!=='search' || this.active!==t) return
      }
      const tools = access(t.workspace,item)
      if (item.scope) {
        if (!tools.tool_access || grant!==t.workspace)
          throw new Error('Select a workspace in this chat before sending this prompt.')
        if (intent==='queue' || intent==='retry') {
          if (this.active!==t || !await this.authorize({workspace:tools.tool_access,message:item.message,
              retry:intent==='retry',planning:!!item.planning})) return
          if (this.active!==t || grant!==t.workspace) throw new Error('Workspace changed. Review access and try again.')
        }
      }
      if (query) {
        const settings=await api<{searxng_enabled:boolean;searxng_url:string}>('/api/addons')
        if (!settings.searxng_enabled || settings.searxng_url!==destination)
          throw new Error('The search destination changed. Review it and try again.')
      }
      if (item.scope && grant!==t.workspace) throw new Error('Workspace changed. Review access and try again.')
      if (t.id === 'new') await this.create(t,item)
      if (item.planning) write('plan.'+t.id+'.'+item.request_id,true)
      const request = {
        ...options(item.options), message, request_id:item.request_id, ...(query?{web_query:query}:{}),
        expected_model_path:item.expected_model_path
      }
      if (intent==='queue') { item.submitted=true; t.saveQueue() }
      submitted=true
      const result = await generate(t.id,{...request,...tools},event => {
        if (event.type==='start') {
          t.activity.start(t.id,tools.tool_access?.allow_changes===true,event.message_id,tools.tool_access?.path)
          if (!existing) t.messages.push({id:item.request_id,type:'user',content:message,status:'complete',request})
          if (intent==='send' && t.revision===revision) t.clearDraft()
          if (intent==='queue') {t.queue.shift(); t.saveQueue()}
          if (t.messages.length===1) t.title=item.message.slice(0,60)
          t.messages.push({id:event.message_id,type:'assistant',content:'',status:'streaming',request,
            metrics:{model:this.models.modelName}})
          stream=t.last
          this.starting=false
          this.stateText='Response started'
          this.onUpdate(t,true)
          void this.reloadIndex()
        } else if (event.type==='token') {
          text+=event.text
          if (!frame) frame=requestAnimationFrame(flush)
        } else if (event.type==='context_trimmed') t.notice=event.message
        else if (event.type==='tool_activity') {
          t.activity.event(event)
          if (event.status==='approval' && t.activity.pending) this.onApproval(t)
          this.onUpdate(t)
        }
      })
      if (result.type==='error') failure=result.message
      if (stream) {
        if (result.type==='error') {
          stream.status='error'
          stream.error=result.message
        } else {
          stream.metrics=result.metrics ?? stream.metrics
          stream.status=result.type==='done'?'complete':'interrupted'
          if (result.type==='stopped') stream.interruption_reason='stopped'
        }
      }
      advance=result.type==='done' && !paused && intent!=='retry'
      this.stateText=result.type==='done'?'Response complete':result.type==='error'?'Response failed':'Response stopped'
    } catch (e) {
      failure = problem(e)
      advance=false
    } finally {
      if (frame) cancelAnimationFrame(frame)
      if (stream) {
        t.activity.end()
        if (stream.status==='streaming') stream.status='interrupted'
        flush()
      }
      if (submitted) {
        const status = await this.models.refresh().catch(()=>null)
        await Promise.all([this.fetchThread(t),this.reloadIndex()])
        const saved=t.messages.find(m=>m.type==='assistant' && requestId(m)===item.request_id && m.status==='complete')
        advance = !!(advance && saved && t.loaded && status && !status.active_chat_id)
        if (intent==='queue' && !stream && t.loaded && status && !status.active_chat_id) {
          if (t.messages.some(m=>requestId(m)===item.request_id)) t.queue.shift()
          else item.submitted=false
          t.saveQueue()
        }
        if (intent==='send' && !stream && t.revision===revision &&
            t.messages.some(m=>requestId(m)===item.request_id)) t.clearDraft()
      }
      if (failure) t.error=failure
      advance=advance && !this.stopping
      this.current=null
      this.starting=this.stopping=false
      if (stream) this.onUpdate(t)
      if (advance && t.queue.length && !this.editing) this.resume(t)
      this.release(t)
    }
  }
  async stop() {
    const t=this.current
    if (!t || this.stopping) return
    if (this.agentControl) { if (this.active!==t) return; this.stopping=true; try { await this.stopAgent(t,this.agentControl) } catch(e) {t.error=problem(e);this.stopping=false} return }
    if (this.starting) return
    this.stopping=true
    try {
      const status=await this.models.refresh()
      if (this.current!==t || status.active_chat_id!==t.id) {
        if (this.current===t) this.stopping=false
        return
      }
      await api('/api/generation/stop',{})
    } catch (e) {
      if (t===this.current) { t.error=problem(e); this.stopping=false }
    }
  }
}
