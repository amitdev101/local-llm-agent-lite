<script lang="ts">
  import { tick } from 'svelte'
  import { webLink } from './answer'
  import CodeBlock from './CodeBlock.svelte'
  import {
    ArrowLeft, Check, ChevronRight, CircleAlert, CircleCheck, FileCode2, Files,
    LoaderCircle, MessageSquarePlus, PencilLine, Terminal, Undo2
  } from '@lucide/svelte'
  import { diffLines, groupActivity, type ActivityRow, type ActivityState } from './activity.svelte'

  let { activity, chatId, prompt, busy, note, close, refresh, revise, collapseReads, syntaxHighlighting }: {
    activity: ActivityState
    chatId: string
    prompt: string
    busy: boolean
    collapseReads: boolean
    syntaxHighlighting: boolean
    note: (text: string) => void
    close: () => void
    refresh: () => void
    revise?: () => void
  } = $props()

  const names: Record<string, string> = {
    list_files: 'List files', read_file: 'Read file', search: 'Find text',
    edit_file: 'Edit file', run_check: 'Run check', web_search: 'Web search'
  }
  const statuses: Record<string, string> = {
    OK: 'Completed', running: 'Running', CANCELLED: 'Cancelled', DENIED: 'Declined', DECLINED: 'Declined',
    REJECTED: 'Rejected', FAILED: 'Failed', UNAVAILABLE: 'Unavailable', CONFLICT: 'Conflict',
    TIMED_OUT: 'Timed out', UNDONE: 'Undone', STALE: 'Review closed', UNKNOWN: 'Awaiting result',
    SUBMITTING: 'Sending decision…', APPROVED: 'Approved · waiting for result', DECLINING: 'Decline sent'
  }
  const pending = $derived(activity.pending)
  const groups = $derived(groupActivity(activity.items.filter(item => item !== pending)))
  const lines = $derived(pending?.name === 'edit_file' ? diffLines(pending.output || '') : [])
  let undoTarget = $state.raw<ActivityRow>()
  let selected = $state<{chat: string; id: string; file: string; line: (typeof lines)[number]}>()
  let comment = $state('')
  let added = $state('')
  let editor = $state<HTMLTextAreaElement>()
  let origin: HTMLButtonElement
  let content: HTMLDivElement

  $effect(() => {
    if (pending && content) content.scrollTop = 0
    else if (activity.selected) void tick().then(()=>{
      content?.querySelector('.entry.selected')?.scrollIntoView({block:'nearest'})
    })
  })

  function status(item: ActivityRow) {
    if (item.name === 'edit_file' && item.status === 'OK') return 'Edit applied'
    if (item.approved && item.status === 'running') return 'Approved · running'
    return Object.hasOwn(statuses, item.status) ? statuses[item.status] : item.status
  }

  async function selectLine(item: ActivityRow, line: (typeof lines)[number], button: HTMLButtonElement) {
    selected = {chat: chatId, id: item.id, file: item.target || '', line}
    origin = button
    added = ''
    comment = ''
    await tick()
    editor?.focus()
  }

  async function finishNote(save: boolean) {
    if (save && selected?.chat === chatId && comment.trim()) {
      const { file, line, id } = selected
      note([file + ' · ' + line.kind + ' line ' + line.number, line.hunk, '> ' + line.text, comment.trim()].join('\n'))
      added = id
    }
    selected = undefined
    comment = ''
    await tick()
    if (origin?.isConnected) origin.focus()
  }

  async function decide(item: ActivityRow, approve: boolean, edit = false) {
    const source = activity
    if (await source.decide(item, approve) && edit && source === activity && content?.isConnected)
      (revise ?? close)()
  }

  async function undo(item: ActivityRow) {
    if (busy || undoTarget !== item) return
    undoTarget = undefined
    const source = activity
    if (await source.undo(chatId, item) && source === activity) refresh()
  }
</script>

