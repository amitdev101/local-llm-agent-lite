<script lang="ts">
  import { onMount } from 'svelte'
  import { LoaderCircle } from '@lucide/svelte'
  import { api, problem } from './api'
  import type { ModelsState } from './models.svelte'

  let { models, close }: { models: ModelsState; close: () => void } = $props()
  type Method = 'native' | 'docker'
  type Addons = {
    markitdown_enabled: boolean
    markitdown_available: boolean
    searxng_enabled: boolean
    searxng_url: string
    searxng_setup_method: Method
  }
  const states = { not_installed: 'Not installed', running: 'Running', stopped: 'Stopped', unknown: 'Unavailable' }
  type Local = { container: keyof typeof states; url: string; folder: string; message?: string; has_logs?: boolean }
  type Search = { search_count?: number; search_error?: string }
  const progress = { check: 'Checking status…', start: 'Starting SearXNG… This can take several minutes.',
    test: 'Testing local search…', stop: 'Stopping SearXNG…', logs: 'Reading logs…' }

  let draft = $state<Addons>()
  let method = $state<Method>('native')
  let local = $state<Local>()
  let logs = $state('')
  let localResult = $state('')
  let connection = $state('')
  let busy = $state('')
  let error = $state('')
  let disposed = false
  let url = $derived(draft?.searxng_url.trim() || '')
  let running = $derived(local?.container === 'running')

  onMount(() => {
    void load()
    return () => { disposed = true }
  })

  async function run(message: string, task: () => Promise<void>) {
    if (busy) return
    busy = message
    error = ''
    try { await task() }
    catch (e) { error = problem(e) }
    finally { busy = '' }
  }

  function load() {
    return run('Checking add-ons…', async () => {
      const settings = await api<Addons>('/api/addons')
      if (draft) draft.markitdown_available = settings.markitdown_available
      else {
        draft = settings
        method = settings.searxng_setup_method === 'native' ? 'native' : 'docker'
      }
    })
  }

  function save() {
    return run('Saving add-ons…', async () => {
      if (!draft) return
      const { markitdown_enabled, searxng_enabled } = draft
      draft = await api<Addons>('/api/addons', { markitdown_enabled, searxng_enabled, searxng_url: url }, 'PATCH')
      try { await models.refreshSettings() }
      catch (e) { throw new Error('Add-ons saved. Could not refresh chat settings. ' + problem(e)) }
      if (!disposed) close()
    })
  }

  function searchResult(result: Search) {
    if (result.search_error) throw new Error(result.search_error)
    return result.search_count ? 'Connected. Search returned results.' : 'Connected, but the search returned no results.'
  }

  function testConnection() {
    return run('Testing connection…', async () => {
      connection = ''
      connection = searchResult(await api<Search>('/api/addons/searxng/test', { url }))
    })
  }

  function resetLocal() {
    local = undefined
    logs = localResult = error = ''
  }

  function manage(action: keyof typeof progress) {
    return run(progress[action], async () => {
      const path = '/api/addons/searxng/local?method=' + method
      logs = localResult = ''
      if (action === 'check') {
        local = undefined
        local = await api<Local>(path)
      } else if (local) {
        // A failed native install can leave an installation log before a server exists.
        if (action === 'start' && method === 'native') local.has_logs = true
        if (action !== 'logs' && local.url === url) connection = ''
        const result = await api<Search & { container: Local['container']; logs?: string }>(path, { action })
        local.container = result.container
        if (action === 'logs') logs = result.logs || 'No logs yet.'
        if (action === 'start' || action === 'test') localResult = searchResult(result)
      }
      if (local && !running && local.url === url) connection = ''
    })
  }

  function useLocal() {
    if (!draft || !local) return
    draft.searxng_enabled = true
    draft.searxng_url = local.url
    connection = error = ''
    localResult = 'Local URL selected. Save add-ons to use it in chat.'
  }
</script>

