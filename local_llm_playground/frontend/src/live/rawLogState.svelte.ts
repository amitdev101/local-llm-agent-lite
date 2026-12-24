import type { AgentLogEntry } from './api'

type Run = {
  id:string
  started:number
  running:boolean
  entries:AgentLogEntry[]
  truncated:boolean
  size:number
}

// This state belongs to a single open thread. Keep it out of messages, drafts,
// request snapshots, bookmarks and all persistent storage.
export class RawLogState {
  runs = $state<Run[]>([])
  private selectedId = $state('')

  get selected() { return this.runs.find(run => run.id === this.selectedId) ?? this.runs[0] }
  select(id:string) { this.selectedId = id }

  start(id:string) {
    this.runs.unshift({id, started:Date.now(), running:true, entries:[], truncated:false, size:0})
    this.runs.splice(5)
    this.select(id)
  }

  append(id:string, {step, time, kind, text}:AgentLogEntry) {
    const run = this.runs[0]
    if (!run?.running || run.id !== id) return
    const last = run.entries.at(-1)
    if ((kind==='output' || kind==='reasoning') && last?.step===step && last.kind===kind && last.text.length+text.length<=32768)
      last.text += text
    else run.entries.push({step,time,kind,text})
    run.size += text.length
    while (run.size > 262144 || run.entries.length > 1000) {
      run.size -= run.entries.shift()!.text.length
      run.truncated = true
    }
  }

  finish(id:string, status:string, detail?:string) {
    const run=this.runs[0]
    if (!run?.running || run.id!==id) return
    const text = detail || (status==='complete' ? 'Answer saved.' :
      status==='interrupted' ? 'Run stopped.' : 'The stream closed before a final result was received.')
    this.append(id,{time:Date.now(), step:run.entries.at(-1)?.step ?? 0,
      kind:status==='complete'?'status':'warning', text})
    run.running=false
  }

  clear() {
    const run=this.selected
    if (!run) return
    if (run.running) {
      run.entries=[]
      run.truncated=false
      run.size=0
    } else {
      this.runs=this.runs.filter(item=>item.id!==run.id)
      this.select(this.runs[0]?.id ?? '')
    }
  }
}
