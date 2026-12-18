import { Columns2, Cpu, FolderOpen, ListChecks, Maximize, Minimize, SlidersHorizontal, SquareTerminal } from '@lucide/svelte'

export function commands(focus:boolean, canCompare:boolean, hasActivity:boolean) {
  return [
    {id:'plan',name:'Plan',detail:'Draft a read-only plan',icon:ListChecks},
    {id:'workspace',name:'Workspace',detail:'Choose a local folder and its access',icon:FolderOpen},
    {id:'model',name:'Local models',detail:'Load or switch models',icon:Cpu},
    {id:'tune',name:'Tune response',detail:'Change instructions and sampling',icon:SlidersHorizontal},
    {id:'focus',name:focus?'Exit focus':'Focus',detail:focus?'Restore panels':'Hide both panels',icon:focus?Minimize:Maximize},
    {id:'activity',name:'Activity',detail:'Inspect workspace actions',icon:SquareTerminal,disabled:!hasActivity},
    {id:'compare',name:'Compare answers',detail:'View alternatives to the latest answer',icon:Columns2,disabled:!canCompare}
  ] as const
}

export type Command = ReturnType<typeof commands>[number]
