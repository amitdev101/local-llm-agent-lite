<script lang="ts">
  import { ArrowLeft, ChevronRight } from '@lucide/svelte'
  import { api, problem } from './api'

  let {active}:{active:string}=$props()
  type Counts = {prompt_tokens:number;completion_tokens:number}
  type Totals = Counts & {responses:number;estimated_responses:number}
  type Usage = {
    totals:Totals
    chats:(Totals & {id:string;title:string})[]
    records:(Counts & {time:string;status:string;estimated:boolean})[]
  }
  let selected=$state('')
  let usage=$state.raw<Usage>()
  let error=$state('')
  let reload=$state(0)
  // Restores and history backfills can append older attempts to the ledger.
  let rows=$derived(!usage ? [] : selected
    ? [...usage.records].reverse().sort((a,b)=>Date.parse(b.time)-Date.parse(a.time))
    : usage.chats)
  const total=(counts:Counts)=>counts.prompt_tokens+counts.completion_tokens
  let peak=$derived(rows.reduce((max,row)=>Math.max(max,total(row)),1))

  $effect(()=>{
    const id=selected
    reload
    let stale=false
    usage=undefined
    error=''
    api<Usage>('/api/usage'+(id?'?chat_id='+encodeURIComponent(id):''))
      .then(result=>{if (!stale) usage=result})
      .catch(e=>{if (!stale) error=problem(e)})
    return ()=>{stale=true}
  })
</script>

<div class="usage-heading">
  {#if selected}
    <button class="row" onclick={()=>selected=''}><ArrowLeft size={16}/>All chats</button>
    <strong>{usage?.chats[0]?.title || 'Chat usage'}</strong>
  {:else}
    <strong>Token usage</strong>
  {/if}
  {#if active!=='new' && selected!==active}
    <button class="row" onclick={()=>selected=active}>This chat<ChevronRight size={16}/></button>
  {/if}
</div>
{#if error}
  <p role="alert">{error}</p><button class="row" onclick={()=>reload++}>Retry</button>
{:else if usage}
  {@const totals=usage.totals}
  <div class="counts">
    {#each [['Total tokens',total(totals)],['Input',totals.prompt_tokens],['Output',totals.completion_tokens],['Responses',totals.responses]] as [label,value]}
      <div>{label}<b>{value.toLocaleString()}</b></div>
    {/each}
  </div>
  {#if rows.length}
    <p>{totals.estimated_responses.toLocaleString()} estimated. Input includes repeated context.
      {selected?'Attempts appear newest first.':'Totals include deleted chats. Select a chat to inspect its responses.'}</p>
    <!-- svelte-ignore a11y_no_noninteractive_tabindex (keyboard scrolling of the usage table) -->
    <div class="scroll" tabindex="0" role="region" aria-label="Token usage">
      <table aria-label={selected?'Tokens by response':'Tokens by chat'}>
        <thead><tr><th>{selected?'Attempt':'Chat'}</th><th>Input</th><th>Output</th><th>Total</th></tr></thead>
        <tbody>
          {#each rows as row}
            <tr>
              <th scope="row">
                {#if 'title' in row}
                  <button onclick={()=>selected=row.id}>{row.title}<ChevronRight size={14}/></button>
                {:else}
                  {new Date(row.time).toLocaleString()}<small>{row.status}{row.estimated?' · estimated':''}</small>
                {/if}
              </th>
              {#each [row.prompt_tokens,row.completion_tokens,total(row)] as n}
                <td style:--heat={Math.round(n/peak*28)+'%'}>{n.toLocaleString()}</td>
              {/each}
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {:else}
    <p>No token counts recorded yet.</p>
  {/if}
{:else}
  <p role="status">Loading usage…</p>
{/if}

<style>
  .usage-heading {display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin-block:8px}
  .usage-heading strong {flex:1;overflow-wrap:anywhere}
  .usage-heading button,th button {color:var(--accent);font-weight:550}
  .counts {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(125px,100%),1fr));gap:8px}
  .counts div {border-radius:10px;background:var(--side);color:var(--muted);font-size:14px;padding:10px 14px}
  b {display:block;color:var(--text);font-size:20px;overflow-wrap:anywhere}
  p,small {display:block;color:var(--muted);font-size:14px}
  p {margin:12px 0}
  .scroll {overflow:auto;max-height:42dvh;scroll-padding-top:3em}
  table,.counts {font-variant-numeric:tabular-nums}
  table {width:100%;text-align:right;font-size:15px}
  th,td {padding:7px;border-radius:5px}
  th {font-weight:550}
  th:first-child {text-align:left;overflow-wrap:anywhere}
  th button {display:flex;align-items:center;gap:5px;text-align:left;overflow-wrap:anywhere}
  th button:hover {text-decoration:underline}
  td {background:color-mix(in srgb,var(--accent) var(--heat),var(--surface))}
  thead th {position:sticky;top:0;color:var(--muted);background:var(--surface)}
  @media(max-width:520px){table{font-size:14px}th,td{padding:5px}}
</style>
