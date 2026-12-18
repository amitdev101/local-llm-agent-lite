<script lang="ts">
  import { tick, untrack } from 'svelte'
  import { ArrowLeft, ArrowUpRight, GitBranch, LoaderCircle, SlidersHorizontal, X } from '@lucide/svelte'
  import { problem } from './api'
  import { options } from './local.svelte'
  import type { ModelsState, ResponseSettings } from './models.svelte'
  import { splitThinking } from './answer'
  import Answer from './Answer.svelte'
  import {
    fields, getBranchSource, getCalls, getComparison, savedModel, setting,
    type BranchChoice, type Card, type ComparisonGroup
  } from './compare'

  const titles = {compare:'Compare answers', alternative:'Run alternative', edit:'Edit prompt', regenerate:'Regenerate'}
  let {chatId,messageId,models,values,mode,disabled,branch,close,openChat,syntaxHighlighting}:{
    syntaxHighlighting:boolean
    chatId:string; messageId:string; models:ModelsState; values:ResponseSettings
    mode:keyof typeof titles; disabled:boolean; branch:(choice:BranchChoice)=>void
    close:()=>void; openChat:(id:string)=>void
  } = $props()

  const id = $props.id()
  const calls = new Map<string,ReturnType<typeof getCalls>>()
  const labels = ['Original','Alternative']
  let group = $state.raw<ComparisonGroup>()
  let error = $state('')
  let revision = $state(0)
  let selected = $state(0)
  let tab = $state(0)
  let width = $state(window.innerWidth)
  let expanded = $state(false)
  let reviewing = $state(false)
  let heading:HTMLHeadingElement
  let feedback = $state('')
  let edited = $state('')
  let form = $state(untrack(()=>options(values)))
  let screen = $derived(reviewing?'alternative':mode)
  let original = $derived(group?.original)
  let other = $derived(group?.alternatives[selected])
  let changes = $derived(fields.filter(([key])=>original && other && original.request[key]!==other.request[key]))
  let blocked = $derived(original?.visibility!=='active'?'Restore the source chat to create a branch.':
    models.pending || !models.modelName?'Load the selected model before starting a branch.':
    !models.ready || disabled?'Wait for the active operation to finish.':'')

  $effect(()=>{
    const from=chatId, answer=messageId, action=mode
    revision
    let current=true
    error=''
    group=undefined
    reviewing=false
    tab=0
    calls.clear()
    const result = action==='edit'||action==='regenerate'
      ? getBranchSource(from,answer).then(original=>({original,alternatives:[] as Card[]}))
      : getComparison(from,answer)
    result.then(data=>{
      if (!current) return
      group=data
      edited=data.original.request.message
      selected=Math.max(0,data.alternatives.findIndex(c=>c.chat_id===from && c.message_id===answer))
    }).catch(e=>{ if (current) error=problem(e) })
    return ()=>{ current=false }
  })

  function activity(card:Card) {
    if (!calls.has(card.chat_id)) calls.set(card.chat_id,getCalls(card))
    return calls.get(card.chat_id)!
  }
  function metric(card:Card,key:string,unit='') {
    const value=card.metrics?.[key]
    return typeof value==='number'?value.toLocaleString()+unit:'Unknown'
  }
  async function copy(text:string) {
    try { await navigator.clipboard.writeText(text); feedback='Copied to clipboard' }
    catch { feedback='Clipboard unavailable. Select text to copy it.' }
  }
  async function review(value:boolean) {
    reviewing=value
    feedback=''
    await tick()
    heading.focus()
  }
  function switchTab(event:KeyboardEvent) {
    if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return
    event.preventDefault()
    tab=event.key==='Home'?0:event.key==='End'?1:1-tab
    document.getElementById(id+'-tab-'+tab)?.focus()
  }
  function submit(event:SubmitEvent) {
    event.preventDefault()
    if (!original || blocked || screen==='compare') return
    const source={chatId:original.chat_id,messageId:original.message_id}
    if (screen==='edit') {
      const message=edited.trim()
      if (message && message!==original.request.message.trim()) branch({...source,message})
    } else if (screen==='alternative') {
      branch({...source,response_settings:options(form),compare:true})
    } else branch({...source,compare:true})
  }
