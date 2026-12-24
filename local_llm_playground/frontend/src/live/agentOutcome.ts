type Activity = {id:string; name:string; status:string; target?:string}

// Activity is historical evidence, not a claim about the current file contents.
export function savedEditTargets(items:Activity[] = []) {
  const actions = new Set<string>(), targets = new Set<string>()
  for (const item of items) {
    if (item.name !== 'edit_file' || item.status !== 'OK' || !item.id || !item.target || actions.has(item.id)) continue
    actions.add(item.id)
    targets.add(item.target)
  }
  return [...targets]
}

export function restoreAgentDraft(activity:Activity[] | undefined, unchanged:boolean, resumed:boolean) {
  // A missing history record or an interrupted execution cannot prove that a retry is safe.
  return unchanged && !resumed && activity !== undefined && activity.every(item =>
    !['edit_file','run_check'].includes(item.name) || ['REJECTED','DECLINED','UNAVAILABLE'].includes(item.status))
}
