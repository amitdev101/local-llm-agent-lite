<script lang="ts">
  import { ChevronRight, Copy, Ellipsis } from '@lucide/svelte'
  import type { MarkedToken, Token } from 'marked'
  import { markdownTokens, responseDetails, splitThinking, webLink } from './answer'

  let { content, streaming, metrics, copy, actions }: {
    content: string
    streaming: boolean
    metrics?: Record<string, unknown> | null
    copy: (text: string) => void
    actions?:()=>void
  } = $props()

  const detailsId = $props.id()
  let expanded = $state(false)
  const parts = $derived(splitThinking(content, streaming))
  const hasAnswer = $derived(Boolean(parts.answer.trim()))
  const tokens = $derived(streaming || !hasAnswer ? [] : markdownTokens(parts.answer))
  const details = $derived(responseDetails(metrics ?? {}))
</script>

<!-- Only the built-in lexer is used. HTML, images and unknown tokens stay literal text. -->
{#snippet markdown(items: Token[], depth: number)}
  {#each items as item}
    {@const token = item as MarkedToken}
    {#if depth > 32}
      {token.raw}
    {:else if token.type === 'paragraph'}
      <p>{@render markdown(token.tokens, depth + 1)}</p>
    {:else if token.type === 'heading'}
      <svelte:element this={'h' + token.depth} class="heading">{@render markdown(token.tokens, depth + 1)}</svelte:element>
    {:else if token.type === 'blockquote'}
      <blockquote>{@render markdown(token.tokens, depth + 1)}</blockquote>
    {:else if token.type === 'list'}
      <svelte:element this={token.ordered ? 'ol' : 'ul'} class="items" start={token.start === '' ? undefined : token.start}>
        {#each token.items as entry}
          <li>{@render markdown(entry.tokens, depth + 1)}</li>
        {/each}
      </svelte:element>
    {:else if token.type === 'checkbox'}
      <input type="checkbox" disabled checked={token.checked} aria-label="Task" />
    {:else if token.type === 'table'}
      <!-- svelte-ignore a11y_no_noninteractive_tabindex (allow keyboard scrolling of wide tables) -->
      <div class="table-scroll" role="region" aria-label="Table" tabindex="0">
        <table>
          <thead><tr>
            {#each token.header as cell}
              <th scope="col" style:text-align={cell.align}>{@render markdown(cell.tokens, depth + 1)}</th>
            {/each}
          </tr></thead>
          <tbody>
            {#each token.rows as row}
              <tr>
                {#each row as cell}
                  <td style:text-align={cell.align}>{@render markdown(cell.tokens, depth + 1)}</td>
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {:else if token.type === 'code'}
      <div class="fence">
        <div class="language">
          <span>{token.lang?.split(/\s+/)[0] || 'Code'}</span>
          <button type="button" class="row" aria-label="Copy code" onclick={() => copy(token.text)}>
            <Copy size={15}/> Copy
          </button>
        </div>
        <!-- svelte-ignore a11y_no_noninteractive_tabindex (allow keyboard scrolling of long lines) -->
        <pre role="region" aria-label="Code" tabindex="0"><code>{token.text}</code></pre>
      </div>
    {:else if token.type === 'codespan'}
      <code class="inline">{token.text}</code>
    {:else if token.type === 'strong'}
      <strong>{@render markdown(token.tokens, depth + 1)}</strong>
    {:else if token.type === 'em'}
      <em>{@render markdown(token.tokens, depth + 1)}</em>
    {:else if token.type === 'del'}
      <del>{@render markdown(token.tokens, depth + 1)}</del>
    {:else if token.type === 'link'}
      {@const href = webLink(token.href)}
      {#if href}
        <a {href} title={href} target="_blank" rel="noopener noreferrer">{@render markdown(token.tokens, depth + 1)}</a>
      {:else}
        {@render markdown(token.tokens, depth + 1)}
      {/if}
    {:else if token.type === 'hr'}
      <hr/>
    {:else if token.type === 'br'}
      <br/>
    {:else if token.type === 'text' && token.tokens}
      {@render markdown(token.tokens, depth + 1)}
    {:else if token.type === 'text' || token.type === 'escape'}
      {token.text}
    {:else if token.type !== 'space' && token.type !== 'def'}
      <span class="literal">{token.raw}</span>
    {/if}
  {/each}
{/snippet}

{#if parts.thinking.trim() || parts.inProgress}
  <details class="reasoning">
    <summary>
      <ChevronRight size={16}/>
      {parts.inProgress ? (streaming ? 'Thinking…' : 'Reasoning (incomplete)') : 'Reasoning'}
    </summary>
    <div class="trace">{parts.thinking.trim()}</div>
  </details>
{/if}

{#if streaming}
  {#if !parts.inProgress || hasAnswer}
    <div class="prose">{parts.answer}{#if !parts.inProgress}<i class="caret" aria-hidden="true"></i>{/if}</div>
  {/if}
{:else}
  {#if hasAnswer}
    <div class="prose markdown">{@render markdown(tokens, 0)}</div>
  {/if}
  {#if hasAnswer || details.rows.length || actions}
    <div class="tools">
      {#if hasAnswer}
        <button type="button" class="row" aria-label="Copy answer" onclick={() => copy(parts.answer)}>
          <Copy size={16}/> Copy
        </button>
      {/if}
      {#if details.rows.length}
        <button type="button" class="row" aria-label="Response details" aria-expanded={expanded}
          aria-controls={detailsId} onclick={() => expanded = !expanded}>
          <ChevronRight size={16}/> Details
        </button>
        {#if details.speed || typeof metrics?.completion_tokens==='number'}
          <span class="speed">{[details.speed,typeof metrics?.completion_tokens==='number'?(details.estimated?'≈ ':'')+metrics.completion_tokens.toLocaleString()+' tokens':''].filter(Boolean).join(' · ')}</span>
        {/if}
      {/if}
      {#if actions}
        <button type="button" class="icon" aria-label="Answer actions" title="Compare or branch" onclick={actions}><Ellipsis size={17}/></button>
      {/if}
    </div>
    {#if details.rows.length}
      <div id={detailsId} hidden={!expanded} class="metrics">
        {#if expanded}
          <dl>
            {#each details.rows as [label, value]}
              <div><dt>{label}</dt><dd>{value}</dd></div>
            {/each}
          </dl>
          {#if details.estimated}<p>Token counts and speed are estimates.</p>{/if}
        {/if}
      </div>
    {/if}
  {/if}
{/if}

<style>
  .reasoning, .metrics, .language {font-size:14px;color:var(--muted)}
  .reasoning {margin-bottom:8px}
  summary {cursor:pointer;display:flex;align-items:center;gap:5px;width:fit-content;min-height:32px}
  summary::-webkit-details-marker {display:none}
  summary:hover {color:var(--text)}
  .reasoning[open] summary :global(svg), button[aria-expanded=true] :global(svg) {transform:rotate(90deg)}
  .trace {white-space:pre-wrap;overflow-wrap:anywhere;border-left:2px solid var(--line);padding-left:14px;margin:4px 0 14px 7px;line-height:1.6}
  .markdown {white-space:normal}
  .markdown :global(:is(p, ul, ol, blockquote, h1, h2, h3, h4, h5, h6)), .table-scroll, .fence {margin:0 0 .8em}
  .markdown :global(:last-child) {margin-bottom:0}
  .heading {font-size:1.08em;font-weight:650;line-height:1.35}
  .markdown :global(h1) {font-size:1.4em}
  .markdown :global(h2) {font-size:1.24em}
  .items {padding-left:1.5em}
  li + li {margin-top:.23em}
  blockquote {border-left:3px solid var(--line);padding-left:1em;color:var(--muted)}
  hr {border:0;border-top:1px solid var(--line);margin:1em 0}
  a {color:var(--accent);text-underline-offset:3px}
  .literal {white-space:pre-wrap}
  .table-scroll {overflow:auto}
  table {border-collapse:collapse;text-align:left;width:100%;font-variant-numeric:tabular-nums}
  td, th {min-width:7em;border-bottom:1px solid var(--line);padding:6px 10px;vertical-align:top}
  th {background:var(--side);font-weight:600}
  code {font-family:var(--mono)}
  .inline {font-size:.88em;background:var(--side);padding:2px 5px;border-radius:5px}
  .fence {background:var(--side);border:1px solid var(--line);border-radius:var(--radius)}
  .language {display:flex;align-items:center;justify-content:space-between;gap:8px;padding:2px 5px 2px 14px;
    font-family:'Source Sans',system-ui,sans-serif;border-bottom:1px solid var(--line)}
  .language button {flex-shrink:0;gap:6px}
  .fence pre {margin:0;border:none;background:none;overflow-wrap:normal;white-space:pre}
  .tools {flex-wrap:wrap}
  .speed, .metrics {font-variant-numeric:tabular-nums}
  .speed {display:none;margin-left:6px}
  :global([data-metrics=true]) .speed {display:inline}
  .metrics {margin-top:6px;padding:12px 16px;border-radius:var(--radius);background:var(--side)}
  dl {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,140px),1fr));gap:10px 18px;margin:0;overflow-wrap:anywhere}
  dd {margin:2px 0 0;color:var(--text);font-weight:550}
  .metrics p {margin-top:12px}
  @media (pointer:coarse) {
    summary, .tools .row, .language button {min-height:44px}
  }
</style>
