<script lang="ts">
  import { onMount, tick, untrack } from 'svelte'
  import { Check, ChevronDown, FolderCheck, Folder, History, Eye, ShieldCheck, LoaderCircle } from '@lucide/svelte'
  import { api, problem } from './api'
  import { read, write } from './local.svelte'
  import { folderName, type Workspace } from './workspace'

  let { current, planning, agent, reviewable, save }: {
    current:Workspace|null
    planning:boolean
    agent:boolean
    reviewable:('edit_file'|'run_check')[]
    save:(value:Workspace|null)=>void
  } = $props()
  const recentKey = 'recentWorkspaces'
  function historyPaths() {
    const stored = read(recentKey)
    return Array.isArray(stored) ? [...new Set(stored.filter((path): path is string =>
      typeof path === 'string' && !!path.trim() && path.length <= 4096 && !/[\u0000-\u001f]/.test(path)))].slice(0, 10) : []
  }
  let recent = $state(untrack(historyPaths))
  let folder = $state(untrack(()=>current?.path || recent[0] || ''))
  let resolved = $state('')
  let change = $state(untrack(()=>!!current?.allow_changes))
  let edits = $state(untrack(()=>!!current?.allow_edits))
  let checks = $state(untrack(()=>!!current?.allow_checks))
  let checking = $state(true)
  let error = $state('')
  let hint = $state('')
  let expanded = $state(false)
  let input: HTMLInputElement
  let picker: HTMLDivElement
  let revision = 0

  onMount(() => {
    void check(true)
    return () => { revision++ }
  })

  function edit(value:string) {
    revision++
    folder=value
    resolved=error=hint=''
    change=edits=checks=checking=expanded=false
  }

  async function check(preferred=false) {
    const path=folder.trim()
    if (!preferred && (!path || checking || resolved)) return
    const request=++revision
    expanded=false
    error=hint=''
    checking=true
    try {
      const result = preferred
        ? await api<{path:string;fallback:boolean}>('/api/workspace-tools/preferred',{path:path || null})
        : await api<Workspace>('/api/workspace-tools/folder',{path,allow_changes:false})
      if (request!==revision) return
      if (result.path!==current?.path) change=edits=checks=false
      if ('fallback' in result && result.fallback)
        hint=path ? 'That folder is unavailable. Selected workspaceLLM instead.' : 'workspaceLLM is ready for your first project.'
      // The default can arrive between focusing an empty field and the first
      // keystroke or paste. Keep the suggestion selected for replacement.
      const replacing=preferred && folder!==result.path && document.activeElement===input
      resolved=folder=result.path
      if (replacing) {
        await tick()
        if (request===revision && document.activeElement===input) input.select()
      }
    } catch(e) {
      if (request===revision) error=problem(e)
    } finally { if (request===revision) checking=false }
  }

  function choose(path:string) {
    edit(path)
    input.focus({preventScroll:true})
    void check(true)
  }

  function clearHistory() {
    write(recentKey,null)
    recent=[]
    expanded=false
    input.focus()
  }

  function connect() {
    if (!resolved || checking) return
    const paths=historyPaths().filter(path=>path!==resolved)
    write(recentKey,[resolved,...paths].slice(0,10))
    save({path:resolved,allow_changes:change,allow_edits:edits && reviewable.includes('edit_file'),
      allow_checks:checks && reviewable.includes('run_check')})
  }

  async function navigate(event:KeyboardEvent, index=-1) {
    if (event.key==='Escape' && expanded) {
      event.preventDefault()
      event.stopPropagation()
      expanded=false
      input.focus()
      return
    }
    if (!recent.length || !['ArrowDown','ArrowUp'].includes(event.key)) return
    event.preventDefault()
    expanded=true
    const next = event.key==='ArrowDown' ? (index+1)%recent.length : (index<=0 ? recent.length-1 : index-1)
    await tick()
    picker.querySelectorAll<HTMLButtonElement>('.recent-path')[next]?.focus()
  }
</script>

