<script lang="ts">
  import { onMount, untrack } from 'svelte'
  import { ArrowLeft, ArrowUpRight, ChevronRight, Cpu, Download, RefreshCw, X } from '@lucide/svelte'
  import { api, problem } from './api'
  import type { LocalModel, ModelsState, Settings } from './models.svelte'

  let { models, close, pick }: {
    models: ModelsState
    close: () => void
    pick: (path: string) => void
  } = $props()

  type Entry = { name: string; repo_id: string; description: string }
  type Machine = {
    available_ram: number; total_ram: number; free_disk: number
    cpu_starter: ModelsState['tuning']
  }
  type FileInfo = {
    filename: string; size: number; sha256: string | null; thinking_support: string
    save_name: string; path: string; installed: boolean
  }
  type Repository = { repo_id: string; revision: string; files: FileInfo[] }
  type Job = {
    id: string; repo_id: string; save_name: string; path?: string
    size: number; downloaded: number; message: string
    status: 'downloading' | 'verifying' | 'pausing' | 'cancelling' | 'paused' | 'error' | 'cancelled' | 'complete'
  }
  type History = { jobs: Job[]; destination: string }

  const tabs = ['Browse', 'Downloads', 'Hardware'] as const
  let tab = $state<typeof tabs[number]>('Browse')
  let catalog = $state.raw<Entry[]>([])
  let catalogError = $state('')
  let source = $state('')
  let repo = $state.raw<Repository>()
  let names = $state<string[]>([])
  let browsing = $state(false)
  let history = $state.raw<History>()
  let pollError = $state('')
  let confirming = $state('')
  let pending = $state(false)
  let error = $state('')
  let machine = $state.raw<Machine>()
  let checking = $state(false)
  let hardwareError = $state('')
  let minutes = $state(untrack(() => models.settings.idle_unload_minutes))
  let saved = $state(false)
  let disposed = false
  let timer: ReturnType<typeof setTimeout>
  let generation = 0

  const active = $derived(history?.jobs.find(job =>
    ['downloading', 'verifying', 'pausing', 'cancelling'].includes(job.status)))
  const selected = $derived(models.list.find(model => model.path === models.selected))
  const locked = $derived(models.busy || !models.initialized || pending)

  function bytes(value: number) {
    const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB']
    let i = 0
    while (value >= 1024 && i < units.length - 1) { value /= 1024; i++ }
    return value.toLocaleString(undefined, { maximumFractionDigits: 2 }) + ' ' + units[i]
  }

  function progress(job: Job) {
    return Math.floor(100 * job.downloaded / job.size) + '%'
  }

  function fit(size: number, installed = false) {
    if (!machine) return ''
    if (!installed && size + 1048576 > machine.free_disk) return 'Free up disk space or choose a smaller file.'
    if (size > machine.available_ram) return 'Larger than available RAM. Try a smaller quantization or GPU offload.'
    return ''
  }

  async function resources() {
    checking = true
    hardwareError = ''
    try {
      machine = await api<Machine>('/api/model-guidance')
    } catch (e) {
      hardwareError = problem(e)
    } finally { checking = false }
  }

  // Only read local history. Ignore polls that began before a more recent action.
  async function poll() {
    if (disposed) return
    clearTimeout(timer)
    const request = ++generation
    try {
      const next = await api<History>('/api/model-downloads')
      if (request !== generation || disposed) return
      history = next
      pollError = ''
    } catch (e) {
      if (request === generation) pollError = problem(e)
    } finally {
      if (request === generation && !disposed)
        timer = setTimeout(poll, active || tab === 'Downloads' ? 1000 : 5000)
    }
  }

  onMount(() => {
    void resources()
    void poll()
    api<{entries: Entry[]; error: string | null}>('/api/model-catalog')
      .then(data => { catalog = data.entries; catalogError = data.error ?? '' })
      .catch(e => { catalogError = problem(e) })
    return () => { disposed = true; clearTimeout(timer) }
  })

  function show(next: typeof tab) {
    tab = next
    error = ''
    confirming = ''
    if (tab === 'Downloads') void poll()
  }

  async function browse(value: string) {
    if (browsing || !value.trim()) return
    source = value.trim()
    browsing = true
    error = ''
    repo = undefined
    try {
      repo = await api<Repository>('/api/model-repository?repo_id=' + encodeURIComponent(source))
      names = repo.files.map(file => file.save_name)
    } catch (e) {
      error = problem(e)
    } finally { browsing = false }
  }

  async function transfer(path: string, body: object) {
    if (pending) return
    pending = true
    error = ''
    confirming = ''
    try {
      await api(path, body)
      tab = 'Downloads'
    } catch (e) {
      error = problem(e)
    } finally {
      await poll()
      pending = false
    }
  }

  function start(file: FileInfo, save_name: string) {
    if (!repo || active) return
    void transfer('/api/model-downloads', {
      repo_id: repo.repo_id, revision: repo.revision, filename: file.filename, save_name
    })
  }

  function control(job: Job, action: 'pause' | 'resume' | 'cancel') {
    void transfer('/api/model-downloads/' + encodeURIComponent(job.id), { action })
  }

  async function select(path?: string) {
    if (locked) return
    pending = true
    error = ''
    try {
      const list = await api<LocalModel[]>('/api/models')
      if (disposed) return
      models.list = list
      if (!path || !list.some(model => model.path === path))
        throw new Error('This file is no longer in the models folder.')
      if (!models.busy) pick(path)
    } catch (e) {
      error = problem(e)
    } finally { pending = false }
  }

  async function saveTimer() {
    if (pending) return
    pending = true
    error = ''
    try {
      const settings = await api<Settings>('/api/settings', { idle_unload_minutes: minutes }, 'PATCH')
      models.settings = { ...models.settings, idle_unload_minutes: settings.idle_unload_minutes }
      saved = true
    } catch (e) {
      error = problem(e)
    } finally { pending = false }
  }
