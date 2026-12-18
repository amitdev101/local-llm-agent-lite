import type { Pending } from './local.svelte'

export type Workspace = { path:string; allow_changes:boolean }
export type AccessCheck = { workspace:Workspace; message:string; retry:boolean; planning:boolean }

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
