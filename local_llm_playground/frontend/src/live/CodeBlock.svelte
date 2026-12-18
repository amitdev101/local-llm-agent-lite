<script lang="ts">
  import { Copy } from '@lucide/svelte'
  import { codeLanguage, maxCodeLength, type Segment } from './codeHighlight'
  import { highlight } from './highlightQueue'

  let { source, language, enabled, copy }: {
    source: string
    language: string
    enabled: boolean
    copy?: (text: string) => void
  } = $props()

  const grammar = $derived(codeLanguage(language))
  let code: HTMLElement
  let parts = $state.raw<Segment[] | null>(null)

  $effect(() => {
    const text = source
    const id = grammar.id
    let observer: IntersectionObserver | undefined
    let cancel: (() => void) | undefined
    let deferred: (() => void) | undefined

    // Replacing text nodes would collapse a selection made during worker startup.
    function show(value: Segment[] | null) {
      const selection = document.getSelection()
      if (selection && !selection.isCollapsed && selection.containsNode(code, true)) {
        deferred = () => show(value)
        document.addEventListener('selectionchange', deferred, {once:true})
      } else parts = value
    }

    if (enabled && id && text && text.length <= maxCodeLength) {
      const start = () => {
        cancel = highlight(text, id, result => {
          observer?.disconnect()
          show(result)
        })
      }
      if (typeof IntersectionObserver === 'undefined') start()
      else {
        observer = new IntersectionObserver(entries => {
          if (entries.at(-1)?.isIntersecting) {
            if (!cancel) start()
          } else {
            cancel?.()
            cancel = undefined
          }
        }, {rootMargin:'180px'})
        observer.observe(code)
      }
    } else show(null)

    return () => {
      observer?.takeRecords()
      observer?.disconnect()
      cancel?.()
      if (deferred) document.removeEventListener('selectionchange', deferred)
    }
  })
</script>

{#snippet contents()}
  {#if parts}
    {#each parts as [end, role], i}
      {@const text = source.slice(i ? parts[i - 1][0] : 0, end)}
      {#if role}<span data-syntax={role}>{text}</span>{:else}{text}{/if}
    {/each}
  {:else}
    {source}
  {/if}
{/snippet}

<div class="fence" class:sample={!copy}>
  {#if copy}
    <div class="language">
      <span>{grammar.label}</span>
      <button type="button" class="row" aria-label="Copy code" onclick={() => copy?.(source)}>
        <Copy size={15}/> Copy
      </button>
    </div>
  {/if}
  <!-- svelte-ignore a11y_no_noninteractive_tabindex (keyboard scrolling of long lines) -->
  <pre role="region" aria-label="Code" tabindex="0"><code bind:this={code}>{@render contents()}</code></pre>
</div>

<style>
  .fence {background:var(--side);border:1px solid var(--line);border-radius:var(--radius);min-width:0;max-width:100%}
  .fence:not(:last-child) {margin-bottom:.8em}
  .language {display:flex;align-items:center;justify-content:space-between;gap:8px;padding:2px 5px 2px 14px;
    font:14px 'Source Sans',system-ui,sans-serif;color:var(--muted);border-bottom:1px solid var(--line)}
  .language span {overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
  .language button {flex-shrink:0;gap:6px}
  .fence pre {margin:0;border:none;background:none;overflow-wrap:normal;white-space:pre;color:var(--text)}
  code {font-family:var(--mono);font-variant-ligatures:none}
  .sample pre {font-size:13px;padding:6px 10px}
  [data-syntax=keyword] {color:var(--syntax-keyword)}
  [data-syntax=string] {color:var(--syntax-string)}
  [data-syntax=symbol] {color:var(--syntax-symbol)}
  [data-syntax=literal] {color:var(--syntax-literal)}
  [data-syntax=comment] {color:var(--syntax-comment)}
  @media (pointer:coarse) { .language button {min-height:44px} }
  @media (forced-colors:active) { [data-syntax] {color:CanvasText} }
</style>
