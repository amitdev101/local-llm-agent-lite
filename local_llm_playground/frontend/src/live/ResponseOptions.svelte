<script lang="ts">
  import { untrack, onDestroy } from 'svelte'
  import { api, problem } from './api'
  import type { ModelsState, ResponseSettings } from './models.svelte'
  import { options } from './local.svelte'

  let {models,values,ctrlEnter,cancel,save}: {
    models:ModelsState
    values:ResponseSettings
    ctrlEnter:boolean
    cancel:()=>void
    save:(values:ResponseSettings,shortcut:boolean)=>void
  } = $props()
  let form=$state(untrack(()=>options(values)))
  let shortcut=$state(untrack(()=>ctrlEnter))
  let asDefault=$state(false)
  let saving=$state(false)
  let error=$state('')
  let closed=false
  onDestroy(()=>{ closed=true })
  async function apply() {
    if (saving) return
    const value=options(form)
    if (asDefault) {
      saving=true
      try {
        await api('/api/settings',value,'PATCH')
        await models.refreshSettings()
      } catch(e) {error=problem(e);return}
      finally {saving=false}
    }
    if (!closed) save(value,shortcut)
  }
</script>

<form onsubmit={e=>{e.preventDefault();void apply()}}>
  <p>Applies to new prompts in this chat. Running and queued prompts keep their settings.</p>
  <label>System instructions
    <textarea rows="4" placeholder="Optional" bind:value={form.system_prompt}></textarea>
  </label>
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
  <div class="numbers">
    <label>Temperature<input type="number" min="0" max="2" step="any" required bind:value={form.temperature}/></label>
    <label>Top P<input type="number" min="0" max="1" step="any" required bind:value={form.top_p}/></label>
    <label>Top K<input type="number" min="0" max="1000" required bind:value={form.top_k}/></label>
    <label>Min P<input type="number" min="0" max="1" step="any" required bind:value={form.min_p}/></label>
    <label>Repeat penalty<input type="number" min="0" max="2" step="any" required bind:value={form.repeat_penalty}/></label>
    <label>Seed<input type="number" min="-1" required bind:value={form.seed}/></label>
  </div>
  <label class="toggle"><input type="checkbox" bind:checked={shortcut}/> Use Ctrl / Cmd + Enter to send in all chats</label>
  <label class="toggle"><input type="checkbox" bind:checked={asDefault}/> Save response settings as defaults for new chats</label>
  {#if error}<p role="alert">{error}</p>{/if}
  <div class="actions">
    <button type="button" class="row" onclick={()=>form=options(models.settings)}>Use defaults</button>
    <button type="button" class="row" onclick={cancel}>Cancel</button>
    <button class="row primary" disabled={saving}>{saving?'Saving…':'Apply'}</button>
  </div>
</form>
<style>
  form {display:grid;gap:14px;font-size:15px}
  p{color:var(--muted)}
  .numbers{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:5px 14px}
  label{font-weight:560}
  input,textarea{margin-top:5px;font-weight:400;accent-color:var(--accent)}
  input[type=checkbox]{margin:0;width:17px;height:17px}
  .toggle{display:flex;align-items:center;gap:9px}
  .actions button:first-child{margin-right:auto}
</style>