</script>

<div class="sheetTop">
  <h2>Get models</h2>
  <button class="icon" aria-label="Close" onclick={close}><X size={20}/></button>
</div>

<div class="libraryBody">
  <div class="switcher" role="group" aria-label="Model library">
    {#each tabs as label}
      <button class="row" aria-pressed={tab === label} onclick={() => show(label)} disabled={pending}>
        {label}
        {#if label === 'Downloads' && active}<span aria-hidden="true">· {progress(active)}</span>{/if}
      </button>
    {/each}
  </div>

  {#if error}<p class="warning" role="alert">{error}</p>{/if}
  {#if tab === 'Browse'}
    <p>Browse files and Download contact Hugging Face. Choose a trusted public repository with single-file GGUF models.</p>
    <form class="inline" onsubmit={event => { event.preventDefault(); browse(source) }}>
      <input id="first-field" aria-label="Hugging Face repository" placeholder="owner/model-GGUF or Hugging Face URL"
        autocomplete="off" maxlength="300" required bind:value={source} disabled={browsing || pending}/>
      <button class="row primary" disabled={browsing || pending || !source.trim()}>{browsing ? 'Checking…' : 'Browse files'}</button>
    </form>
    {#if active}<p>Pause the current transfer in Downloads before starting another.</p>{/if}
    {#if repo}
      <div class="spread">
        <button class="row" onclick={() => { repo = undefined; error = '' }} disabled={pending}>
          <ArrowLeft size={16}/>Suggestions
        </button>
        <a href={'https://huggingface.co/' + repo.repo_id} target="_blank" rel="noopener noreferrer">
          {repo.repo_id}<ArrowUpRight size={15}/>
        </a>
      </div>
      <p role="status">{repo.files.length ? repo.files.length + ' files · Revision ' + repo.revision.slice(0, 10) : 'No complete single-file GGUF models found.'}</p>
      {#each repo.files as file, i (file.filename)}
        {@const existing = names[i] === file.save_name && (file.installed || history?.jobs.some(job =>
          job.status === 'complete' && job.path === file.path))}
        <section>
          <h3>{file.filename}</h3>
          <p>{bytes(file.size)} · {file.sha256 ? 'SHA-256 available' : 'No published SHA-256'}{file.thinking_support === 'supported' ? ' · Thinking supported' : ''}</p>
          {#if fit(file.size, existing)}<p class="warning">{fit(file.size, existing)}</p>{/if}
          <form class="inline" onsubmit={event => { event.preventDefault(); if (existing) select(file.path); else start(file, names[i]) }}>
            <label>Save as
              <input aria-label={'Save as ' + file.filename} required maxlength="206" disabled={pending} bind:value={names[i]}/>
            </label>
            {#if existing}
              <button class="row primary" disabled={locked}>Select model</button>
            {:else}
              <button class="row primary" disabled={pending || !!active || !names[i].trim()}><Download size={16}/>Download</button>
            {/if}
          </form>
          {#if existing}
            <p>This filename already exists. Choose a different name to keep both files.</p>
          {:else if names[i] !== file.save_name && file.thinking_support === 'supported'}
            <p>Renaming this file may prevent automatic Thinking detection.</p>
          {/if}
        </section>
      {/each}
    {:else if !browsing}
      <h3>Suggested models</h3>
      {#if catalogError}<p role="status">{catalogError}</p>{/if}
      <div class="suggestions">
        {#each catalog as entry}
          <button class="suggestion" disabled={pending} onclick={() => browse(entry.repo_id)}>
            <strong>{entry.name}</strong>
            <span>{entry.description}</span>
            <span class="link">Browse files <ChevronRight size={15}/></span>
          </button>
        {/each}
      </div>
    {/if}
    {#if machine}<p>{bytes(machine.available_ram)} RAM available · {bytes(machine.free_disk)} disk free</p>{/if}

  {:else if tab === 'Downloads'}
    <p>Downloads continue when you close this window. Resume and Retry reconnect to Hugging Face.</p>
    {#if pollError}<p class="warning" role="alert">{pollError}</p>{/if}
    {#if history}
      <p class="destination">{history.destination}</p>
      {#each history.jobs as job (job.id)}
        <section>
          <div class="spread">
            <h3>{job.save_name}</h3>
            <strong role="status">{job.status[0].toUpperCase() + job.status.slice(1)}</strong>
          </div>
          <p>{job.repo_id} · {bytes(job.downloaded)} of {bytes(job.size)} · {progress(job)}</p>
          {#if job.status !== 'cancelled'}
            <progress aria-label={job.save_name} max={job.size} value={job.downloaded}></progress>
          {/if}
          {#if job.message}<p>{job.message}</p>{/if}
          {#if job.status === 'complete'}
            <button class="row primary" disabled={locked} onclick={() => select(job.path)}>Select model</button>
          {:else if ['downloading', 'verifying', 'paused', 'error'].includes(job.status)}
            <div class="buttons">
              {#if confirming === job.id}
                <span>Delete the partial file?</span>
                <button class="row" disabled={pending} onclick={() => confirming = ''}>Keep</button>
                <button class="row outlined" disabled={pending} onclick={() => control(job, 'cancel')}>Delete partial file</button>
              {:else}
                {#if job.status === 'paused' || job.status === 'error'}
                  <button class="row outlined" disabled={pending || !!active} onclick={() => control(job, 'resume')}>
                    {job.status === 'error' ? 'Retry' : 'Resume'}
                  </button>
                {:else}
                  <button class="row outlined" disabled={pending} onclick={() => control(job, 'pause')}>Pause</button>
                {/if}
                <button class="row" disabled={pending} onclick={() => confirming = job.id}>Cancel</button>
              {/if}
            </div>
          {/if}
        </section>
      {:else}
        <h3>No downloads yet</h3>
        <button class="row outlined" onclick={() => show('Browse')}>Find a model</button>
      {/each}
    {/if}

  {:else}
    <div class="spread">
      <h3>Local resources</h3>
      <button class="icon" aria-label="Refresh hardware" disabled={checking} onclick={resources}><RefreshCw size={17}/></button>
    </div>
    {#if hardwareError}<p class="warning" role="alert">{hardwareError}</p>{/if}
    {#if machine}
      <div class="stats">
        <div><strong>{bytes(machine.available_ram)}</strong><p>RAM free of {bytes(machine.total_ram)}</p></div>
        <div><strong>{bytes(machine.free_disk)}</strong><p>Free disk space</p></div>
      </div>
      {#if selected}
        <p>{selected.name} · {bytes(selected.size)} {fit(selected.size, true)}</p>
      {/if}
      <p>Leave RAM for context and the operating system. Q4 usually needs less memory than Q8. Larger quantizations can preserve more detail.</p>
      <section>
        <h3>CPU starter</h3>
        <p>{machine.cpu_starter.context_size.toLocaleString()} context tokens · {machine.cpu_starter.threads} CPU threads · 0 GPU layers</p>
        <p>{models.selected ? 'Review these settings before loading ' + models.selectedName + '.' : 'Select a local model first.'}</p>
        <button class="row outlined" disabled={locked || !models.selected}
          onclick={() => { if (machine) { models.tuning = { ...machine.cpu_starter }; pick(models.selected) } }}>
          <Cpu size={17}/>Use CPU starter
        </button>
      </section>
    {/if}
    <section>
      <h3>Idle unload</h3>
      <p>Free memory after the model is idle. Set 0 to keep it loaded.</p>
      <form class="inline" onsubmit={event => { event.preventDefault(); saveTimer() }}>
        <label>Idle minutes
          <input type="number" min="0" max="1440" required disabled={locked} bind:value={minutes} oninput={() => saved = false}/>
        </label>
        <button class="row primary" disabled={locked}>Save timer</button>
      </form>
      {#if saved}<p role="status">Idle timer saved.</p>{/if}
    </section>
  {/if}
</div>

<style>
  h2 {font-size:22px;font-weight:620;letter-spacing:-.45px}
  .libraryBody {display:flex;flex-direction:column;align-items:stretch;gap:13px;overflow-wrap:anywhere}
  .libraryBody p,.suggestion span,.inline label {font-size:14px;color:var(--muted)}
  .libraryBody .warning {color:var(--text);border-inline-start:3px solid var(--accent);padding-left:9px}
  .switcher,.inline,.buttons,.spread,.link,a {display:flex;align-items:center;gap:8px}
  .spread,.buttons {flex-wrap:wrap}
  .spread {justify-content:space-between}
  .switcher {background:var(--side);border-radius:11px;gap:3px;padding:4px;align-self:flex-start;max-width:100%}
  .switcher button {font-size:15px;justify-content:center;gap:5px;min-width:0;color:var(--muted);padding-inline:12px}
  .switcher button[aria-pressed=true] {background:var(--surface);color:var(--text);box-shadow:var(--shadow);font-weight:600}
  h3,strong {font-size:16px;font-weight:620;margin:0}
  .inline {align-items:end;flex-wrap:wrap}
  .inline label,.inline>input {min-width:0;flex:1 1 180px}
  .libraryBody .inline input:not([type=range]) {margin:0;height:41px;font-size:16px;color:var(--text);min-width:0}
  .inline label input {display:block}
  .inline button {min-height:41px}
  .outlined,.suggestion,section,.stats {border:1px solid var(--line)}
  .suggestions,.stats {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,195px),1fr));gap:10px}
  .suggestion,section,.stats {padding:14px;border-radius:var(--radius)}
  .suggestion,section {display:flex;flex-direction:column;align-items:flex-start;gap:6px;min-width:0;text-align:left}
  section .spread,section .inline {width:100%}
  .suggestion:hover:enabled,.stats {background:var(--side)}
  .suggestion .link,a {gap:4px;color:var(--accent);font-weight:600}
  .suggestion .link {margin-top:auto;padding-top:9px}
  .stats strong {font-size:22px}
  .libraryBody progress {margin:3px 0;height:7px}
  .libraryBody .destination {font:13px/1.5 var(--mono)}
  @media (max-width:540px) {
    .switcher {width:100%}
    .switcher button {flex:auto;font-size:14px;padding-inline:3px}
    .switcher span {display:none}
    .inline button {flex-grow:1;justify-content:center}
    .stats {grid-template-columns:1fr 1fr}
    .stats strong {font-size:18px}
  }
</style>
