# Syntax highlighting for Fieldwork

**Status** — Implemented in the default [Fieldwork client](./README.md#syntax-highlighting). This feature is independent of [Agent mode](./agent-plan.md). The first release colors completed, labeled Markdown fences. The [verification record](#verification-record) covers the production build.

**First milestone** — Ask a local model for a Python function and a SQL query. The reply streams immediately. When it finishes, both blocks gain syntax colors. Switch from Claude light to GitHub Copilot dark, copy the Python block and reopen the chat offline. The colors follow the theme, the copied text matches the code, and the chat remains usable even if the highlighter fails.

## What the user sees

- Keep the existing language header, **Copy code** button, monospace text, indentation and horizontal scrolling. Use a readable label such as **Python** for `py`. Show an escaped, length-limited label or **Code** for unsupported fences.
- Add **Settings → Layout → Syntax highlighting**, on by default. Show a short JavaScript sample in the appearance preview. **Apply** saves, **Cancel** restores the prior view. Turning highlighting off stops new work immediately. Defer replacing selected text until the selection clears and retain scroll position.
- Apply the same rendering in completed answers, reopened history and both panes of **Compare answers**. Code remains selectable and copyable while color is loading. Avoid spinners, layout shifts and replacing the entire message.
- Leave inline code, user prompts, reasoning, terminal logs, attachment previews and approval diffs unchanged. Diff colors carry separate meaning. Revisit those surfaces individually after the chat renderer is stable.

### Visual direction

Use Fieldwork’s existing code surface, borders, radius and monospace font. The color variables in [live.css](./src/live/live.css) follow the workspace’s `data-theme` and resolved `data-mode`. Each palette has separate light and dark values.

| Theme | Keywords | Strings | Functions and types | Character |
| --- | --- | --- | --- | --- |
| Default | Pine | Deep ochre | Ocean blue | Quiet green and blue on the existing warm surface |
| ChatGPT | Violet | Teal | Blue | Neutral surface with restrained saturation |
| Claude | Terracotta | Olive | Indigo | Warm surface and serif prose with monospace code |
| GitHub Copilot | Crimson | Blue | Purple | Compact, high-contrast editor styling |

Give numbers and literals a distinct role. Keep punctuation near the body color and comments legible. Use separate light and dark values with at least **4.5:1** contrast for every token against its actual background. Custom accents must not determine token colors. In forced colors, use system text and backgrounds. Theme switches should recolor existing spans through CSS alone.

## Engine decision

Fieldwork loads **Prism and 14 explicitly selected grammars** locally on demand. The worker uses `Prism.tokenize` and returns only text positions and color roles. Svelte renders slices of the original code as text.

The original comparison used three local experiments with a smaller language set. These raw sizes are for those experiments. The Fieldwork worker also includes the additional grammars, range validation and message handling.

| Candidate | Local size | Decision |
| --- | ---: | --- |
| Prism | 30,179 bytes | First choice. Structured tokens and the smallest local example. |
| Highlight.js | 62,024 bytes | Keep as an alternative if language coverage becomes a problem. The existing adapter produces HTML. |
| Shiki | 818,645 bytes | Reconsider for incremental coloring while generating, after measuring load and memory costs. |

Fieldwork pins Prism and its TypeScript declarations in [package.json](./package.json) and the lockfile. The browser loads the bundled worker from Fieldwork’s own distribution. No classic vendor scripts, external services or additional Python dependencies are required.

| First release | Accepted labels |
| --- | --- |
| Python, JavaScript, TypeScript | `python`, `py`, `javascript`, `js`, `typescript`, `ts` |
| Web and data | `html`, `xml`, `svg`, `markup`, `css`, `json`, `sql` |
| Shell | `bash`, `sh`, `shell`, `powershell`, `pwsh`, `ps1`, `ps` |
| Compiled languages | `java`, `c`, `cpp`, `c++`, `csharp`, `cs`, `c#` |

Normalize the first whitespace-separated word, case-insensitively. Use a fixed lookup table and explicit grammar imports in dependency order. Treat missing, unsupported and plain-text labels as plain code. Never infer a file path, module name or CSS class from model text. Skip automatic language detection.

## Implementation sequence

### 1. Establish the text contract

- Capture baseline tests for [answer parsing](./src/live/answer.ts) and [Answer.svelte](./src/live/Answer.svelte). Continue to use Marked’s `code` token and `token.text` as the copy source. Marked may normalize line endings and a trailing newline. Test copied text against the existing plain block, never against a reconstructed token stream. Keep **Copy answer**, Markdown export, search, backups and stored messages independent of tokenization.
- Preserve a literal `<think>` inside a fenced code example. The shared `splitThinking` scanner tracks fences in answers and reasoning separately, including list and blockquote prefixes. Keep genuine reasoning out of visible answers and exports.
- Extract the existing block into `src/live/CodeBlock.svelte`. Move the scoped fence, header and scroll-region styles with it. Keep the stable `pre` element, focus behavior, accessible name and touch-sized copy target. [Comparison.svelte](./src/live/Comparison.svelte) already uses the shared answer component.

### 2. Add the local tokenizer

- [codeHighlight.ts](./src/live/codeHighlight.ts) defines the aliases, limits and result validation. [highlightQueue.ts](./src/live/highlightQueue.ts) starts one [worker](./src/live/highlight.worker.ts) when an eligible block approaches the viewport. [tokenize.ts](./src/live/tokenize.ts) imports the Prism setup flags before core so only our message handler processes jobs.
- Flatten nested Prism tokens into a small allowlist of roles and text ranges. Merge adjacent equal roles. Validate ordered, non-overlapping ranges against the original string and render uncovered text literally. Assert that the resulting `code.textContent` equals `token.text`. Reject invalid results. No `{@html}`, `innerHTML`, model-provided styles or remote resources.
- Limit each block to **30,000 UTF-16 code units** and **4,000 segments** including uncolored text. Allow **five seconds** for worker startup and **one second** per active job. On overflow, a blocked worker, a missing asset or a failed grammar, keep plain text and Copy working. Terminate a stalled worker and settle pending jobs.
- Prioritize visible code and discard jobs for offscreen or disposed blocks. Match results to the current block revision, language and setting. Never let late work recolor a different chat or overwrite an active text selection. Defer DOM changes until selection clears. Keep source and token data in memory only for mounted blocks.

### 3. Connect preferences and rendering

- In [AppearancePanel.svelte](./src/live/AppearancePanel.svelte), expose one toggle and a local preview. In [appearance.ts](./src/live/appearance.ts), handle the existing strict version-1 schema explicitly. Accept older records missing just this preference, default it to on and validate new values as booleans. Preserve other settings and unknown-field rejection. Test local restoration, import, export and [backup restore](./src/live/ChatBackups.svelte).
- Keep the existing plain-text streaming path. Highlight only after the stream settles and Markdown is available. A stopped or interrupted response must keep all visible text. Leave incomplete fences plain. Determine closure from the original Markdown and fence delimiters, since a Marked code token alone does not prove that the fence closed. Test backticks, tildes, nested lists and closing delimiters split across network chunks.
- Use an intersection observer to avoid tokenizing a long history all at once. A color change must not re-run inference, refetch the conversation or recreate the worker. If disabled, skip worker creation and grammar downloads.

### 4. Ship and verify

Keep the feature in the live Vite build. Include emitted worker files, grammar chunks and license notices in `dist/`. Check [Vite’s license collector](./vite.config.ts) against the actual installed package. Keep the [single-file preview](./scripts/standalone.mjs) independent. Normal launches must still work with Python alone, without a CDN or runtime npm install.

| Check | Pass condition |
| --- | --- |
| Unit tests | Aliases, grammar dependencies, nested tokens, tabs, blank lines, Unicode and hostile tags preserve text. Unsupported labels and oversized input invoke no tokenizer. |
| Browser tests | Python, SQL and PowerShell show distinct token roles. Copy matches source before and after highlighting. Select text during a delayed job, switch chats, retry, stop, reload and compare answers. No stale updates. |
| Safety and failure | Literal HTML, scripts, event attributes and remote image references remain inert. Block the worker request and simulate a timeout. Reading, scrolling, typing and copying still work. |
| Appearance and accessibility | Check all eight theme combinations, custom accents, forced colors, keyboard scrolling, 200% zoom and 320px mobile layout. Verify a screen reader reads code in sequence. |
| Performance | Retain the [adoption targets](./adoption.md) of ≤200 KiB initial gzip JS, ≤1 s median time to editable composer and ≤100 ms p95 draft update. Compare cold startup, first highlight, 500-turn history and repeated chat switches with highlighting off and on. Report worker and grammar bytes separately. |
| Distribution | Rebuild from the frozen lockfile and a primed local cache. Verify `/`, `/frontend/`, the older bookmark and `/classic/` in a clean checkout. No grammar requests for plain chat or disabled highlighting. |

## Verification record

- All 22 [stream](./scripts/live_stream.test.mjs), [appearance](./scripts/appearance.test.mjs) and [highlighting](./scripts/highlighting.test.mjs) tests passed. The [browser checks](./scripts/check_highlighting.py) covered selection, Copy, hostile markup, comparisons, all eight palettes, interrupted streams, chat switches, settings, backups and worker failures. [Accessibility checks](./scripts/check_accessibility.py) passed with a long Python string at desktop and mobile sizes. Physical device testing, OS zoom and screen reader speech remain manual checks.
- A local Qwen3-1.7B-Q8_0 session produced a Python function that highlighted, copied exactly and reopened after reload. The [gallery script](./scripts/capture_readme.py) uses deterministic examples for the [Python](./docs/images/fieldwork-code.png) and [SQLite](./docs/images/themes/github-copilot-dark.png) screenshots.
- [Build verification](./scripts/check_build.py) reproduced all five distribution files offline with a primed cache and frozen lockfile. The worker includes all grammars in 49,733 bytes, or 18,560 bytes gzipped. The [launcher checks](./scripts/check_rollback.py) covered both Fieldwork paths and the classic fallback.
- In a local [performance run](./scripts/check_performance.py) with headless Edge, startup JavaScript was 125.6 KiB gzipped. Median composer readiness was 457 ms over ten starts. The estimated 95th percentile draft update during streaming was 20.6 ms.
- In a separate 500-turn sample with Python in every reply, Fieldwork mounted 20 blocks and initially sent two to the worker. The first colors appeared about 135 ms after plain text. Ten chat switches took a median of 166 ms with highlighting and 154 ms with it disabled. The enabled session reused one worker. The disabled session started none. These are local observations and can vary by machine.

**Rollback** — Disable the highlighter at the component boundary and continue rendering plain code. Preserve settings, messages and exports. No database migration or model changes are needed.

**Later decision** — If users need color before the full response arrives, prototype completed fences first. Compare a streaming tokenizer only after testing partial Markdown, split reasoning markers, selection stability and large responses. Keep the first release focused on readable, reliable completed code blocks.
