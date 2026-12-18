<script lang="ts">
  import { onMount } from 'svelte'
  import { FileText, LoaderCircle, Paperclip } from '@lucide/svelte'
  import { extract, type Attachment, type PageRange } from './attachments'
  import { problem } from './api'

  let {selection,add,close,addons}:{
    selection:File[]
    add:(files:Attachment[])=>void
    close:()=>void
    addons:()=>void
  }=$props()
  let pending=$state.raw<File[]>([])
  let files=$state<Attachment[]>([])
  let error=$state('')
  let running=$state(false)
  let count=$state(0)
  let start=$state(1)
  let end=$state(1)
  let input=$state<HTMLInputElement>()
  let disposed=false
  onMount(()=>{
    if (selection.length) void load(selection)
    return ()=>{disposed=true}
  })
  async function load(list:File[],range?:PageRange) {
    running=true
    error=''
    pending=list
    try {
      while (pending.length && !disposed) {
        const file=pending[0]
        try {
          const item=await extract(file,range)
          if (disposed) return
          if ('page_count' in item) {
            count=item.page_count
            start=1
            end=Math.min(count,10)
            return
          }
          files.push(item)
        } catch(e) {
          error+=[error?'\n':'',file.name,' — ',problem(e)].join('')
          if (range) return
        }
        count=0
        range=undefined
        pending=pending.slice(1)
      }
      if (!disposed && !error && files.length) add(files)
    } finally {running=false}
  }
</script>

<p>Choose UTF-8 text or code up to 64 KiB each, or PDFs and Office files up to 10 MiB each. Documents are extracted on the playground server. Sending saves their text in chat history.</p>
{#if files.length}
  {#each files as file}<p class="file"><FileText size={16}/>{file.name}</p>{/each}
{/if}
{#if error}<p role="alert" class="problem">{error}</p>{/if}
{#if running}
  <p class="file" role="status"><LoaderCircle class="spin" size={16}/>Reading {pending[0]?.name}…</p>
{:else if count && pending[0]}
  <form onsubmit={e=>{e.preventDefault();void load(pending,{start,end})}}>
    <p><strong>{pending[0].name}</strong> has {count.toLocaleString()} pages. Choose up to 200 pages with 64 Ki characters of text.</p>
    <div class="pages">
      <label>First page<input type="number" required min="1" max={count} bind:value={start}/></label>
      <label>Last page<input type="number" required min={start} max={Math.min(count,start+199)} bind:value={end}/></label>
    </div>
    <div class="actions">
      <button type="button" class="row" onclick={close}>Cancel</button>
      <button class="row primary">Extract pages</button>
    </div>
  </form>
{:else}
  <input hidden type="file" multiple bind:this={input} onchange={e=>{
    void load(Array.from(e.currentTarget.files || []))
    e.currentTarget.value=''
  }}/>
  <div class="actions">
    {#if files.length}
      <button class="row" onclick={close}>Discard</button>
      <button class="row primary" onclick={()=>add(files)}>Attach readable files</button>
    {:else}
      <button class="row" onclick={addons}>Add-ons</button>
      <button class="row primary" onclick={()=>input?.click()}><Paperclip size={16}/>Choose files</button>
    {/if}
  </div>
{/if}
<style>
  p {font-size:15px;color:var(--muted);margin:0 0 16px}
  .pages {display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:12px 0}
  .file {display:flex;align-items:center;gap:6px;color:var(--text)}
  .problem {white-space:pre-line;color:var(--text);border-left:3px solid #c36742;padding-left:10px}
</style>
