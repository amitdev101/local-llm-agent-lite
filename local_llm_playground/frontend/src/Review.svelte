<script lang="ts">
  import { tick } from 'svelte'
  import { Check, ChevronDown, CircleCheck, FileCode, MessageSquarePlus, Undo2, X } from '@lucide/svelte'
  import type { Decision } from './fixtures'

  type Resolution = Exclude<Decision, 'pending'>
  let { status, decide, addNote, close }: {
    status: Decision
    decide: (value: Resolution) => void
    addNote: (text: string) => void
    close: () => void
  } = $props()

  const lines = [
    { number: 34, sign: ' ', code: 'def parse_lines(chunks):' },
    { number: 35, sign: ' ', code: '    tail = ""' },
    { number: 36, sign: ' ', code: '    for chunk in chunks:' },
    { number: 37, sign: ' ', code: '        text = tail + chunk' },
    { number: 38, sign: ' ', code: '        *rows, tail = text.split("\\n")' },
    { number: 39, sign: ' ', code: '        yield from rows' },
    { number: 40, sign: '-', code: '    return' },
    { number: 40, sign: '+', code: '    if tail:' },
    { number: 41, sign: '+', code: '        yield tail' }
  ]
  const results = {
    approved: 'Edit applied in the preview',
    declined: 'Declined. The file is unchanged.',
    undone: 'Original file restored in the preview'
  }

  let selected = $state.raw<(typeof lines)[number]>()
  let note = $state('')
  let noteInput = $state<HTMLTextAreaElement>()
  let noteButton = $state<HTMLButtonElement>()
  let result = $state<HTMLParagraphElement>()
  let expanded = $state(true)
  let noteAdded = $state(false)

  async function startNote(line: (typeof lines)[number]) {
    expanded = true
    selected = line
    noteAdded = false
    await tick()
    noteInput?.focus()
  }

  async function finishNote(save: boolean) {
    if (save && selected) {
      const version = selected.sign === '-' ? ' (original)' : ''
      addNote(`src/parser.py:${selected.number}${version} — \`${selected.code.trim()}\`\n${note.trim()}`)
      noteAdded = true
    }
    selected = undefined
    note = ''
    await tick()
    noteButton?.focus()
  }

  async function choose(value: Resolution) {
    decide(value)
    await tick()
    result?.focus()
  }
</script>