</script>

<svelte:window bind:innerWidth={width}/>

{#snippet prompt(message:string)}
  <details class="prompt">
    <summary><b>Prompt</b><span>{message}</span></summary>
    <p>{message}</p>
  </details>
{/snippet}

{#snippet settings(card:Card, compare:boolean)}
  <dl class="values">
    {#each fields as [key,label]}
      {@const changed=compare && changes.some(([field])=>field===key)}
      <div class:changed>
        <dt>{label}{#if changed}<span class="sr-only"> (changed)</span>{/if}</dt>
        <dd>{setting(card,key)}</dd>
      </div>
    {/each}
  </dl>
{/snippet}

{#snippet answer(card:Card, index:number)}
  {@const text=splitThinking(card.content).answer}
  <article class="answer-card" aria-label={labels[index]}>
    <div class="summary">
      <div class="kind">
        <strong>{labels[index]}</strong>
        {#if card.visibility==='active'}
          <button class="row" aria-label={'Open '+labels[index].toLowerCase()+' chat'} onclick={()=>openChat(card.chat_id)}>Open chat <ArrowUpRight size={14}/></button>
        {:else}<small>Archived</small>{/if}
      </div>
      <h3 title={savedModel(card)}>{savedModel(card).replace(/\.gguf$/i,'')}</h3>
      <dl class="stats">
        <div class:changed={changes.some(([key])=>key==='temperature')}><dt>Temperature</dt><dd>{setting(card,'temperature')}</dd></div>
        <div><dt>First token</dt><dd>{metric(card,'first_token_seconds',' s')}</dd></div>
        <div><dt>Total time</dt><dd>{metric(card,'total_seconds',' s')}</dd></div>
      </dl>
    </div>
    {#if expanded}
      <div class="history-details">
        {@render settings(card,true)}
        <p>Speed {metric(card,'tokens_per_second',' tokens/s')} · Response tokens {metric(card,'completion_tokens')}</p>
        {#if card.metrics?.token_counts_estimated}<p>Speed and token counts are estimates.</p>{/if}
        <p>Workspace access and folder · Unknown</p>
        {#await activity(card)}
          <p>Checking saved activity…</p>
        {:then events}
          {#each events as call}
            <p>{call.name} · {call.status}{call.target?' · '+call.target:''}</p>
          {:else}<p>No recorded tool calls.</p>{/each}
        {:catch}<p>Saved activity unavailable.</p>{/await}
      </div>
    {/if}
    <div class="body">
      {#if text.trim()}
        <Answer content={text} streaming={false} {copy} {syntaxHighlighting}/>
      {:else}<p>No answer text was saved outside reasoning.</p>{/if}
    </div>
  </article>
{/snippet}

<div class="comparison-view" class:compact={screen!=='compare'}>
  <div class="sheetTop">
    {#if reviewing}<button class="icon" aria-label="Back to comparison" onclick={()=>review(false)}><ArrowLeft size={18}/></button>{/if}
    <h2 tabindex="-1" bind:this={heading}>{titles[screen]}</h2>
    <button class="icon" aria-label="Close" onclick={close}><X size={20}/></button>
  </div>

  {#if error}
    <p role="alert">{error}</p>
    <button class="row" onclick={()=>revision++}>Retry</button>
  {:else if !group || !original}
    <p role="status" class="loading"><LoaderCircle class="spin" size={16}/> Loading saved answer…</p>
  {:else if screen==='compare'}
    {@render prompt(original.request.message)}
    <div class="toolbar">
      {#if group.alternatives.length>1}
        <select aria-label="Alternative answer" bind:value={selected} onchange={()=>{tab=1;feedback=''}}>
          {#each group.alternatives as card,i}
            <option value={i}>{i+1} · {savedModel(card)}</option>
          {/each}
        </select>
      {/if}
      {#if other}
        <button class="row" aria-expanded={expanded} onclick={()=>expanded=!expanded}>
          <SlidersHorizontal size={15}/> Settings and activity
          {#if changes.length}<span>{changes.length} changed</span>{/if}
        </button>
      {/if}
      <button class="row primary" disabled={!!blocked} onclick={()=>review(true)}><GitBranch size={15}/> Run alternative</button>
    </div>
    {#if blocked}<p class="hint">{blocked}</p>{/if}
    {#if other}
      {#if width<760}
        <div role="tablist" aria-label="Saved answers">
          {#each labels as name,i}
            <button role="tab" id={id+'-tab-'+i} aria-controls={id+'-panel-'+i} aria-selected={tab===i}
              tabindex={tab===i?0:-1} onkeydown={switchTab} onclick={()=>tab=i}>{name}</button>
          {/each}
        </div>
      {/if}
      <div class="pair">
        {#each [original,other] as card,i (card.chat_id)}
          {#if width<760}
            <div role="tabpanel" hidden={tab!==i} id={id+'-panel-'+i} aria-labelledby={id+'-tab-'+i}>
              {@render answer(card,i)}
            </div>
          {:else}
            {@render answer(card,i)}
          {/if}
        {/each}
      </div>
      <p role="status" class="feedback">{feedback}</p>
    {:else}
      <div class="unpaired">
        <GitBranch size={23}/>
        <h3>No matching alternative yet</h3>
        <p>Run an alternative to compare two completed answers to the same prompt. Edited prompts start a separate conversation.</p>
      </div>
    {/if}
  {:else}
    <form onsubmit={submit}>
      <div class="model-info"><GitBranch size={16}/> <strong>{models.modelName || 'No model loaded'}</strong></div>
      {#if screen==='edit'}
        <label>Edited prompt<textarea rows="5" required maxlength="100000" bind:value={edited}></textarea></label>
        <p>Editing starts a separate conversation outside this comparison.</p>
      {:else}
        {@render prompt(original.request.message)}
      {/if}
      {#if screen==='alternative'}
        <label>System instructions<textarea rows="2" placeholder="Optional" bind:value={form.system_prompt}></textarea></label>
        <div class="numbers">
          <label>Temperature<input type="number" min="0" max="2" step="any" required bind:value={form.temperature}/></label>
          <label>Top P<input type="number" min="0" max="1" step="any" required bind:value={form.top_p}/></label>
          <label>Top K<input type="number" min="0" max="1000" required bind:value={form.top_k}/></label>
          <label>Min P<input type="number" min="0" max="1" step="any" required bind:value={form.min_p}/></label>
          <label>Repeat penalty<input type="number" min="0" max="2" step="any" required bind:value={form.repeat_penalty}/></label>
          <label>Seed<input type="number" min="-1" required bind:value={form.seed}/></label>
        </div>
        {#if models.status.thinking_support==='supported'}
          <label class="toggle">
            {#if models.status.thinking_default}
              <input type="checkbox" checked={form.lfm_thinking!==false} onchange={e=>form.lfm_thinking=e.currentTarget.checked}/>
            {:else}
              <input type="checkbox" bind:checked={form.thinking}/>
            {/if}
            Thinking
          </label>
        {/if}
      {:else}
        <details>
          <summary>Saved response settings</summary>
          {@render settings(original,false)}
        </details>
      {/if}
      <p>The new chat starts with workspace tools and web search off. Branches share the same files, so any changes you later approve affect both chats.</p>
      {#if blocked}<p role="status">{blocked}</p>{/if}
      <div class="actions">
        <button class="row" type="button" onclick={()=>reviewing?review(false):close()}>Cancel</button>
        <button class="row primary" disabled={!!blocked || (screen==='edit' && (!edited.trim() || edited.trim()===original.request.message.trim()))}>
          {screen==='edit'?'Send edited prompt':titles[screen]}
        </button>
      </div>
    </form>
  {/if}
</div>

<style>
  .comparison-view {font-size:15px;overflow-wrap:anywhere}
  .compact {max-width:680px;margin:auto}
  .sheetTop {gap:8px}
  h2 {margin-right:auto;font-size:22px;font-weight:625;letter-spacing:-.5px}
  h2:focus {outline:none}
  h3 {font-size:18px;line-height:1.35;margin:6px 0 12px;font-weight:620;letter-spacing:-.2px}
  p,dt,.kind .row {color:var(--muted)}
  .loading,.toolbar,.model-info,.toggle,.kind {display:flex;align-items:center;gap:8px}
  .model-info {font-size:16px}
  .model-info :global(svg) {color:var(--accent);flex:none}
  summary {font-weight:600;cursor:pointer}
  .prompt {padding:12px 14px;border-radius:var(--radius);background:var(--side)}
  .prompt summary {white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .prompt span {margin-left:8px;font-weight:400;color:var(--muted)}
  .prompt[open] span {display:none}
  .prompt p {margin-top:6px;white-space:pre-wrap;color:var(--text);max-height:23dvh;overflow:auto}
  .toolbar {margin:14px 0;flex-wrap:wrap}
  select {max-width:min(320px,100%);background:var(--bg);color:var(--text);border:1px solid var(--line);padding:7px 9px;border-radius:8px;font:inherit}
  .toolbar .row {gap:7px;flex-wrap:wrap}
  .toolbar .primary {margin-left:auto}
  .toolbar span,.changed {color:var(--accent);font-weight:600}
  .hint {margin-bottom:10px}
  .pair {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 14px}
  .answer-card {display:grid;grid-row:span 3;grid-template-rows:subgrid;min-width:0;border:1px solid var(--line);border-radius:var(--radius)}
  .summary,.history-details,.body {min-width:0;padding:16px}
  .summary {padding-top:8px;border-bottom:1px solid var(--line)}
  .kind {justify-content:space-between;min-height:36px}
  .kind strong {color:var(--accent);font-weight:600}
  .kind .row {font-size:14px;gap:3px;margin-right:-7px}
  dl,dd {margin:0;font-variant-numeric:tabular-nums}
  .stats,.numbers {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
  .stats dt {font-size:14px}
  .stats dd {font-weight:560}
  .history-details {background:var(--side);font-size:14px}
  .history-details p {margin-top:6px}
  .values>div {display:grid;grid-template-columns:2fr 3fr;gap:10px;padding:3px 6px;border-radius:6px}
  .values dd {white-space:pre-wrap}
  .values .changed {background:var(--tint);border-left:2px solid var(--accent)}
  .changed dt {color:inherit}
  .unpaired {margin:48px auto;max-width:46ch;text-align:center}
  .unpaired :global(svg) {color:var(--accent)}
  form {display:grid;gap:14px;grid-template-columns:minmax(0,1fr)}
  form .values {margin-top:8px}
  form label {font-weight:560}
  form label :is(textarea,input) {margin:4px 0 0;font-weight:400}
  form label input[type=checkbox] {width:17px;margin:0;accent-color:var(--accent)}
  .feedback:not(:empty) {margin-top:8px}
  [role=tablist] {display:flex;padding:4px;margin-bottom:10px;background:var(--side);border-radius:10px}
  [role=tab] {flex:1;min-height:38px;border-radius:8px;font-weight:560}
  [aria-selected=true] {background:var(--surface);color:var(--accent);box-shadow:var(--shadow)}
  @media(max-width:759px) {
    .pair,.answer-card {display:block}
    .summary,.history-details,.body {padding:12px}
    .toolbar {gap:6px}
    .toolbar .row {width:100%;justify-content:center}
    .toolbar select {max-width:100%;width:100%}
    .numbers {grid-template-columns:repeat(2,minmax(0,1fr))}
    .stats {font-size:14px;gap:5px}
    .stats dt {font-size:13px}
  }
</style>