<p>The model can read files in the folder you connect. This browser remembers recent paths. Reloading clears access.</p>
<form onsubmit={e=>{e.preventDefault();void check()}}>
  <div class="picker" class:validated={!!resolved} bind:this={picker} onfocusout={e=>{
    if (!picker.contains(e.relatedTarget as Node | null)) expanded=false
  }}>
    <label for="workspace-folder">Workspace folder</label>
    <div class="field">
      <input id="workspace-folder" bind:this={input} type="text" placeholder="Enter a full folder path"
        required maxlength="4096" autocomplete="off" spellcheck={false} value={folder}
        class:hasHistory={recent.length>0} title={folder} oninput={e=>edit(e.currentTarget.value)}
        onclick={()=>expanded=recent.length>0} onkeydown={e=>navigate(e)}/>
      {#if recent.length}
        <button type="button" class="toggle" aria-label="Recent workspaces" title="Recent workspaces"
          aria-expanded={expanded} aria-controls={expanded?'workspace-recents':undefined}
          onclick={()=>expanded=!expanded} onkeydown={e=>navigate(e)}>
          <ChevronDown size={18}/>
        </button>
      {/if}
    </div>
    {#if expanded && recent.length}
      <div class="recents" id="workspace-recents" role="group" aria-label="Recent workspaces">
        <div class="heading"><History size={15}/>Recent workspaces
          <button type="button" aria-label="Clear workspace history" onclick={clearHistory}>Clear</button>
        </div>
        {#each recent as path,i (path)}
          <button type="button" class="recent-path" class:chosen={resolved===path} title={path}
            onclick={()=>choose(path)} onkeydown={e=>navigate(e,i)}>
            <Folder size={17}/>
            <span><strong>{folderName(path)}</strong><small dir="rtl"><bdi dir="ltr">{path}</bdi></small></span>
            {#if resolved===path}<Check size={16}/>{/if}
          </button>
        {/each}
      </div>
    {/if}
  </div>
  {#if hint}<small role="status">{hint}</small>{/if}
  {#if error}<p role="alert">{error}</p>{/if}
  {#if checking}
    <span class="row" role="status"><LoaderCircle class="spin" size={15}/> Checking folder…</span>
  {:else if !resolved}
    <button class="row primary" disabled={!folder.trim()}>Check folder</button>
  {/if}
</form>
{#if resolved}
  <div class="location"><FolderCheck size={18}/><strong>{resolved}</strong></div>
  {#if !agent}<fieldset>
    <legend class="sr-only">Access for this chat</legend>
    <label class:chosen={!change}>
      <Eye size={18}/>
      <span>Read only<small>Explore the code and ask questions.</small></span>
      <input type="radio" name="access" aria-label="Read only" value={false} bind:group={change}/>
    </label>
    <label class:chosen={change}>
      <ShieldCheck size={18}/>
      <span>Ask before changes<small>Review each edit and check before it runs.</small></span>
      <input type="radio" name="access" aria-label="Ask before changes" value={true} bind:group={change}/>
    </label>
  </fieldset>
  {:else}
    <p>Agent can inspect files and cite lines. Each enabled action requires your approval.</p>
    {#if reviewable.length}
      <fieldset>
        <legend>Agent actions available for review</legend>
        {#if reviewable.includes('edit_file')}
          <label class:chosen={edits}><span>Review file edits<small>Approve each proposed edit before it is applied.</small></span><input type="checkbox" bind:checked={edits}/></label>
        {/if}
        {#if reviewable.includes('run_check')}
          <label class:chosen={checks}><span>Review project checks<small>Approve each check before it runs. Project code may affect the host.</small></span><input type="checkbox" bind:checked={checks}/></label>
        {/if}
      </fieldset>
    {/if}
  {/if}
  {#if planning}<p>This plan stays read-only. The selected access will apply to later prompts.</p>{/if}
{/if}
<div class="actions">
  {#if current}<button class="row" onclick={()=>save(null)}>Disconnect</button>{/if}
  {#if resolved}<button class="row primary" onclick={connect}>Use workspace</button>{/if}
</div>

<style>
  form,fieldset{display:grid;gap:8px;margin:15px 0 0;padding:0;border:0;min-width:0}
  form button{justify-self:end}
  label{font-weight:600}
  .picker,.field{min-width:0;position:relative}
  .field{margin-top:6px}
  form input{font-weight:400;margin:0}
  .field input.hasHistory{padding-right:46px}
  .toggle{position:absolute;right:3px;top:50%;transform:translateY(-50%);width:38px;height:34px;display:grid;place-items:center;color:var(--muted);border-radius:8px}
  .toggle[aria-expanded=true] :global(svg){transform:rotate(180deg)}
  .recents{margin-top:6px;border:1px solid var(--line);border-radius:12px;padding:5px;max-height:min(241px,36dvh);overflow:auto;overscroll-behavior:contain;background:var(--surface)}
  .validated .recents{position:absolute;inset-inline:0;top:100%;z-index:2;box-shadow:0 8px 22px #0002}
  .heading,.recent-path{display:flex;align-items:center;gap:10px;padding:8px 10px}
  .heading{font-weight:600;font-size:13px;color:var(--muted)}
  .heading button{margin-left:auto;color:var(--accent);padding-inline:5px}
  .heading button:hover{text-decoration:underline}
  .recent-path{width:100%;border-radius:8px;text-align:left}
  .recent-path span{min-width:0;flex:1}
  .recent-path small,.recent-path strong{display:block;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
  .recent-path small{font-size:13px;text-align:left}
  .recent-path :global(svg){flex:none;color:var(--accent)}
  .toggle:hover,.recent-path:hover,.recent-path:focus-visible{background:var(--tint)}
  .location,fieldset label{display:flex;align-items:center;gap:12px;padding:12px;border-radius:12px}
  .location{color:var(--accent);font-size:14px;background:var(--tint);overflow-wrap:anywhere}
  strong{font-weight:540;min-width:0}
  .location :global(svg),fieldset :global(svg){flex:none}
  fieldset label{border:1px solid var(--line);cursor:pointer}
  .chosen{border-color:var(--accent);color:var(--accent)}
  small{display:block;color:var(--muted);font-weight:400;font-size:14px}
  fieldset label input[type=radio],fieldset label input[type=checkbox]{width:16px;height:16px;flex:none;margin:0 0 0 auto;accent-color:var(--accent)}
  .actions{margin-top:8px;position:sticky;bottom:-1px;padding-block:8px;background:var(--surface)}
  .actions:empty{display:none}
  .actions button:not(.primary){margin-right:auto}
  [role=alert]{color:var(--text);padding:6px 10px;border-left:3px solid #c36742}
</style>
