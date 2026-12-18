<script lang="ts">
  import { MessageSquare } from '@lucide/svelte'
  import type { Command } from './commands'

  let { actions, chats, run, select }: {
    actions:readonly Command[]
    chats:{id:string;title:string}[]
    run:(id:Command['id'])=>void
    select:(id:string)=>void
  }=$props()
  let search=$state('')
  let key=$derived(search.trim().toLowerCase())
  let results=$derived(actions.filter(a=>('/'+a.id+' '+a.name+' '+a.detail).toLowerCase().includes(key)))
  let matches=$derived(chats.filter(c=>c.title.toLowerCase().includes(key)))
  let list:HTMLDivElement
  let field:HTMLInputElement
  function keydown(e:KeyboardEvent) {
    if (e.isComposing) return
    const buttons = Array.from(list.querySelectorAll('button:enabled')) as HTMLButtonElement[]
    if (e.key==='Enter' && e.target===field) { e.preventDefault(); buttons[0]?.click() }
    if (e.key!=='ArrowDown' && e.key!=='ArrowUp') return
    e.preventDefault()
    const index=buttons.indexOf(e.target as HTMLButtonElement)
    const next=index+(e.key==='ArrowDown'?1:-1)
    if (index===-1 && e.key==='ArrowUp') buttons.at(-1)?.focus()
    else (buttons[next] || field).focus()
  }
</script>
<!-- svelte-ignore a11y_no_noninteractive_element_interactions (arrow keys navigate between the search field and native buttons) -->
<div role="group" aria-label="Commands and chats" onkeydown={keydown}>
  <input id="live-input" type="search" placeholder="Search commands and chats" aria-label="Search commands and chats" bind:this={field} bind:value={search}/>
  <div bind:this={list}>
    {#each results as a}
      <button class="row option" aria-label={a.name} disabled={'disabled' in a && a.disabled} onclick={()=>run(a.id)}>
        <a.icon size={18}/><span>{a.name}<small>{a.detail}</small></span><kbd>/{a.id}</kbd>
      </button>
    {/each}
    {#if matches.length}<h3>Chats</h3>{/if}
    {#each matches as chat}
      <button class="row option" onclick={()=>select(chat.id)}><MessageSquare size={16}/>{chat.title}</button>
    {/each}
    {#if !results.length && !matches.length}<p>No matching commands or chats.</p>{/if}
  </div>
</div>
<style>
  small {display:block;font-size:13px;color:var(--muted)}
  h3 {font-size:14px;color:var(--muted);margin:15px 10px 5px}
  .option {gap:14px}
  .option :global(svg){color:var(--accent)}
  .option kbd {flex:none}
</style>
