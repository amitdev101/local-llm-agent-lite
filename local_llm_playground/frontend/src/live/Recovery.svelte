<script lang="ts">
  type Edit = {path:string; created:boolean; undone:boolean; checkpoint_id:string}
  type Recovery = {edits:Edit[]; latest_checkpoint_id:string|null; can_resume:boolean; version:string}
  let {folder, task, data, pending, error, allowEdits, undo, resume, configure}: {
    folder:string; task:string; data:Recovery|null; pending:boolean; error:string; allowEdits:boolean;
    undo:(checkpoint:string)=>void; resume:()=>void; configure:()=>void
  } = $props()
  let confirming = $state<string|null>(null)
  let eligible = $derived(data?.edits.find(e=>e.checkpoint_id===data?.latest_checkpoint_id && !e.undone))
</script>

<div class="recovery">
  <p><strong>Workspace</strong><br/><span class="path">{folder || 'No workspace selected'}</span></p>
  <p><strong>Task</strong><br/><span class="task">{task}</span></p>
  {#if error}<p role="alert">{error}</p>{/if}
  {#if pending}<p role="status">Loading recovery…</p>{/if}
  {#if !allowEdits || error}
    <p>Choose the original folder and enable <strong>Review file edits</strong> to undo or resume.</p>
    <button class="row" disabled={pending} onclick={configure}>Workspace settings</button>
  {/if}
  {#if data}
    <h3>Changes</h3>
    {#if data.edits.length}
      <ul>
        {#each data.edits as edit}
          <li><span class="path">{edit.path}</span> — {edit.undone ? 'Undone' : edit.created ? 'Created' : 'Edited'}</li>
        {/each}
      </ul>
    {:else}<p>No edits recorded.</p>{/if}
    {#if eligible && allowEdits}
      {#if confirming === eligible.checkpoint_id}
        <p>{eligible.created ? 'Delete the newly created file' : 'Restore the previous contents of'} <strong class="path">{eligible.path}</strong>?</p>
        <div class="actions">
          <button class="row" disabled={pending} onclick={()=>confirming=null}>Cancel</button>
          <button class="row primary" disabled={pending} onclick={()=>{const checkpoint=eligible!.checkpoint_id; confirming=null; undo(checkpoint)}}>Confirm undo</button>
        </div>
      {:else}
        <button class="row" disabled={pending} onclick={()=>confirming=eligible!.checkpoint_id}>Undo latest edit</button>
      {/if}
    {/if}
    {#if data.can_resume && allowEdits && !confirming}
      <p>Resume starts a new run using the original task. You’ll review each new action.</p>
      <button class="row primary" disabled={pending} onclick={resume}>Review and resume</button>
    {/if}
  {/if}
</div>

<style>
  .recovery { display:grid; gap:.75rem; }
  .recovery p, .recovery h3, .recovery ul { margin:0; }
  .recovery ul { padding-left:1.25rem; }
  .path, .task { overflow-wrap:anywhere; white-space:pre-wrap; }
  .actions { display:flex; flex-wrap:wrap; gap:.5rem; }
  button { justify-self:start; }
</style>
