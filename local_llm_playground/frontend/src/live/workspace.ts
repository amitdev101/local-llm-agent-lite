import type { Pending } from './local.svelte'

export type Workspace = { path:string; allow_changes:boolean; allow_edits?:boolean; allow_checks?:boolean }
export type AccessCheck = { workspace:Workspace; message:string; retry:boolean; planning:boolean }

// A hint for direct file commands only. This never changes a workspace grant.
export function asksForFileEdit(task:string) {
  const request = task.trim().split('\n',1)[0]
  if (/\b(?:summary|plan|list|overview|explanation|review) (?:of|for|about|to)\b/i.test(request)) return false
  return /^(?:(?:can|could|would) you\s+)?(?:please\s+)?(?:create|make|write|add|edit|update|modify|patch|replace|change)\b/i.test(request)
    && /(?:\bfiles?\b|[\w-]+\.[a-z][a-z0-9]{0,11}\b)/i.test(request)
}

// A queue item stores its ceiling only. It carries neither a path nor authorization.
export function scope(workspace:Workspace|null, planning:boolean): Pending['scope'] {
  return !workspace ? undefined : workspace.allow_changes && !planning ? 'ask' : 'read'
}

export function access(workspace:Workspace|null, item:Pick<Pending,'scope'|'planning'>) {
  if (!item.scope || !workspace) return {}
  const allow_changes = item.scope==='ask' && !item.planning && workspace.allow_changes
  return {tool_access:{path:workspace.path,allow_changes}}
}

export const folderName = (path:string) => path.split(/[\\/]/).pop() || path
export const planPrompt = 'Create a step-by-step plan with verification steps. Do not change any files.\n\n'
