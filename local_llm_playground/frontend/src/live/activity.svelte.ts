import { api, ApiError, problem } from './api'
import type { Message } from './chat.svelte'

export type ToolActivity = {
  id: string
  name: string
  status: string
  target?: string
  output?: string
  sources?: {url:string;title:string;snippet?:string}[]
  fingerprint?: string
  undo?: boolean
}

export type ActivityRow = ToolActivity & { run: string; approved?: boolean }
const endpoint = (chat: string, action: string, id: string) =>
  '/api/chats/' + encodeURIComponent(chat) + '/tool-' + action + '/' + encodeURIComponent(id)

function row(item: ToolActivity, run: string): ActivityRow {
  return {
    run, id: item.id, name: item.name, status: item.status, fingerprint: item.fingerprint,
    target: typeof item.target === 'string' ? item.target : undefined,
    output: typeof item.output === 'string' ? item.output : undefined,
    sources: item.name==='web_search' && Array.isArray(item.sources)
      ? item.sources.filter(s=>typeof s?.url==='string' && typeof s.title==='string') : undefined,
    undo: item.name === 'edit_file' && item.status === 'OK' && item.undo === true
  }
}

// One instance belongs to one Thread. Only a live, authorized run can open a decision.
export class ActivityState {
  items = $state<ActivityRow[]>([])
  selected = $state('')
  error = $state('')
  undoing = $state(false)
  folder = $state('')
  private chat = ''
  private run = ''
  private changes = false
  private agent?: {run:string; token:string; active:()=>boolean}
  private timer?: ReturnType<typeof setTimeout>
  private seen = new Set<string>()

  get isAgent() { return !!this.agent }

  get pending() {
    const last = this.items.at(-1)
    return last?.status === 'approval' && last.run === this.run ? last : null
  }

  history(messages: Message[]) {
    if (this.run) return
    const excerpts = new Map(this.items.filter(item => item.output && ['read_file','edit_file','run_check'].includes(item.name))
      .map(item => [JSON.stringify([item.run, item.id, item.target]), item.output]))
    this.items = messages.flatMap(message => (message.tool_activity ?? []).map(item => {
      const saved = row(item, message.id)
      if (message.mode === 'agent' && ['read_file','edit_file','run_check'].includes(saved.name))
        saved.output ||= excerpts.get(JSON.stringify([message.id, saved.id, saved.target]))
      if (['approval', 'running'].includes(saved.status)) saved.status = 'STALE'
      return saved
    }))
  }

  start(chatId: string, allowChanges = false, messageId:string = crypto.randomUUID(), folder='', agent?:{run:string; token:string; active:()=>boolean}) {
    this.end()
    this.chat = chatId
    this.run = messageId
    this.folder = folder
    this.changes = allowChanges
    this.agent = agent
    this.error = ''
    this.seen.clear()
  }

  event(item: ToolActivity) {
    if (!this.run) return
    const next = row(item, this.run)
    const current = this.items.find(i => i.run === this.run && i.id === item.id)
    if (item.status === 'approval' && this.seen.has(item.id)) return

    clearTimeout(this.timer)
    if (item.status === 'approval') {
      this.seen.add(item.id)
      if (!this.changes || !['edit_file', 'run_check'].includes(item.name) || !next.output || !next.target || (this.agent && !next.fingerprint)) {
        next.status = 'STALE'
      } else {
        this.timer = setTimeout(() => {
          const decision = this.pending
          if (decision?.id === next.id && decision.run === next.run) decision.status = 'TIMED_OUT'
        }, 120_000)
      }
    }
    if (current) Object.assign(current, next)
    else this.items.push(next)
  }

  end() {
    clearTimeout(this.timer)
    for (const item of this.items) {
      if (item.run === this.run && ['running', 'approval', 'SUBMITTING', 'APPROVED', 'DECLINING'].includes(item.status))
        item.status = 'STALE'
    }
    this.run = ''
    this.folder = ''
    this.changes = false
    this.agent = undefined
  }

  async decide(item: ActivityRow | null, approved: boolean) {
    // A repeated click can arrive before the old review buttons unmount.
    if (!item || item !== this.pending || !this.changes || (this.agent && !this.agent.active())) return false
    clearTimeout(this.timer)
    item.status = 'SUBMITTING'
    this.error = ''
    try {
      if (this.agent) {
        const agent=this.agent
        await api('/api/chats/'+encodeURIComponent(this.chat)+'/agent/runs/'+encodeURIComponent(agent.run)+'/decisions', {control_token:agent.token,action_id:item.id,fingerprint:item.fingerprint,approved})
      } else await api(endpoint(this.chat, 'approval', item.id), { approved })
      // The result can arrive on the generation stream before this POST resolves.
      item.approved = approved
      if (item.status === 'SUBMITTING') item.status = approved ? 'APPROVED' : 'DECLINING'
      return true
    } catch (error) {
      if (item.status === 'SUBMITTING') {
        const stale = error instanceof ApiError && error.status === 409
        item.status = stale ? 'STALE' : 'UNKNOWN'
        this.error = stale ? error.message : 'Decision delivery is uncertain. Check the next activity or reopen the saved chat.'
      }
      return false
    }
  }

  async undo(chatId: string, item: ActivityRow) {
    if (this.run || this.undoing || !item.undo || !this.items.includes(item)) return false
    this.undoing = true
    this.error = ''
    try {
      const result = await api<{output:string}>(endpoint(chatId, 'undo', item.id), {})
      item.status = 'UNDONE'
      item.output = result.output
      item.undo = false
      return true
    } catch (error) {
      this.error = error instanceof ApiError ? problem(error) : 'Undo could not be confirmed. Reopen the chat to check the result.'
      if (!(error instanceof ApiError)) item.undo = false
      return false
    } finally {
      this.undoing = false
    }
  }
}

// Keep the original preview text intact, including hunk headers and whitespace.
export function diffLines(output: string) {
  let before = 0, after = 0, hunk = ''
  return output.split('\n').map(text => {
    const match = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(text)
    if (match) {
      before = Number(match[1])
      after = Number(match[2])
      hunk = text
    }
    const sign = text[0]
    const number = !hunk || !['+', '-', ' '].includes(sign) ? null : sign === '-' ? before : after
    if (number !== null) {
      if (sign !== '+') before++
      if (sign !== '-') after++
    }
    return { text, number, hunk, kind: sign === '-' ? 'original' : sign === '+' ? 'added' : 'unchanged' }
  })
}

export function groupActivity(rows: ActivityRow[]) {
  const groups: { reads: boolean; rows: ActivityRow[] }[] = []
  for (const item of rows) {
    const reads = item.status === 'OK' && ['list_files','read_file','search'].includes(item.name)
    const group = groups.at(-1)
    if (reads && group?.reads && group.rows[0].run === item.run) group.rows.push(item)
    else groups.push({ reads, rows: [item] })
  }
  return groups.reverse()
}