{#snippet entry(item: ActivityRow)}
  {@const success = item.status === 'OK' || item.status === 'UNDONE'}
  {@const waiting = ['running', 'SUBMITTING', 'APPROVED', 'DECLINING', 'UNKNOWN'].includes(item.status)}
  {@const cited = activity.selected===item.run+':'+item.id}
  <div class="entry" class:selected={cited}>
    <details open={cited || !success || item.status === 'UNDONE' || (!collapseReads && ['read_file','search','list_files'].includes(item.name))}>
      <summary>
        {#if success}<CircleCheck class="ok" size={17}/>
        {:else if waiting}<LoaderCircle class="spin" size={17}/>
        {:else}<CircleAlert class="warn" size={17}/>{/if}
        <span class="name">{Object.hasOwn(names, item.name) ? names[item.name] : item.name}
          {#if item.target}<strong>{item.target}</strong>{/if}
        </span>
        <span class="result" class:warn={!success && !waiting}>{status(item)}</span>
        <ChevronRight class="arrow" size={15}/>
      </summary>
      {#if item.status === 'STALE'}
        <p class="help">This action is no longer live. Saved activity cannot reopen an approval.</p>
      {/if}
      {#if item.output && cited && item.name==='read_file'}
        <CodeBlock language={item.target?.split('.').at(-1) ?? ''} source={item.output} enabled={syntaxHighlighting}/>
      {:else if item.output}
        <pre>{item.output}</pre>
      {:else if cited}
        <p class="help">The file location is saved. For a fresh excerpt, reconnect the folder and ask Agent to read it again.</p>
      {/if}
      {#each item.sources || [] as source}
        {@const href=webLink(source.url)}
        {#if href}
          <p class="source">
            <a {href} target="_blank" rel="noopener noreferrer">{source.title || href}</a>
            {#if typeof source.snippet==='string'}<br/>{source.snippet}{/if}
          </p>
        {/if}
      {/each}
    </details>
    {#if item.undo && !busy && !activity.isAgent}
      {#if undoTarget === item}
        <div class="confirm">
          <p>Undo the edit to <strong>{item.target}</strong>? This restores the previous contents or removes a newly created file.</p>
          <div class="buttons">
            <button onclick={() => undoTarget = undefined}>Cancel</button>
            <button class="primary" onclick={() => undo(item)}>Confirm undo</button>
          </div>
        </div>
      {:else}
        <button class="inline" disabled={activity.undoing} onclick={() => undoTarget = item}><Undo2 size={15}/> Undo edit</button>
      {/if}
    {/if}
  </div>
{/snippet}

<section aria-label={pending ? 'Review proposal' : 'Tool activity'}>
  <header>
    <button class="back" aria-label="Back to chat" title="Back to chat" onclick={close}><ArrowLeft size={18}/> Back</button>
    <h2>{pending ? 'Review' : 'Activity'}</h2>
    {#if pending}<span class="tag">Needs approval</span>{/if}
  </header>
  <div class="body" bind:this={content}>
    {#if pending}
      {@const action = pending}
      {#if prompt}<p class="prompt">{prompt}</p>{/if}
      <h3>{#if action.name === 'edit_file'}<FileCode2 size={18}/> Proposed edit{:else}<Terminal size={18}/> Proposed check{/if}</h3>
      {#if activity.folder}<p class="folder">{activity.folder}</p>{/if}
      <strong class="target">{action.target}</strong>
      {#if activity.isAgent}
        {#if action.name === 'run_check'}<p class="risk">Project checks run code on your host and may have effects outside this workspace.</p>{/if}
        <!-- svelte-ignore a11y_no_noninteractive_tabindex (keyboard scrolling for complete preview) -->
        <div class="review-preview" tabindex="0" role="region" aria-label="Complete action preview">
          {#if action.name === 'edit_file'}
            {#each lines as line}
              <div class:add={line.number !== null && line.kind === 'added'}
                   class:remove={line.number !== null && line.kind === 'original'}>{line.text}</div>
            {/each}
          {:else}
            <div>{action.output}</div>
          {/if}
        </div>
      {:else if lines.length}
        <!-- svelte-ignore a11y_no_noninteractive_tabindex (keyboard scrolling for long lines) -->
        <div class="diff" tabindex="0" role="region" aria-label={'Proposed diff for ' + action.target}>
          <div class="source">
            {#each lines as line}
              <div class="line" class:add={line.number !== null && line.kind === 'added'}
                class:remove={line.number !== null && line.kind === 'original'} class:meta={line.number === null}>
                {#if line.number !== null}
                  <button title={'Add note on line ' + line.number}
                    aria-label={'Add note on ' + line.kind + ' line ' + line.number}
                    onclick={e => selectLine(action, line, e.currentTarget)}>{line.number}</button>
                {:else}<span></span>{/if}
                <code>{line.text}</code>
              </div>
            {/each}
          </div>
        </div>
        {#if added === action.id}<p role="status">Note added to draft.</p>
        {:else if lines.some(line => line.number !== null)}<p class="hint"><MessageSquarePlus size={15}/> Select a line number to add a note to your draft.</p>{/if}
      {:else}
        <pre>{action.output}</pre>
      {/if}
    {/if}
    {#if !activity.isAgent && selected && selected.chat === chatId}
      <form onsubmit={e => { e.preventDefault(); void finishNote(true) }}>
        <label>Note on {selected.file} · {selected.line.kind} line {selected.line.number}
          <textarea aria-label="Line note" rows="3" bind:this={editor} bind:value={comment}
            onkeydown={e => {
              if (e.key === 'Escape' && !e.isComposing) {
                e.preventDefault()
                e.stopPropagation()
                void finishNote(false)
              }
            }}></textarea>
        </label>
        <div class="buttons">
          <button type="button" onclick={() => finishNote(false)}>Cancel</button>
          <button class="primary" disabled={!comment.trim()}>Add to draft</button>
        </div>
      </form>
    {/if}
    {#if groups.length}
      {#if pending}<h3>Recent activity</h3>{/if}
      <div class="events">
        {#each groups as group}
          {#if group.reads && group.rows.length > 1}
            <details class="group" open={!collapseReads || group.rows.some(item=>item.run+':'+item.id===activity.selected)}>
              <summary><Files size={17}/><span class="name">{group.rows.length} workspace reads</span><ChevronRight class="arrow" size={15}/></summary>
              {#each group.rows as item}{@render entry(item)}{/each}
            </details>
          {:else}
            {@render entry(group.rows[0])}
          {/if}
        {/each}
      </div>
    {:else if !pending}
      <p>File reads, proposed changes and check results will appear here.</p>
    {/if}
  </div>
  {#if activity.error || pending}
    <footer>
      {#if activity.error}<p role="alert" class="warn">{activity.error}</p>{/if}
      {#if pending}
        {#key pending}
          {@const action = pending}
          <p>Only this {action.name === 'edit_file' ? 'edit' : 'check'} will be approved. Requests expire after two minutes.</p>
          <div class="buttons">
            <button onclick={e => (!activity.isAgent || e.detail > 0) && e.detail < 2 && decide(action, false)} onkeydown={e => {if (activity.isAgent && e.key === ' ' && !e.repeat) {e.preventDefault(); void decide(action, false)}}}>Decline</button>
            {#if !activity.isAgent}<button onclick={e => e.detail < 2 && decide(action, false, true)}><PencilLine size={15}/> Decline and revise</button>{/if}
            <button class="primary" onclick={e => (!activity.isAgent || e.detail > 0) && e.detail < 2 && decide(action, true)} onkeydown={e => {if (activity.isAgent && e.key === ' ' && !e.repeat) {e.preventDefault(); void decide(action, true)}}}><Check size={16}/> Approve once</button>
          </div>
          {#if activity.isAgent}<p class="hint">Use Space to choose a focused button.</p>{/if}
        {/key}
      {/if}
    </footer>
  {/if}
</section>

<style>
  section {
    --pad: clamp(12px, 4%, 24px);
    --green: #236748;
    --red: #a13c34;
    height: 100%;
    width: 100%;
    min-width: 0;
    min-height: 0;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto minmax(0, 1fr) auto;
    background: var(--surface);
    color: var(--text);
    font-size: 15px;
    overflow-wrap: anywhere;
  }
  :global([data-mode=dark]) section { --green: #97dfb3; --red: #ffa79f }
  header, h3, button, .buttons, summary, .hint { display: flex; align-items: center; gap: 7px }
  header { padding: 8px var(--pad); border-bottom: 1px solid var(--line); min-height: 56px }
  h2 { font-size: 17px; font-weight: 620 }
  h3 { font-size: 17px; font-weight: 610; margin: 18px 0 4px }
  h3:first-child { margin-top: 0 }
  p { margin: 0; color: var(--muted); font-size: 14px }
  .tag { margin-left: auto; font-size: 13px; font-weight: 570; color: var(--accent); background: var(--tint); border-radius: 20px; padding: 4px 9px }
  .body { overflow: auto; padding: 18px var(--pad); overscroll-behavior: contain }
  .prompt { white-space: pre-wrap; max-height: 14dvh; overflow: auto; padding-left: 12px; border-left: 2px solid var(--line) }
  strong { font-weight: 600 }
  .target { display: block; font-size: 15px; margin: 0 0 12px }
  .folder { margin-bottom:4px; font-size:13px; overflow-wrap:anywhere }
  pre { font-size: 13px; margin: 6px 0 10px; padding: 12px; white-space: pre-wrap; overflow-wrap: anywhere }
  .review-preview { margin: 10px 0; padding: 8px 0; max-width: 100%; background: var(--bg); border: 1px solid var(--line); border-radius: var(--radius); font: 13px/1.55 var(--mono, monospace) }
  .review-preview > div { padding: 0 10px; white-space: pre-wrap; overflow-wrap: anywhere; unicode-bidi: plaintext }
  .risk { color: var(--text); margin: 8px 0 }
  .hint { margin-top: 10px }
  button { justify-content: center; min-height: 36px; font-weight: 560; border-radius: 9px }
  button:hover:enabled { background: var(--hover) }
  .back { padding: 4px 8px; margin-left: -8px; color: var(--muted); font-size: 14px }
  .inline { font-size: 14px; padding: 2px 8px; margin: -4px 0 6px 16px; color: var(--accent) }
  footer { padding: 14px var(--pad); border-top: 1px solid var(--line); max-height: 44dvh; overflow: auto }
  .buttons { margin-top: 10px; justify-content: flex-end; flex-wrap: wrap }
  .buttons button { padding: 6px 10px; border: 1px solid var(--line); font-size: 14px }
  .buttons .primary { background: var(--accent); color: var(--on-accent); border-color: transparent }
  .buttons .primary:hover:enabled { background: var(--accent); filter: brightness(.93) }
  form, .confirm { padding: 12px; background: var(--side); border-radius: var(--radius); margin: 10px 0 }
  .confirm p { color: var(--text) }
  textarea { width: 100%; margin-top: 6px; font: inherit; font-size: 16px; background: var(--bg); border: 1px solid var(--line); border-radius: 8px; padding: 8px; resize: vertical }
  .diff { border-radius: var(--radius); border: 1px solid var(--line); overflow: auto; background: var(--bg) }
  .source { min-width: 100%; width: max-content; padding: 8px 0; font: 13px/1.55 var(--mono) }
  .line { display: flex; align-items: center; padding-right: 14px }
  .line code { white-space: pre; font: inherit }
  .line button, .line span { min-width: 42px; margin-right: 8px; padding: 0 6px; border-radius: 0; color: inherit; font-weight: 400; min-height: 26px; font-size: 12px }
  .line button:focus-visible, .line button:hover:enabled { background: var(--accent); color: var(--on-accent); outline-offset: -2px }
  .meta { color: var(--muted); font-size: 12px }
  .add, summary :global(.ok) { color: var(--green) }
  .remove, .warn, summary :global(.warn) { color: var(--red) }
  .add { background: color-mix(in srgb, var(--green) 9%, transparent) }
  .remove { background: color-mix(in srgb, var(--red) 9%, transparent) }
  .events { margin-top: 10px }
  .source {font-size:14px;overflow-wrap:anywhere;margin:10px;color:var(--muted)}
  .source a {color:var(--accent);font-weight:600}
  .entry, .group { border-bottom: 1px solid var(--line) }
  .group .entry { padding-left: 18px; border: none }
  summary { cursor: pointer; list-style: none; padding: 10px 0; font-size: 14px; color: var(--muted) }
  summary:hover { color: var(--text) }
  summary::-webkit-details-marker { display: none }
  summary :global(svg), .hint :global(svg) { flex-shrink: 0 }
  details[open] > summary :global(.arrow) { transform: rotate(90deg) }
  .name { flex: 1; min-width: 0 }
  .name strong { display: block; color: var(--text); font-weight: 560 }
  .result { max-width: 38%; font-size: 13px }
  .help { margin-bottom: 10px }
  @media (pointer: coarse) {
    button, .line button { min-height: 44px; min-width: 44px }
  }
  @media (max-height: 480px) {
    header { min-height: 42px; padding-block: 2px }
    footer, .body { padding-block: 7px }
  }
</style>