<section class="review" aria-label="Review changes">
  <header>
    <h2>Review changes</h2>
    <button class="close" onclick={close} aria-label="Close review"><X size={18} /></button>
  </header>
  <div class="scroll">
    <h3>Keep the last line at EOF</h3>
    <p>Return the remaining text when a file ends without a newline. Files that end with a newline keep the same output.</p>

    <details bind:open={expanded}>
      <summary>
        <ChevronDown size={15} class="caret" />
        <FileCode size={17} />
        <strong>src/parser.py</strong>
        <span class="add">+2</span>
        <span class="del">−1</span>
      </summary>
      <!-- Keyboard focus lets arrow keys scroll long lines on narrow screens. -->
      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <div class="diff" tabindex="0" role="region" aria-label="Proposed diff for src/parser.py">
        <div class="lines">
          {#each lines as line}
            {@const kind = line.sign === '-' ? 'original' : line.sign === '+' ? 'added' : 'unchanged'}
            <div class="row" class:add={line.sign === '+'} class:del={line.sign === '-'}
              class:selected={line === selected}>
              <button onclick={() => startNote(line)} title="Add note on line {line.number}"
                aria-label="Add note on {kind} line {line.number}">{line.number}</button>
              <span>{line.sign}</span><code>{line.code}</code>
            </div>
          {/each}
        </div>
      </div>
    </details>

    {#if selected}
      <form onsubmit={(event) => { event.preventDefault(); if (note.trim()) finishNote(true) }}>
        <label>
          Note on {selected.sign === '-' ? 'original ' : ''}line {selected.number}
          <textarea bind:this={noteInput} bind:value={note} rows="3" placeholder="What should change?"
            onkeydown={(event) => {
              if (event.key === 'Escape' && !event.isComposing) {
                event.stopPropagation()
                event.preventDefault()
                finishNote(false)
              }
            }}></textarea>
        </label>
        <div class="actions">
          <button class="secondary" type="button" onclick={() => finishNote(false)}>Cancel</button>
          <button class="primary" disabled={!note.trim()}>Add to draft</button>
        </div>
      </form>
    {:else}
      <button class="note" bind:this={noteButton} onclick={() => startNote(lines[lines.length - 1])}>
        <MessageSquarePlus size={16} /> Add line note
      </button>
      {#if noteAdded}<span class="notice" role="status">Added to draft</span>{/if}
    {/if}
  </div>
  <footer>
    {#if status === 'pending'}
      <p>Preview only. No files will be changed.</p>
      <div class="actions">
        <button class="secondary" onclick={() => choose('declined')}>Decline</button>
        <button class="primary" onclick={() => choose('approved')}><Check size={16} /> Approve once</button>
      </div>
    {:else}
      <p class="result" tabindex="-1" bind:this={result}>
        {#if status === 'approved'}<CircleCheck size={17} />{/if}
        {results[status]}
      </p>
      <div class="actions">
        {#if status === 'approved'}
          <button class="secondary" onclick={() => choose('undone')}><Undo2 size={16} /> Undo edit</button>
        {/if}
        <button class="primary" onclick={close}>Back to chat</button>
      </div>
    {/if}
  </footer>
</section>

<style>
  .review {
    --green: #236748;
    --red: #a13c34;
    --pad: clamp(14px, 4.8%, 26px);
    width: 100%;
    height: 100%;
    display: grid;
    grid-template-rows: auto minmax(0, 1fr) auto;
    grid-template-columns: minmax(0, 1fr);
    background: var(--surface);
    color: var(--text);
    border-left: 1px solid var(--line);
    font-size: 15px;
    line-height: 1.45;
  }
  :global([data-mode=dark]) .review { --green: #97dfb3; --red: #ffa79f }
  header, .actions, button, summary, .result { display: flex; align-items: center; gap: 8px }
  header {
    justify-content: space-between;
    padding: 8px var(--pad);
    min-height: 56px;
    border-bottom: 1px solid var(--line);
  }
  h2, h3, p { margin: 0 }
  h2 { font-size: 17px; font-weight: 620 }
  h3 { font-size: 19px; font-weight: 610; margin-bottom: 6px }
  p, .notice { color: var(--muted) }
  button { justify-content: center; font-weight: 580 }
  .close { width: 36px; height: 36px; margin-right: -8px; border-radius: 8px }
  .close:hover, .secondary:hover { background: var(--hover) }
  .scroll { overflow: auto; padding: 24px var(--pad) }
  details { margin: 20px 0 6px; border: 1px solid var(--line); border-radius: var(--radius) }
  summary {
    list-style: none;
    cursor: pointer;
    padding: 12px;
    border-radius: inherit;
    background: var(--bg);
    font-size: 14px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  summary::-webkit-details-marker { display: none }
  details[open] summary { border-radius: var(--radius) var(--radius) 0 0; border-bottom: 1px solid var(--line) }
  details:not([open]) summary :global(.caret) { transform: rotate(-90deg) }
  summary strong { margin-right: auto; font-weight: 600; overflow-wrap: anywhere }
  .diff { overflow: auto; margin: 10px 0 }
  .lines { width: max-content; min-width: 100%; font: 12.5px/1.5 var(--mono) }
  .row { display: flex; align-items: center; padding-right: 12px }
  .row button { width: 36px; height: 27px; font-weight: 400; font-size: 12px; color: var(--muted) }
  .row button:hover, .row button:focus-visible, .row.selected button { background: var(--accent); color: var(--on-accent) }
  .row span { width: 16px; text-align: center; font-weight: 700 }
  .row code { white-space: pre; font: inherit; color: var(--text) }
  .add, .row.add code { color: var(--green) }
  .del, .row.del code { color: var(--red) }
  .row:is(.add,.del) button:not(:hover,:focus-visible) { color: inherit }
  .row.add { background: color-mix(in srgb, var(--green) 10%, transparent) }
  .row.del { background: color-mix(in srgb, var(--red) 9%, transparent) }
  .row.selected button:not(:hover,:focus-visible) { color: var(--on-accent) }
  .note { display: inline-flex; color: var(--accent); font-size: 14px; min-height: 38px }
  .note:hover { text-decoration: underline }
  .notice { margin-left: 12px; font-size: 14px }
  form { margin-top: 16px }
  label { font-size: 14px; font-weight: 600 }
  textarea {
    margin-top: 6px;
    width: 100%;
    resize: vertical;
    font: inherit;
    font-weight: 400;
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 10px;
  }
  footer { padding: 16px var(--pad) 20px; border-top: 1px solid var(--line); font-size: 14px }
  .result { color: var(--text) }
  .actions { justify-content: flex-end; flex-wrap: wrap; margin-top: 12px }
  .actions button { padding: 9px 16px; border-radius: calc(var(--radius) * .75); font-size: 15px }
  .primary { background: var(--accent); color: var(--on-accent) }
  .primary:disabled { opacity: .5; cursor: default }
  .primary:hover:not(:disabled) { filter: brightness(.93) }
  .secondary { border: 1px solid var(--line) }
  @media (pointer: coarse) {
    button { min-width: 44px; min-height: 44px }
    .row button { min-width: 44px; min-height: 44px }
    textarea { font-size: 16px }
  }
  @media (max-height: 480px) {
    footer, .scroll { padding-block: 8px }
    .actions { margin-top: 6px }
  }
</style>
