<script lang="ts">
  import { ArrowDown, ArrowUp, Copy, Pencil, Plus, Trash2, X } from '@lucide/svelte'
  import { options } from './local.svelte'
  import type { ResponseSettings } from './models.svelte'
  import {
    builtins, fields, fill, integer, libraryKey, maxLength, maxSteps, sampling, validateLibrary,
    type Library, type Profile, type Prompt, type PromptSet
  } from './prompts'

  let {values, draft, canRun, close, insert, applyProfile, runSet}: {
    values:ResponseSettings
    draft:string
    canRun:boolean
    close:()=>void
    insert:(text:string)=>void
    applyProfile:(value:ResponseSettings)=>void
    runSet:(messages:string[])=>void
  } = $props()

  type Kind = keyof Library
  type Entry = Profile | Prompt | PromptSet
  const tabs = [
    ['prompts','Prompts','New prompt'], ['profiles','Profiles','Save current profile'], ['sets','Prompt sets','New set']
  ] as const
  const title = { prompts:'prompt', profiles:'profile', sets:'prompt set' }
  const placeholder = '{{topic}}'
  let snapshot:string|null
  let warning = $state('')
  function readLibrary():Library {
    try {
      snapshot = localStorage.getItem(libraryKey)
      if (snapshot!==null) return validateLibrary(JSON.parse(snapshot))
    } catch {
      warning='Could not read your saved library. Built-in items are available. Saving is disabled to protect your data.'
    }
    return {profiles:[],prompts:[],sets:[]}
  }
  let saved = $state(readLibrary())
  let kind = $state<Kind>('prompts')
  let selected = $state('')
  let items:Entry[] = $derived([...saved[kind], ...builtins[kind]])
  let current = $derived(items.find(item=>item.id===selected) ?? items[0])
  let custom = $derived(saved[kind].some(item=>item.id===current.id))
  let steps = $derived('prompts' in current ? current.prompts : 'content' in current ? [current.content] : [])
  let names = $derived(fields(steps))
  let inputs = $state<string[]>([])
  let preview = $derived(fill(steps,names,inputs))
  let editing = $state<Entry|null>(null)
  let deleting = $state(false)
  let error = $state('')

  function select(next:Kind, id='') {
    kind=next
    selected=id
    inputs=[]
    editing=null
    deleting=false
    error=''
  }

  function edit(item?:Entry) {
    error=''
    deleting=false
    const id = item && custom ? item.id : ''
    const name = item ? (custom ? item.name : item.name+' copy') : ''
    if (kind==='profiles') {
      editing={id,name,settings:options(item && 'settings' in item ? item.settings : values)}
    } else if (kind==='sets') {
      editing={id,name,prompts:item && 'prompts' in item ? [...item.prompts] : ['']}
    } else {
      editing={id,name,content:item && 'content' in item ? item.content : draft}
    }
  }

  function persist(item:Entry|null) {
    try {
      if (localStorage.getItem(libraryKey)!==snapshot) {
        error='Your library changed in another tab. Copy any edits, then reopen the library.'
        return
      }
      const id=item ? item.id || crypto.randomUUID() : current.id
      const rest:Entry[]=saved[kind].filter(entry=>entry.id!==id)
      if (item) rest.unshift({...item,id})
      const next=validateLibrary({...saved,[kind]:rest})
      const encoded=JSON.stringify(next)
      localStorage.setItem(libraryKey,encoded)
      snapshot=encoded
      saved=next
      select(kind,item ? id : '')
    } catch (reason) {
      error=reason instanceof Error && !(reason instanceof DOMException)
        ? reason.message : 'Could not save the library. Check browser storage or copy your edits.'
    }
  }

  function move(list:string[],from:number,to:number) {
    const [step]=list.splice(from,1)
    list.splice(to,0,step)
  }
</script>

<div class="sheetTop">
  <h2>{editing ? (editing.id ? 'Edit ' : 'New ') + title[kind] : 'Prompt library'}</h2>
  <button class="icon" aria-label="Close" onclick={close}><X size={19}/></button>
</div>