<form onsubmit={e => { e.preventDefault(); void save() }}>
  {#if draft}
    <fieldset disabled={!!busy}>
      <legend class="sr-only">Office documents</legend>
      <div class="line">
        <label><input type="checkbox" bind:checked={draft.markitdown_enabled}/>MarkItDown</label>
        <span>{draft.markitdown_available ? 'Installed' : 'Not installed'}</span>
      </div>
      <p>Convert DOCX, XLSX and PPTX attachments to Markdown locally.</p>
      {#if !draft.markitdown_available}
        <p>In the playground’s Python environment, run <code>pip install 'markitdown[all]'</code> to download and install the packages.</p>
        <button type="button" class="row" onclick={load}>Check installation</button>
      {/if}
    </fieldset>

    <fieldset disabled={!!busy}>
      <legend class="sr-only">Web search</legend>
      <label><input type="checkbox" bind:checked={draft.searxng_enabled} onchange={() => localResult = ''}/>SearXNG</label>
      <p>Choose web search per reply. Use an instance with JSON search enabled.</p>
      <label class="address">SearXNG URL
        <input type="url" required={draft.searxng_enabled} maxlength="2048" autocomplete="off" spellcheck={false}
          placeholder="https://search.example.org" bind:value={draft.searxng_url} oninput={() => localResult = connection = error = ''}/>
      </label>
      <p id="test-help">Testing sends “SearXNG” to <bdi>{url || 'the URL above'}</bdi> and its external search engines.</p>
      <button type="button" class="row" aria-describedby="test-help" disabled={!url} onclick={testConnection}>Test connection</button>
      {#if connection}<p role="status">{connection}</p>{/if}

      <details>
        <summary>Local SearXNG setup</summary>
        <div class="methods">
          <label><input type="radio" name="method" value="native" bind:group={method} onchange={resetLocal}/>Native</label>
          <label><input type="radio" name="method" value="docker" bind:group={method} onchange={resetLocal}/>Docker</label>
        </div>
        {#if method === 'native'}
          <p>Windows only. Setup downloads SearXNG from GitHub and installs Python packages in a separate environment. It runs until the playground closes.</p>
        {:else}
          <p>Setup downloads the SearXNG image from ghcr.io. The container restarts with Docker until you stop it.</p>
        {/if}
        <div class="line">
          <button type="button" class="row" onclick={() => manage('check')}>Check status</button>
          {#if local}<span role="status">{states[local.container]}</span>{/if}
        </div>
        {#if local}
          {#if local.message}<p>{local.message}</p>{/if}
          {#if local.container !== 'unknown'}
            <p id="local-help">Starting or testing sends “SearXNG” to <bdi>{local.url}</bdi> and its external search engines.</p>
          {/if}
          <div class="buttons">
            {#if running}
              <button type="button" class="row" onclick={useLocal}>Use local URL</button>
              <button type="button" class="row" aria-describedby="local-help" onclick={() => manage('test')}>Test local search</button>
              <button type="button" class="row" onclick={() => manage('stop')}>Stop</button>
            {:else if local.container === 'not_installed' || local.container === 'stopped'}
              <button type="button" class="row" aria-describedby="local-help" onclick={() => manage('start')}>
                {local.container === 'stopped' ? 'Start' : 'Install and start'}
              </button>
            {/if}
            {#if running || local.container === 'stopped' || local.has_logs}
              <button type="button" class="row" aria-expanded={!!logs} onclick={() => logs ? logs = '' : manage('logs')}>
                {logs ? 'Hide logs' : 'View logs'}
              </button>
            {/if}
          </div>
          {#if localResult}<p role="status">{localResult}</p>{/if}
          {#if logs}<pre>{logs}</pre>{/if}
          {#if local.folder}<p>Local files · {local.folder}</p>{/if}
        {/if}
      </details>
    </fieldset>
  {/if}
  <footer>
    {#if error}<p role="alert">{error}</p>{/if}
    {#if busy}<p role="status"><LoaderCircle size={16} class="spin"/>{busy}</p>{/if}
    <div class="actions">
      <button type="button" class="row" onclick={close}>{busy ? 'Dismiss' : 'Cancel'}</button>
      {#if draft}
        <button class="row primary" disabled={!!busy}>Save add-ons</button>
      {:else if !busy}
        <button type="button" class="row" onclick={load}>Retry</button>
      {/if}
    </div>
  </footer>
</form>

<style>
  form {font-size:15px;overflow-wrap:anywhere}
  fieldset {border:0;border-bottom:1px solid var(--line);min-width:0;margin:0 0 12px;padding:0 0 12px}
  label,.line,.methods,.buttons {display:flex;flex-wrap:wrap;align-items:center;gap:8px}
  .line {justify-content:space-between}
  label,summary {font-weight:600;font-size:16px;cursor:pointer;min-height:32px}
  label input:is([type=checkbox],[type=radio]) {width:17px;height:17px;margin:0;accent-color:var(--accent)}
  .address {display:block;font-size:15px;margin-top:10px}
  .address input[type=url] {margin:5px 0 0;font-size:16px;font-weight:400}
  p,.line span {font-size:14px;color:var(--muted)}
  p {margin:4px 0 8px}
  fieldset button {font-weight:560;color:var(--accent);background:var(--tint)}
  details {margin-top:10px}
  summary {line-height:32px}
  .methods {gap:18px;margin-top:6px}
  .methods label {font-size:15px;font-weight:500}
  .buttons {margin:9px 0}
  pre,code {background:var(--side);color:var(--text);font:13px/1.45 var(--mono);border-radius:6px}
  pre {max-height:25dvh;overflow:auto;padding:10px;white-space:pre-wrap}
  footer {position:sticky;bottom:0;background:var(--surface);padding-block:4px}
  [role=alert] {border-left:3px solid #c36742;padding-left:10px;max-height:20dvh;overflow:auto;color:var(--text)}
  p[role=status] {display:flex;align-items:center;gap:6px;color:var(--text)}
</style>
