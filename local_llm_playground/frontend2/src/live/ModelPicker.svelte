<script lang="ts">
  import { onDestroy } from 'svelte'
  import { Dialog } from 'bits-ui'
  import { CircleAlert, CircleCheck, Cpu, Download, LoaderCircle, RefreshCw, X } from '@lucide/svelte'
  import type { ModelsState } from './models.svelte'

  let { models, close, disabled, library }: {
    models: ModelsState
    library: () => void
    close: () => void
    disabled: boolean
  } = $props()

  const status = $derived(models.status)
  const locked = $derived(disabled || models.busy || !models.initialized)
  const active = $derived(status.loaded_settings)
  const details = $derived([
    active.context_size && active.context_size.toLocaleString() + ' context tokens',
    active.gpu_layers === -1 ? 'All GPU layers' :
      active.gpu_layers === 0 ? 'CPU only' : active.gpu_layers && active.gpu_layers + ' GPU layers',
    active.threads && active.threads + ' CPU threads'
  ].filter(Boolean).join(' · '))

  // The user can close the picker and open another dialog while a large model loads.
  let dismissed = false
  onDestroy(() => { dismissed = true })
  async function load(event: SubmitEvent) {
    event.preventDefault()
    if (!locked && (models.pending || models.reload) && await models.load() && !dismissed) close()
  }
</script>

<div class="sheetTop">
  <Dialog.Title>Local models</Dialog.Title>
  <button class="row" style="margin-left:auto" onclick={library}><Download size={16}/>Get models</button>
  <button class="icon" aria-label="Close" onclick={close}><X size={20}/></button>
</div>

<div class="runtime" role="status">
  {#if models.offline}
    <CircleAlert size={18}/> Model status unavailable
  {:else if models.loading || !models.initialized}
    <LoaderCircle size={18} class="spin"/>
    {models.unloading ? 'Unloading model…' : models.loading ? 'Loading model…' : 'Checking local models…'}
  {:else if models.modelName}
    <CircleCheck size={18}/>
    <div>
      <strong title={status.model_path}>Loaded · {models.modelName}</strong>
      {#if details}<p>{details}</p>{/if}
    </div>
  {:else}
    <Cpu size={18}/> {models.idle ? 'Model unloaded after inactivity.' : 'No model loaded'}
  {/if}
</div>

{#if models.error}
  <div class="problem" role="alert">
    <CircleAlert size={17}/><span>{models.error}</span>
    {#if models.canRetry}
      <button class="row" disabled={locked} onclick={() => models.retry()}>Retry</button>
    {/if}
  </div>
{/if}

<form onsubmit={load}>
  {#if models.list.length || models.modelName}
    <div class="picker">
      <label>Model
        <select id="first-field" value={models.selected} disabled={locked}
          onchange={event => models.select(event.currentTarget.value)}>
          {#if models.modelName && !models.list.some(item => item.path === status.model_path)}
            <option value={status.model_path}>{models.modelName}</option>
          {/if}
          {#each models.list as item (item.path)}
            <option value={item.path}>{item.name} · {(item.size / 1073741824).toFixed(2)} GiB</option>
          {/each}
        </select>
      </label>
      <button type="button" class="icon" aria-label="Refresh models" title="Refresh models"
        disabled={locked} onclick={() => models.retry()}><RefreshCw size={17}/></button>
    </div>
    <div class="numbers">
      <label>Context size
        <input type="number" min="256" max="131072" required disabled={locked} bind:value={models.tuning.context_size}/>
      </label>
      <label>GPU layers
        <input type="number" min="-1" max="1000" required disabled={locked} bind:value={models.tuning.gpu_layers}/>
      </label>
      <label>CPU threads
        <input type="number" min="1" max="256" required disabled={locked} bind:value={models.tuning.threads}/>
      </label>
    </div>
    <p>Use 0 GPU layers for CPU only or −1 for all layers.</p>
    {#if models.reload}
      <p class="hint">Reload to apply your changes. The loaded settings stay in use until then.</p>
    {:else if models.pending && models.modelName && !models.loading}
      <p class="hint">Load the selected model or reselect the loaded one to send a message.</p>
    {/if}
  {:else if models.initialized && !models.error && !models.loading}
    <p>Place a GGUF file in the project’s <code>models</code> folder and refresh, or choose Get models.</p>
    <button class="row refresh" type="button" disabled={locked} onclick={() => models.retry()}>
      <RefreshCw size={16}/> Refresh models
    </button>
  {/if}

  <footer>
    {#if models.loading || status.can_unload || models.modelName}
      <button class="row" type="button" disabled={models.unloading || (!models.loading && (locked || models.offline))}
        onclick={() => models.unload()}>
        {models.unloading ? 'Unloading…' : models.loading ? 'Cancel load' : 'Unload'}
      </button>
    {/if}
    {#if !models.loading && models.selected}
      {#if models.pending || models.reload}
        <button class="primary" type="submit" disabled={locked || models.offline}>
          {models.pending ? 'Load' : 'Reload'}
        </button>
      {:else}
        <button class="primary" type="button" onclick={close}>Done</button>
      {/if}
    {/if}
  </footer>
</form>

<style>
  .runtime,.problem,.picker,footer{display:flex;align-items:center;gap:10px}
  .runtime,.problem{padding:12px;border-radius:var(--radius);background:var(--side);margin-bottom:16px;overflow-wrap:anywhere}
  .runtime :global(svg),.problem :global(svg){flex-shrink:0;color:var(--accent)}
  .runtime strong{font-weight:610}
  .problem{font-size:14px;background:var(--tint)}
  .problem .row{margin-left:auto;color:var(--accent);font-weight:600}
  .picker{margin-bottom:14px;align-items:end;gap:6px}
  .picker .icon{height:44px}
  label{display:block;flex:1;min-width:0;font-size:14px;font-weight:580}
  select,input[type=number]{display:block;min-width:0;max-width:100%;margin-top:5px;font:inherit;font-weight:450;font-size:16px;min-height:44px}
  select{background:var(--bg);border:1px solid var(--line);color:var(--text);width:100%;padding:8px 10px;border-radius:9px;text-overflow:ellipsis}
  .numbers{display:grid;grid-template-columns:1.2fr 1fr 1fr;gap:10px}
  .numbers input[type=number]{padding-inline:9px}
  p{font-size:14px;color:var(--muted)}
  p.hint{margin-top:10px;color:var(--accent)}
  .refresh{color:var(--accent);margin:12px 0 0 -10px}
  footer:not(:empty){margin-top:20px}
  footer button,.refresh{font-weight:570;min-height:40px}
  .primary{background:var(--accent);color:var(--on-accent);margin-left:auto;border-radius:9px;padding:8px 22px}
  .primary:hover:enabled{filter:brightness(1.1)}
  @media(max-width:390px){
    .numbers{grid-template-columns:1fr 1fr}
    .numbers label:first-child{grid-column:1/-1}
  }
  @media(pointer:coarse){footer button{min-height:44px}}
</style>