{#if warning}<p role="alert">{warning}</p>{/if}

{#if editing}
  <form onsubmit={event=>{event.preventDefault();persist(editing)}}>
    <label>Name<input required maxlength="80" bind:value={editing.name}/></label>
    {#if 'settings' in editing}
      {@const form=editing.settings}
      <label>System instructions<textarea rows="4" maxlength={maxLength} bind:value={form.system_prompt}></textarea></label>
      <div class="numbers">
        {#each sampling as [key,label,min,max]}
          <label>{label}<input type="number" {min} {max} step={integer(key) ? '1' : 'any'} required bind:value={form[key]}/></label>
        {/each}
      </div>
      <div class="switches">
        <label><input type="checkbox" bind:checked={form.thinking}/> Qwen thinking</label>
        <label>LFM thinking
          <select bind:value={form.lfm_thinking}>
            <option value={null}>Model default</option><option value={true}>On</option><option value={false}>Off</option>
          </select>
        </label>
      </div>
    {:else}
      <p>Add a field like <code>{placeholder}</code>. {kind==='sets' ? 'Use it in several steps and fill it once.' : 'Fill it each time you use the prompt.'}</p>
      {#if 'content' in editing}
        <label>Prompt text<textarea required rows="7" maxlength={maxLength} bind:value={editing.content}></textarea></label>
      {:else}
        {@const list=editing.prompts}
        {#each list as _, i}
          <div>
            <div class="step">
              <label for={'library-step-'+i}>Prompt {i+1}</label>
              <button type="button" class="icon" aria-label={'Move prompt '+(i+1)+' up'} disabled={i===0} onclick={()=>move(list,i,i-1)}><ArrowUp size={16}/></button>
              <button type="button" class="icon" aria-label={'Move prompt '+(i+1)+' down'} disabled={i===list.length-1} onclick={()=>move(list,i,i+1)}><ArrowDown size={16}/></button>
              <button type="button" class="icon" aria-label={'Remove prompt '+(i+1)} disabled={list.length===1} onclick={()=>list.splice(i,1)}><Trash2 size={16}/></button>
            </div>
            <textarea required id={'library-step-'+i} rows="3" maxlength={maxLength} bind:value={list[i]}></textarea>
          </div>
        {/each}
        <button type="button" class="row create" disabled={list.length>=maxSteps} onclick={()=>list.push('')}><Plus size={16}/> Add prompt</button>
      {/if}
    {/if}
    <p>Saved in this browser. Avoid storing secrets.</p>
    <div class="actions">
      <button type="button" class="row" onclick={()=>{editing=null;error=''}}>Cancel</button>
      <button class="row primary">Save {title[kind]}</button>
    </div>
  </form>
{:else}
  <div class="tabs">
    {#each tabs as [key,label]}
      <button aria-pressed={kind===key} onclick={()=>select(key)}>{label}</button>
    {/each}
  </div>
  <div class="library-layout">
    <div class="catalog">
      <button class="row create" disabled={!!warning} onclick={()=>edit()}>
        <Plus size={16}/> {tabs.find(tab=>tab[0]===kind)?.[2]}
      </button>
      <div class="choices">
        {#each items as entry (entry.id)}
          <button class="row" aria-pressed={current.id===entry.id} onclick={()=>select(kind,entry.id)}>{entry.name}</button>
        {/each}
      </div>
      <p>Custom items stay in this browser.</p>
    </div>
    <div class="details">
      <div class="heading">
        <h3>{current.name}</h3>
        {#if !warning && !deleting}
          <button class="row" onclick={()=>edit(current)}>
            {#if custom}<Pencil size={15}/> Edit{:else}<Copy size={15}/> Customize{/if}
          </button>
          {#if custom}<button class="icon" aria-label="Delete" onclick={()=>deleting=true}><Trash2 size={16}/></button>{/if}
        {/if}
      </div>
      {#if deleting}
        <p>Delete this {title[kind]} from your browser?</p>
        <div class="actions">
          <button class="row" onclick={()=>{deleting=false;error=''}}>Cancel</button>
          <button class="row primary" onclick={()=>persist(null)}>Delete {title[kind]}</button>
        </div>
      {:else if 'settings' in current}
        {@const profile=current.settings}
        {#if current.description}<p>{current.description}</p>{/if}
        <div class="preview">{profile.system_prompt || 'No system instructions'}</div>
        <dl class="numbers">
          {#each sampling as [key,label]}
            <div><dt>{label}</dt><dd>{profile[key]}</dd></div>
          {/each}
          <div><dt>Qwen thinking</dt><dd>{profile.thinking ? 'On' : 'Off'}</dd></div>
          <div><dt>LFM thinking</dt><dd>{profile.lfm_thinking===null ? 'Model default' : profile.lfm_thinking ? 'On' : 'Off'}</dd></div>
        </dl>
        <p>Applies to new prompts in this chat. Queued prompts and server defaults keep their settings.</p>
        <div class="actions"><button class="row primary" onclick={()=>applyProfile(options(profile))}>Apply profile</button></div>
      {:else}
        {#if names.length}
          <p>Fill in {names.length===1 ? 'the field' : 'all fields'} to continue.</p>
          {#each names as name,i}
            <label>{name}<textarea rows="2" maxlength={maxLength} bind:value={inputs[i]}></textarea></label>
          {/each}
        {/if}
        {#if preview.tooLong}
          <p role="alert">Shorten your answer to keep each prompt under 100,000 characters.</p>
        {:else}
          <div class="preview">
            {#each preview.messages as message, i}
              <div>{#if kind==='sets'}<strong>{i+1}</strong>{/if}<span>{message}</span></div>
            {/each}
          </div>
        {/if}
        {#if kind==='sets'}
          <p>Runs in order with the current response settings. Workspace tools and web search stay off.</p>
          {#if !canRun}<p>Load a model and wait for it to be ready to run this set.</p>{/if}
          <div class="actions"><button class="row primary" disabled={!canRun || !preview.ready} onclick={()=>runSet([...preview.messages])}>Run in new chat</button></div>
        {:else}
          <div class="actions">
            {#if draft}
              <button class="row" disabled={!preview.ready} onclick={()=>insert(preview.messages[0])}>Replace draft</button>
              <button class="row primary" disabled={!preview.ready} onclick={()=>insert(draft+'\n\n'+preview.messages[0])}>Add to draft</button>
            {:else}
              <button class="row primary" disabled={!preview.ready} onclick={()=>insert(preview.messages[0])}>Use prompt</button>
            {/if}
          </div>
        {/if}
      {/if}
    </div>
  </div>
{/if}
{#if error}<p role="alert">{error}</p>{/if}

<style>
  h2 {font-size:22px;letter-spacing:-.45px;font-weight:620}
  h3 {font-size:19px;line-height:1.25;font-weight:620;overflow-wrap:anywhere;flex:1}
  p,dt {font-size:14px;color:var(--muted)}
  [role=alert] {padding:10px 12px;background:var(--tint);border-radius:10px;margin-block:10px;color:var(--text)}
  .tabs {display:flex;padding:4px;gap:4px;background:var(--side);border-radius:11px;margin-bottom:18px}
  .tabs button {flex:1;min-height:38px;border-radius:8px;font-weight:560}
  .tabs [aria-pressed=true] {background:var(--surface);box-shadow:var(--shadow);color:var(--accent)}
  .library-layout {display:grid;grid-template-columns: minmax(190px,28%) minmax(0,1fr);gap:20px;font-size:15px}
  .catalog {border-right:1px solid var(--line);padding-right:16px;min-width:0}
  .create {border:1px solid var(--line);justify-content:center;font-weight:550;color:var(--accent)}
  .catalog .row {width:100%;text-align:left;overflow-wrap:anywhere}
  .catalog p {font-size:13px}
  .choices {overflow:auto;max-height:44dvh;margin-block:10px}
  .choices [aria-pressed=true] {background:var(--tint);color:var(--accent);font-weight:600}
  .heading,.step,.switches,.switches label {display:flex;align-items:center;gap:6px}
  .step label {margin-right:auto}
  .switches {gap:20px;flex-wrap:wrap}
  .heading .row {font-size:14px;color:var(--muted);gap:6px}
  .details,form {display:grid;align-content:start;grid-template-columns:minmax(0,1fr);gap:13px;font-size:15px}
  .details .actions {margin-top:2px}
  .preview {background:var(--side);padding:15px;border-radius:var(--radius);max-height:32dvh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}
  .preview div {display:flex;gap:14px}
  .preview strong {font-variant-numeric:tabular-nums;color:var(--accent)}
  .preview div+div {border-top:1px solid var(--line);padding-top:12px;margin-top:12px}
  dl,dd {margin:0;font-variant-numeric:tabular-nums}
  dd,label {font-weight:560;overflow-wrap:anywhere}
  .numbers {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px 14px}
  label :is(input,textarea),form textarea {font-weight:400;margin:4px 0 0}
  form label input[type=checkbox] {width:17px;height:17px;margin:0;accent-color:var(--accent)}
  select {font:inherit;color:var(--text);background:var(--bg);border:1px solid var(--line);padding:6px;border-radius:8px}
  textarea {resize:vertical;display:block}
  @media(max-width:670px) {
    .library-layout {grid-template-columns:minmax(0,1fr);gap:10px}
    .catalog {border-right:0;padding:0}
    .catalog p {display:none}
    .choices {display:flex;gap:4px;margin-bottom:0;padding-bottom:6px}
    .choices .row {width:auto;flex-shrink:0;max-width:85%}
    .tabs {font-size:14px;margin-bottom:12px}
    .tabs button {min-height:44px}
    .numbers {grid-template-columns:repeat(2,minmax(0,1fr))}
  }
</style>
