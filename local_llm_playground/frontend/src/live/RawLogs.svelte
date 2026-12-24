<script lang="ts">
  import { tick } from 'svelte'
  import { ArrowDown, Check, Clipboard, ListChecks, Trash2 } from '@lucide/svelte'
  import type { RawLogState } from './rawLogState.svelte'

  let { logs, review, pending }: { logs: RawLogState; review: () => void; pending: boolean } = $props()
  let viewport = $state<HTMLDivElement>()
  let height = $state(0)
  let following = $state(true)
  let copyStatus = $state('')
  let selectedId = ''
  const selected = $derived(logs.selected)

  const clock = new Intl.DateTimeFormat([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' }).format
  function runLabel(started: number, running: boolean) {
    return `${new Date(started).toLocaleString()}${running ? ' · Running' : ''}`
  }
  function onScroll() {
    if (viewport) following = viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < 48
  }
  function latest() {
    following = true
    if (viewport) viewport.scrollTop = viewport.scrollHeight
  }
  $effect(() => {
    const run = selected
    height
    // Read text as well as length: the last entry can grow while tokens stream.
    run?.entries.at(-1)?.text
    if (run?.id !== selectedId) {
      selectedId = run?.id ?? ''
      following = true
      copyStatus = ''
    }
    if (following) void tick().then(() => { if (following && viewport) viewport.scrollTop = viewport.scrollHeight })
  })
  $effect(() => {
    if (!copyStatus) return
    const timer = setTimeout(() => { copyStatus = '' }, 2200)
    return () => clearTimeout(timer)
  })
  async function copy() {
    if (!selected) return
    const text = selected.entries.map(entry => `[${clock(entry.time)}] ${entry.step ? 'Step '+entry.step : 'Setup'} · ${entry.kind}\n${entry.text}`).join('\n\n')
    try {
      await navigator.clipboard.writeText((selected.truncated ? '[Earlier logs truncated]\n\n' : '') + text)
      copyStatus = 'Copied'
    } catch {
      copyStatus = 'Could not copy logs'
    }
  }
</script>

<section class="raw-panel" aria-label="Agent raw logs">
  <div class="intro">
    <div class="heading"><span class="eyebrow">AGENT</span><h2>Raw logs</h2></div>
    <p>Includes drafts the agent rejected. Check the final reply in chat.</p>
  </div>
  <div class="toolbar">
    {#if logs.runs.length > 1}
      <label class="run-picker"><span>Run</span><select aria-label="Select run" value={selected?.id ?? ''} onchange={e => logs.select(e.currentTarget.value)}>
        {#each logs.runs as run (run.id)}<option value={run.id}>{runLabel(run.started, run.running)}</option>{/each}
      </select></label>
    {:else if selected}
      <div class="run-info"><span class:live={selected.running} class="dot"></span>{selected.running ? 'Running' : 'Run finished'} <span class="run-time">· {clock(selected.started)}</span></div>
    {/if}
    <div class="actions">
      <button onclick={copy} disabled={!selected?.entries.length} title="Copy logs">{#if copyStatus === 'Copied'}<Check size={15}/>{:else}<Clipboard size={15}/>{/if} {copyStatus === 'Copied' ? 'Copied' : 'Copy logs'}</button>
      <button onclick={() => { logs.clear(); copyStatus = '' }} disabled={!selected?.entries.length && !selected?.truncated} title="Clear selected run logs"><Trash2 size={15}/> Clear</button>
    </div>
  </div>
  {#if pending}<button class="approval" onclick={review}><ListChecks size={16}/> Approval needed <span>Review action →</span></button>{/if}
  <div class="log-area">
    <!-- svelte-ignore a11y_no_noninteractive_tabindex (keyboard scrolling) -->
    <div class="viewport" bind:this={viewport} bind:clientHeight={height} onscroll={onScroll} tabindex="0" role="region" aria-label="Raw log entries">
      {#if selected?.truncated}<p class="notice">Earlier log entries were truncated.</p>{/if}
      {#if selected?.entries.length}
        {#each selected.entries as entry}
          <article class="entry" data-kind={entry.kind}>
            <div class="meta"><time datetime={new Date(entry.time).toISOString()}>{clock(entry.time)}</time><span>{entry.step ? 'Step '+entry.step : 'Setup'}</span><span class="kind">{entry.kind === 'output' ? 'Model output' : entry.kind}</span></div>
            <div class="text">{entry.text}</div>
          </article>
        {/each}
      {:else}
        <div class="empty"><strong>No logs yet</strong><span>Agent output and events will appear here as the run progresses.</span></div>
      {/if}
    </div>
    {#if !following}<button class="jump" onclick={latest}><ArrowDown size={15}/> Follow latest</button>{/if}
  </div>
  <footer><span>Logs are temporary and disappear on reload. They may contain project data.</span><span class="copy-status" role="status">{copyStatus === 'Could not copy logs' ? copyStatus : ''}</span></footer>
</section>

<style>
  .raw-panel {height:100%; min-height:0; min-width:0; display:flex; flex-direction:column; color:var(--text); background:var(--surface)}
  .intro {padding:20px 22px 12px; padding-right:54px}
  .heading {display:flex; align-items:baseline; gap:10px; flex-wrap:wrap}
  h2 {font-size:20px; line-height:1.2; margin:0; font-weight:650}
  .eyebrow {font-size:10px; font-weight:700; letter-spacing:.12em; color:var(--accent)}
  p {margin:5px 0 0; font-size:13px; color:var(--muted)}
  .toolbar {display:flex; align-items:center; gap:10px; flex-wrap:wrap; padding:0 22px 12px}
  .run-info {display:flex; align-items:center; gap:6px; margin-right:auto; font-size:13px; color:var(--muted)}
  .dot {width:7px; height:7px; border-radius:50%; background:var(--muted)}
  .dot.live {background:var(--accent)}
  .run-picker {display:flex; align-items:center; gap:7px; margin-right:auto; min-width:0; font-size:13px; color:var(--muted)}
  select {max-width:100%; min-width:0; min-height:34px; color:var(--text); background:var(--side); border:1px solid var(--line); border-radius:8px; padding:4px 7px; font:inherit}
  .actions {display:flex; gap:6px; flex-wrap:wrap}
  button {cursor:pointer; color:inherit; font:inherit}
  .actions button, .jump {display:inline-flex; align-items:center; justify-content:center; gap:6px; min-height:34px; padding:5px 9px; border:1px solid var(--line); border-radius:8px; background:var(--surface); font-size:13px; font-weight:600}
  button:hover:enabled {background:var(--hover)}
  button:disabled {opacity:.5; cursor:default}
  button:focus-visible, select:focus-visible, .viewport:focus-visible {outline:2px solid var(--accent); outline-offset:2px}
  .approval {display:flex; align-items:center; gap:8px; text-align:left; margin:0 22px 12px; padding:9px 11px; border:1px solid var(--line); border-radius:9px; background:var(--tint); color:var(--accent); font-size:13px; font-weight:600}
  .approval span {margin-left:auto}
  .log-area {position:relative; flex:1; min-height:0; margin:0 22px; border:1px solid var(--line); border-radius:10px; background:var(--side); overflow:hidden}
  .viewport {height:100%; overflow:auto; overscroll-behavior:contain; padding:4px 12px; scrollbar-gutter:stable}
  .entry {padding:10px 4px; border-bottom:1px solid var(--line)}
  .entry:last-child {border-bottom:0}
  .meta {display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:4px; color:var(--muted); font:500 11px/1.4 var(--mono, monospace)}
  .kind {color:var(--accent); font-weight:700; text-transform:uppercase; letter-spacing:.04em}
  .entry[data-kind=status] .kind {color:var(--muted)}
  .entry:is([data-kind=output],[data-kind=reasoning],[data-kind=warning]) {background:var(--surface); border-inline-start:3px solid var(--accent);padding-inline:12px}
  .entry[data-kind=reasoning] {border-inline-start-color:var(--muted)}
  .entry[data-kind=warning] {border-inline-start-color:#d98c27}
  .entry[data-kind=warning] .kind {color:color-mix(in srgb,#d98c27 45%,var(--text))}
  .text {white-space:pre-wrap; overflow-wrap:anywhere; unicode-bidi:plaintext; font:13px/1.55 var(--mono, monospace)}
  @media(min-width:760px) {
    .entry:not([data-kind=output],[data-kind=reasoning],[data-kind=warning]) {display:grid; grid-template-columns:176px minmax(0,1fr); gap:10px; align-items:baseline; padding-block:8px}
    .entry:not([data-kind=output],[data-kind=reasoning],[data-kind=warning]) .meta {margin:0}
  }
  .notice {padding:9px 0; color:var(--muted); font-size:12px}
  .empty {display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; gap:5px; min-height:160px; height:100%; color:var(--muted); font-size:13px}
  .empty strong {color:var(--text); font-size:14px}
  .jump {position:absolute; bottom:12px; left:50%; transform:translateX(-50%); white-space:nowrap; box-shadow:var(--shadow); color:var(--accent)}
  footer {display:flex; justify-content:space-between; gap:8px; padding:10px 22px 16px; color:var(--muted); font-size:12px; line-height:1.4}
  .copy-status {color:var(--text)}
  @media(max-width:480px) { .intro {padding:16px 16px 10px; padding-right:48px} .toolbar {padding:0 16px 10px} .approval {margin:0 16px 10px} .log-area {margin:0 16px} footer {padding:9px 16px 12px} .run-picker {width:100%} .run-picker select {flex:1} }
  @media(pointer:coarse) { .actions button, .jump, select {min-height:44px} }
</style>
