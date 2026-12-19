<script lang="ts">
  import { untrack } from 'svelte'
  import { FolderCheck, Eye, ShieldCheck, LoaderCircle } from '@lucide/svelte'
  import { api, problem } from './api'
  import type { Workspace } from './workspace'

  let { current, planning, agent, save }: {
    current:Workspace|null
    planning:boolean
    agent:boolean
    save:(value:Workspace|null)=>void
  } = $props()
  let folder = $state(untrack(()=>current?.path || ''))
  let resolved = $state(untrack(()=>current?.path || ''))
  let change = $state(untrack(()=>!agent && !!current?.allow_changes))
  let checking = $state(false)
  let error = $state('')

  async function check() {
    if (checking || !folder.trim()) return
    error=''
    checking=true
    try {
      const result=await api<Workspace>('/api/workspace-tools/folder',{path:folder.trim(),allow_changes:false})
      resolved=folder=result.path
      change=false
    } catch(e) { error=problem(e) }
    finally { checking=false }
  }
</script>

<p>Choose one project folder for this chat. The local model can list, search and read its files without asking again. Reloading clears access.</p>
<form onsubmit={e=>{e.preventDefault();void check()}}>
  <label>Workspace folder
    <input type="text" placeholder="Enter a full folder path" required maxlength="4096"
      disabled={checking} autocomplete="off" spellcheck={false} value={folder}
      oninput={e=>{folder=e.currentTarget.value;resolved='';error='';change=false}}/>
  </label>
  {#if error}<p role="alert">{error}</p>{/if}
  {#if !resolved}
    <button class="row primary" disabled={checking || !folder.trim()}>
      {#if checking}<LoaderCircle class="spin" size={15}/> Checking…{:else}Check folder{/if}
    </button>
  {/if}
</form>
{#if resolved}
  <div class="location"><FolderCheck size={18}/><strong>{resolved}</strong></div>
  <fieldset>
    <legend class="sr-only">Access for this chat</legend>
    <label class:chosen={!change}>
      <Eye size={18}/>
      <span>Read only<small>Explore the code and ask questions.</small></span>
      <input type="radio" name="access" aria-label="Read only" value={false} bind:group={change}/>
    </label>
    {#if !agent}
    <label class:chosen={change}>
      <ShieldCheck size={18}/>
      <span>Ask before changes<small>Review each edit and check before it runs.</small></span>
      <input type="radio" name="access" aria-label="Ask before changes" value={true} bind:group={change}/>
    </label>
    {/if}
  </fieldset>
  {#if planning}<p>This plan stays read-only. The selected access will apply to later prompts.</p>{/if}
  {#if agent}<p>Agent can inspect files and cite lines. It cannot edit files or run checks.</p>{/if}
{/if}
<div class="actions">
  {#if current}<button class="row" onclick={()=>save(null)}>Disconnect</button>{/if}
  {#if resolved}<button class="row primary" onclick={()=>save({path:resolved,allow_changes:change})}>Use workspace</button>{/if}
</div>

<style>
  form,fieldset{display:grid;gap:8px;margin:15px 0 0;padding:0;border:0;min-width:0}
  form button{justify-self:end}
  label{font-weight:600}
  form input{margin-top:6px;font-weight:400}
  .location,fieldset label{display:flex;align-items:center;gap:12px;padding:12px;border-radius:12px}
  .location{color:var(--accent);font-size:14px;background:var(--tint);overflow-wrap:anywhere}
  strong{font-weight:540;min-width:0}
  .location :global(svg),fieldset :global(svg){flex:none}
  fieldset label{border:1px solid var(--line);cursor:pointer}
  .chosen{border-color:var(--accent);color:var(--accent)}
  small{display:block;color:var(--muted);font-weight:400;font-size:14px}
  fieldset label input[type=radio]{width:16px;height:16px;flex:none;margin:0 0 0 auto;accent-color:var(--accent)}
  .actions{margin-top:8px;position:sticky;bottom:-1px;padding-block:8px;background:var(--surface)}
  .actions:empty{display:none}
  .actions button:not(.primary){margin-right:auto}
  [role=alert]{color:var(--text);padding:6px 10px;border-left:3px solid #c36742}
</style>
