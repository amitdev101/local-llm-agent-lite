# Fieldwork · A quiet workspace for local models

**Revision 11 · Fieldwork is the default browser client**

Fieldwork supports [local syntax highlighting](./code-highlighting-plan.md) in completed replies, chat history and answer comparisons. [Agent mode](./README.md#ask-agent-about-a-project) uses the loaded model to answer project questions and can [propose edits and project checks](./README.md#review-edits-and-checks). Its [integration plan](./agent-plan.md) tracks the next stages. The plan below records the original chat, workspace tools and rollout decisions for stages 1–6.

The [live app](./README.md) is now the default at [`/`](http://127.0.0.1:8000/) and [`/frontend/`](http://127.0.0.1:8000/frontend/). Running `python local_llm_playground/main.py` opens `/frontend/`. The existing `--frontend2` flag remains compatible. Use `--classic` to open the original playground at [`/classic/`](http://127.0.0.1:8000/classic/). Both clients share the same FastAPI server and saved conversations.

The [Stage 6 adoption review](./adoption.md) records the comparison before the default changed. Fieldwork met the three measured performance targets and used more JavaScript heap than the original.

Stage 5 connects the [model, prompt and chat libraries](./README.md#work-with-models-files-and-saved-chats), expanded editor, attachments and search add-ons to the existing playground APIs.

Stage 4 adds editable presets, per-theme custom accents, panel and shortcut preferences, and a validated JSON transfer format. See the [customization guide](./README.md#customize-fieldwork) for controls and the mapping from the original playground.

Stage 2 includes model loading, streamed answers, saved conversations, draft and queue recovery, response controls and all four themes. Stage 3 adds workspace tools, planning, review, undo, branching, comparison, Commands and Focus. The standalone `preview.html` retains the simulated screens.

Build a standalone **Svelte 5 + TypeScript + Vite** client for the existing FastAPI playground. Give the conversation the most space. Keep three facts visible while writing — which model is loaded, how much context remains when known, and whether a response is running. Let people tune the workspace without losing their place.

## Stage 1 · Interactive prototype

Run the standalone fixture with Vite on loopback or double-click the self-contained `preview.html` offline. Label the demo clearly. Use sample conversations, simulated model responses and fictional file changes. Keep all assets local. This stage has no API calls, real workspace access, model loading or backend changes.

| Screen | Interaction to prove |
| --- | --- |
| Chat | Write a follow-up during a simulated response. Distinguish Queue from Stop and return to an unfinished draft. |
| Coding | Read a plan and see the read-only scope beside the composer. |
| Review | Inspect a proposed edit and see how approving or declining changes the simulated result. |
| Settings | Preview appearance changes against a conversation, then apply or cancel. |

These four screens define the prototype. The sections below describe the design goals and acceptance criteria for the live app, which first shipped in stage 2.

## The first conversation

On opening the app, restore the last accessible chat or show a blank page with the question **What would you like to try?** and a composer focused on desktop. Offer two small text actions, **Insert a prompt** and **Open recent**. Hide unavailable actions. If no model is loaded, replace the question with **Choose a local model** and show the picker with Load. Allow drafting during load. If discovery finds no files, explain where GGUF files go and offer **Get models**.

Desktop sketch with the optional inspector open

```text
┌─────────────────────┬────────────────────────────────────────┬────────────────────┐
│ Playground       ◧  │  Writing a parser          Local · Ready│  Response       × │
│ + New chat          │                                        │                    │
│ Search chats        │         Explain this boundary case.    │  This chat         │
│                     │                                        │  System prompt     │
│ Pinned              │  ◆  Qwen                               │  Temperature   0.4 │
│   Model notes       │  The last line can arrive without      │  Thinking      Off │
│                     │  a newline. Keep the unfinished …      │                    │
│ Today               │                                        │  Context           │
│ ▏ Writing a parser  │  Copy   Bookmark   Details             │  2,048 / 8,192     │
│   Benchmark ideas   │                                        │  ▰▰▰▱▱▱▱▱▱▱▱▱      │
│                     │  ┌──────────────────────────────────┐  │                    │
│                     │  │ Ask a follow-up…                 │  │  Loaded settings   │
│ Settings            │  │ +   Qwen ▾    25% used   Tune  ↑ │  │  View details     │
│                     │  └──────────────────────────────────┘  │                    │
└─────────────────────┴────────────────────────────────────────┴────────────────────┘
```

The names and numbers above are examples. Use real model metadata, distinguish estimated counts, and omit unavailable metrics. Clicking **Tune** reveals the inspector. Selecting a pending model shows **Load** and keeps the actual loaded name visible. During generation, Send becomes **Queue prompt** in the running chat. Keep **Stop** separate with a stable target. A quiet **Jump to latest** button appears when the reader scrolls away.

## From chat to a coding workspace

The [Claude Code desktop workflow](https://code.claude.com/docs/en/desktop) separates exploration from editing. The [Codex review pane](https://developers.openai.com/codex/app/review) puts feedback beside the relevant lines. Combine those ideas around one local workflow. **Explore a folder, discuss a plan, review a proposed edit, then compare the result.** Keep plain chat the default. Reveal tool controls when the user chooses a workspace or reopens a chat with tool history.

### A concrete walkthrough

1. Choose **Add → Workspace** and enter a local folder path. Validate it with `POST /api/workspace-tools/folder` and display the resolved location before enabling tools. The composer shows its short name and **Read only**. Reveal the full path on focus or tap. Ask “Where does the parser handle an incomplete line?” File reads appear in one expandable activity row.
2. Choose **/plan**. Insert an editable request for a plan and verification steps. Restrict that send to read-only tools at most. A plan is an ordinary answer the user can quote, edit into a follow-up or branch from. No automatic execution follows.
3. Choose **Ask before changes** and send “Implement step 1.” A proposed edit opens **Review** beside the thread. Keep the last prompt and proposed change visible together. The user can approve this action once or decline it. A note on a line stays in the next draft until explicitly sent.
4. After an edit succeeds, show the result and eligible Undo action. A proposed check gets its own decision. To compare the explanation with another model, load it, choose **Run alternative** on a completed answer and review the settings before starting. Explain that branches share files and cannot isolate changes. Open **Compare** once both answers are complete.

### One layout, three views

Keep the history rail and composer stable. Use the existing inspector for **Tune**, **Activity** and **Review**, showing only relevant tabs. Treat the arrangement as a view preference. Switching views never changes permissions.

```text
  History            Parser follow-up                    Activity   Review
  ───────────────    ────────────────────────────────    ───────────────────────
  Needs approval     You                                 Proposed edit · 1 file
  ▏Parser follow-up  Handle the last line at EOF.        src/parser.py    +1 −1
                                                         ┌─────────────────────
  Pinned             ▸ Read 2 files                      │ 42 − return lines
    Model notes      ◇ Waiting for your decision         │ 42 + return flush()
                        Review proposed edit →           └─────────────────────
  Recent                                                 Add note to draft
    Token budgets    ┌──────────────────────────────┐
                     │ Write a follow-up…           │    [Decline] [Approve once]
                     │ parser ▾   Ask before changes│
                     └──────────────────────────────┘
```

- **Focus** hides both side panels. A persistent return button and keyboard-accessible menu restore the last layout. A pending decision stays visible even in Focus.
- **Review** starts at 44% of the available main area with a 420px minimum. Collapse history first. If less than 480px would remain for chat, use a full-width sheet with a clear Back action. Let users resize by pointer or keyboard and reset the split. Preserve scroll anchors on both sides.
- **Compare** takes the full center after a completed run. Use `GET /api/chats/{chat_id}/compare/{message_id}` for eligible related answers. Align model, settings and timing above each answer. Highlight changed settings, label missing metrics and use a two-tab switcher on phones. Enable Compare only when the server returns alternatives for the same prompt and request ID. Explain an empty result. Comparing never starts inference.

Keep diff backgrounds subtle. Use literal +/− markers, line numbers and text labels alongside color. Default to a unified diff. Offer side-by-side only when both columns fit. Render the server preview verbatim as selectable text if parsing fails. Identify the preview as **Proposed**. A successful tool result can replace the preview in saved history, so never reconstruct a historical Git diff from the model's explanation.

### Navigation and command discovery

- Group chats by **Needs approval**, **Running**, **Pinned** and **Recent** in that order. Show a chat once, preserve its pin and avoid rearranging the focused row during keyboard navigation. Use live activity for approval status. After reload, show only the running state confirmed by the server.
- Offer a visible **Commands** button and Ctrl/Cmd+K when the browser delivers it. Search actions and chat titles. Typing `/` at the start of an empty composer filters the same action registry. Start with `/model`, `/tune`, `/plan`, `/compare` and `/focus`. Each action declares its availability, label and keyboard hint. Escape closes the menu and restores the draft. Preserve literal slash text unless a suggestion is selected.
- Add **Quote selection** for answers and **Add note to draft** for proposed lines. Include the file, hunk or line, and quoted text in an editable draft. Preserve prior draft content. Notes do not alter the pending proposal. Offer **Decline and revise** to reject it and return focus to the draft after confirmation from the server.
- Let users pin two frequent composer actions and choose whether successful reads collapse. Keep model identity, access scope, approval requests and Stop visible regardless of customization. Exclude workspace paths and permissions from saved layouts.

## Visual direction · Default (Fieldwork)

- Use a warm paper canvas, ink text, a deep green action color and a small custom folded-page mark. Reserve filled accent for the primary action. A tinted row and slim rule identify the current chat. Keep assistant prose directly on the canvas and give user prompts a soft, right-aligned surface. Use borders sparingly and reserve shadows for floating layers.
- Set body copy in locally bundled Source Sans 3 at 16px/1.65, with system sans fallbacks. Use Source Serif 4 for the opening question at 32px and optional reading mode. Use the system monospace stack at 14px for code and tabular numerals for metrics. Include font licenses and load the serif face on demand. Use one local SVG icon family with 18px icons and accessible button labels.
- Use a 4px spacing unit, 24px between turns, 12px control radii and an 18px composer radius. Keep prose near 68ch. Give code blocks a language label, Copy action and their own horizontal scroll. Let wide tables scroll inside the message.
- Fade menus in over 120ms. Disable transitions for reduced motion. Never animate individual tokens. Reserve space for status changes and keep the composer stable when details expand.

| Available width | Layout behavior |
| --- | --- |
| 1200px and up | 248px history rail, flexible center, optional 304px inspector. Collapse either side independently. |
| 800–1199px | History collapses to a 56px strip. Inspector overlays the right edge. |
| Below 800px | One column, 16px gutters, history and tuning in separate modal sheets. Show model and Send first. Move secondary actions into More. |

Use dynamic viewport height, safe-area padding and a scrollable transcript between header and composer. Cap composer growth at one third of the viewport before internal scrolling. On phones, avoid opening the keyboard on initial load. Keep the focused control visible at 200% zoom.

## Appearance is a feature

The prototype offers **Default** (the original Fieldwork design), **ChatGPT**, **Claude** and **GitHub Copilot**. Each theme has its own accent choice. Light, dark and system mode, layout and text size are shared. Use the palette button or Settings to preview, apply, cancel or reset appearance without interrupting a reply.

Keep **Balanced** as the standard layout. Offer **Reading** (serif prose, 60ch, generous spacing) and **Workbench** (sans, 80ch, compact controls, metrics visible) as editable starting points. Keep the same component tree, keyboard order and action names across presets.

| Semantic role | Light | Dark | Minimum measured contrast, light / dark |
| --- | --- | --- | --- |
| Canvas | `#F6F5EF` | `#141917` | — |
| Surface | `#FFFFFF` | `#1D2521` | — |
| Text | `#202820` | `#EDF4EF` | 13.87 / 14.03 |
| Secondary text | `#58665E` | `#A6B8AF` | 5.53 / 7.54 |
| Accent and outer focus ring | `#116B57` | `#83DEBD` | 5.89 / 9.82 |
| Text on accent | `#FFFFFF` | `#10261E` | 6.43 / 9.98 |
| Essential control outline | `#79867E` | `#758B80` | 3.48 / 4.30 |

Ratios use WCAG relative luminance against the less favorable of canvas and surface, except for text on accent. Use a surface-colored gap around focused filled buttons. Verify final rendered states separately, including selection, links, disabled controls, syntax colors, warnings and errors. Pair status color with text and an icon.

**Settings → Appearance** shows a live sample with a user prompt, answer, code, focus ring and Send button. Preview changes in the workspace with Apply, Cancel and Reset. Provide controls for mode, accent, typeface, text size (14–22px), line spacing, reading width, density, corners, side panels and metric visibility. Compact mode retains 44px touch targets on touch devices.

1. Resolve built-in defaults → preset → mode → validated overrides → system accessibility preferences. Use CSS custom properties for semantic roles and scoped component CSS for layout. Apply the saved mode before first paint and follow OS changes only in system mode.
2. Save a versioned record under `playground.frontend2.appearance.v1` on Apply. Keep preferences browser-local. Recover from corrupt or blocked storage with defaults and a visible persistence notice. Leave existing theme keys untouched.
3. Export only appearance values. Import bounded JSON with a schema version, allowlisted enums, numeric ranges and hex accents. Reject arbitrary CSS, markup, URLs and unknown fields. Check both modes for readable accent pairs before applying. Explain failures and offer a safe swatch. Never export chat data, paths or tool permissions with a theme.
4. Follow the [theme mapping](./README.md#bring-over-an-existing-theme) when importing compatible preferences by explicit opt-in. Document unsupported selectors and position overrides. Keep [classic themes](../docs/themes.md) available at `/classic/`.

## Technology decision

| Choice | Reason and trade-off |
| --- | --- |
| Svelte 5, strict TypeScript | Component-local markup, style and reactive state suit a changing message row. Maintaining two clients requires testing both against the shared API. |
| Vite and pnpm | The [build](./vite.config.ts) produces static files that FastAPI serves directly. [Pinned dependencies](./package.json) and the [lockfile](./pnpm-lock.yaml) support reproducible builds. |
| Bits UI and native HTML | Use unstyled primitives for dialogs, menus and popovers. Use native buttons, inputs and textareas elsewhere. Own the appearance and verify keyboard behavior. |
| CSS variables and scoped styles | A small semantic palette supports live changes without rebuilding. Centralize shared states to prevent component drift. |
| Fetch, readable streams and typed modules | FastAPI already handles routing, inference and storage. A single-page client can use those contracts directly. Keep parsing independent of the UI. |
| Node test runner and Python Playwright | Test stream and preference logic in isolation, then exercise the mounted build with simulated inference. |

Fieldwork talks to the [FastAPI backend](../backend.py) over HTTP and reads [shared prompt presets](../frontendStandalone/presets.json) at build time. The [classic controller](../frontendStandalone/app.js) remains separate. The measurements compare the two complete clients, including how much of a long conversation each renders.

### Source layout

```text
frontend/
  index.html             entry and early appearance initialization
  preview.html           self-contained stage 1 demo
  vite.config.ts         /frontend/ base, development proxies and demo mode
  src/
    main.ts              production entry
    live/                Live.svelte, API, chat state, tools, appearance and libraries
    demo.ts              simulated app entry using App.svelte and fixtures.ts
    themes.css           shared theme styles
  scripts/               tests, benchmarks, screenshots and demo packaging
  dist/                  production files served by FastAPI
```

**Deployment.** Vite proxies API and classic playground requests to the local Python server during development. FastAPI serves the included production build at `/` and mounts only `dist/` at `/frontend/`. Keep API paths root-relative and chat selection in the URL fragment. The [startup helper](../playground_startup.py) reuses a working Python environment or installs missing dependencies in `local_llm_playground/.venv`. If Fieldwork assets are incomplete, it tries a frozen pnpm install and build via pnpm or npx. If that fails, the classic app remains available at `/` and `/classic/`. See [development and recovery](./README.md#development).

## State ownership

Create one instance of each module per app. Components subscribe to the values they display. Route every send path through the runtime coordinator, including shortcuts, queued prompts, retries, plans and alternatives. Capture the originating chat and draft revision before awaiting network calls.

| Module | Owns | Lifetime |
| --- | --- | --- |
| Runtime | Loaded model, pending load, preview scheduling, active request, stream reader and cancellation | One tab, reconciled with server status |
| Conversations | Chat index, messages, branch relationships, selected chat, scroll anchors and expanded sections | Server history with tab-local view state |
| Composer | Text, draft revision, pending attachments, plan intent, per-chat response edits and queue | Persist text and settings across refresh. Keep queues in this tab. |
| Workspace | Validated folder, access level, pending decisions, tool activity and review selection | Grants live in memory per chat. Saved activity is history only. |
| Appearance | Mode, tokens, presets, split widths and unsaved preview | Browser-local applied values and in-memory preview |
| Preferences | Shortcuts, library items and response defaults | Browser-local shortcuts and library. Change server defaults only on explicit save. |

Use versioned keys under `playground.frontend2.`. Store draft text and unsent response edits in localStorage by chat ID, including a distinct `new` entry. Save on input with a short debounce and flush on navigation or page hide. Move the matching draft to the created chat, clearing only the submitted revision after acceptance. Keep later typing intact. On permanent deletion, remove that chat's local records. Do not overwrite the original UI's keys.

Restore a saved planning draft with its read-only restriction. If attachments cannot be restored, name the missing items and require reattachment or explicit removal before sending. Never persist grants, approval tokens or file handles. If storage fails, retain state in memory and show **Keep this tab open or copy your draft**. If another tab changed the same draft, offer both versions before overwriting local edits.

## Behavior that must survive the redesign

| Area | Contract and handling |
| --- | --- |
| Startup | Read `/api/status`, `/api/models`, `/api/settings` and `/api/chats`. Render independent errors with Retry. Match the [classic startup behavior](../frontendStandalone/app.js#L1179) by auto-loading only a discovered saved model when status is `not_loaded` and `auto_load_suppressed` is false. Use `loaded_settings` for active values and mark unapplied changes as requiring reload. |
| Model | Use `POST /api/model/load` and `/api/model/unload`. Refresh status through transitions. Preserve drafts after failure, idle unload and model changes. When the selected path differs from the loaded one, show **Load** and block generation, including shortcuts, retries and branches. Pending GPU or context edits for the same model show **Reload** and leave loaded values in effect. |
| Conversation | Create via `POST /api/chats`, open via `GET /api/chats/{chat_id}`. Restore the matching draft and preferences. Ignore stale navigation responses and protect typing during startup. |
| Context | Debounce `POST /api/context-preview` when idle. Show estimated prompt tokens, context size, tool tokens and trimming. The prompt estimate already includes tool tokens. Label cached estimates during generation. Defer finer category breakdowns until the API provides them. |
| Send | Capture a stable `request_id`, `expected_model_path`, message and settings for `POST /api/chats/{chat_id}/generate`. Allow one server-wide generation. After a 409 refresh status, retain the draft and show the server reason. |
| Stream | Decode UTF-8 incrementally as `application/x-ndjson`. Buffer incomplete lines and handle a final unterminated line. Process `start`, `token`, `context_trimmed`, `tool_activity` and `tool_wait`, then `done`, `stopped` or `error`. Reconcile with saved messages on completion or unexpected EOF. |
| Stop and recovery | Stop uses global `POST /api/generation/stop`. Scope the control to the active conversation and label background activity with a return link. Refresh `active_chat_id` before stopping and cancel the action if it changed or is empty. Confirm termination from the stream or history. Deduplicate replay by chat and message ID. |

Keep the stream reader outside the transcript component so navigation cannot redirect tokens into another chat. Batch visible updates once per animation frame and flush on terminal events. Show plain text while streaming, then render safe Markdown with raw HTML disabled, sanitized links and lazy code highlighting. Block automatic remote image loads. Never use model output as an instruction to grant tool access.

From stage 2, [separate model reasoning](../frontendStandalone/app.js#L653) before rendering. Buffer partial `<think>` and `</think>` tags across chunks. Keep reasoning in a collapsed section and preserve the reader's expansion choice. If a stream ends inside that section, keep the unfinished trace there. Use only the answer's original Markdown for Copy, comparison and Markdown export, including after reopening the chat.

Follow [existing keyboard and draft behavior](../docs/usability.md). Respect IME composition, Enter preference, Shift+Enter, Ctrl/Cmd+Shift+X and Escape. Restore focus after dialogs close. Announce start, stop, errors and completion through a polite status region without reading every token. Keep text selection and scroll position stable while the user reads earlier turns.

### Send, preview and queue coordination

The [preview](../backend.py#L1274) and [generation](../backend.py#L1291) handlers compete for the same nonblocking lock. Even a preview can make [status](../backend.py#L290) report `generating` without an active chat.

1. Allow at most one preview in flight. Key it by draft revision, chat, model and options. Discard stale results. Show Stop only for a confirmed active chat.
2. On Send, reserve the submission immediately, cancel scheduled previews and wait for the current preview to finish. Aborting a browser request cannot guarantee the server released the lock. Suppress previews until the run ends or submission fails.
3. Recheck model, chat, access and pending decisions before dispatch. If a preview stalls, offer Cancel send and preserve the draft. On a busy response refresh status and show a retry action. Never automatically repeat a submission whose outcome is unknown.
4. During a live response, Enter follows the configured send shortcut and queues a follow-up only in the running chat. In other chats keep drafting enabled and link back to the active run. The send shortcut must never invoke Stop. Keep Ctrl/Cmd+Shift+X as the dedicated stop shortcut.

Match the [existing queue and prompt sets](./README.md#work-with-models-files-and-saved-chats). Store ordered per-chat items in sessionStorage with a stable request ID, typed text, attachment context, separate optional `web_query`, expected model, response settings and any plan restriction. Show Edit, Move, Remove and a clear reason when paused. Freeze submitted items until reconciled. Run prompt sets through the same queue.

Advance only when a completed **assistant** reply matches the chat and request ID. A saved user message can itself be marked complete before inference starts. Pause on Stop, failure, refresh, disconnect, model mismatch or loss of access. Reconcile submitted IDs with history before Resume. Require a fresh decision for queued workspace or web actions at dispatch. Store only a requirement for access, never a grant. When the user declines, leave the item paused for editing or removal.

### Response actions and consent

| User action | Required behavior |
| --- | --- |
| Retry interrupted answer | Fetch the latest chat first. If already complete, display the saved answer. Otherwise retry only the latest unchanged failed, stopped or interrupted turn with its original ID and saved options. Preserve partial answers and unrelated drafts. |
| Resume unanswered prompt | If the [last saved user turn](../backend.py#L1319) has no assistant response, wait for idle and refetch the chat. If still unanswered, offer **Resume** on the user message with the saved request ID, settings and fresh consent. Stay in that chat even if branch creation succeeded before generation failed. |
| Continue | Enable only on the [latest completed answer](../frontendStandalone/app.js#L739) in an active, idle chat. Recheck the last message ID before appending a visible `Continue.` as a new request. If the conversation advanced, refresh it instead. Keep the current draft separate. |
| Regenerate | Branch from a completed assistant message in an active chat. Omit both `message` and `response_settings` to keep the original prompt and options. |
| Run alternative | Select the loaded model first. Branch from the comparison group's original answer with `message_id` and a complete snapshot of the desired `response_settings`. Omit `message` even if unchanged text is available. |
| Edit prompt | Branch with the revised `message`. The server assigns a new request ID, so this answer is outside the original comparison group. Offer Retry for an incomplete response. |
| Compare | Read saved alternatives only. Show **Run alternative** separately when no matching answer exists. Use each response's stored metrics for model identity and show Unknown if missing. |

For all branches, call [POST /api/chats/{chat_id}/branch](../backend.py#L1013) with the completed assistant ID. Then send the returned final user request to the new chat's generate endpoint with the actual loaded model as `expected_model_path`. Do not append a second user message or mint a client ID. If generation fails, resume in that branch.

**Keep alternatives together.** The [comparison endpoint](../backend.py#L1057) matches prompt and request ID and lists direct children. For **Run alternative**, use the returned `original.chat_id` and `original.message_id` as the [classic UI does](../frontendStandalone/conversation-tools.js#L272). If B is an alternative to A, starting C from B's comparison still creates C under A. Refetch Compare after completion. For older nested branches, show the group returned by the server without promising a complete tree.

Comparison cards expose the saved query but omit workspace activity. Fetch individual chats by card ID to show observed calls from the matching messages. Label unavailable permissions and folder details **Unknown**. A missing tool call cannot establish that access was disabled.

**Keep search separate.** For an opted-in search, [capture the custom query or plain typed text](../frontendStandalone/addons.js#L301) before [attaching file contents](../frontendStandalone/app.js#L236). Never derive a query from the assembled model message or chat history. Preserve the exact query through edits, refresh and queue recovery unless explicitly revised. Show the query and configured search destination before dispatch.

The [retry handler](../backend.py#L1317) restores a saved `web_query` even when the client omits it. Require **Search again** before Retry or Resume, including chats created in the classic playground. If declined, do not submit the same ID. Offer an editable new prompt with search off and wait for explicit Send. The branch endpoint drops the source query.

### Workspace permissions and recovery

Map the composer to [workspace tools](../workspace_tools.py) explicitly. **Chat** omits `tool_access`. **Read only** sends the selected path with `allow_changes: false`. **Ask before changes** sets it to true and lets the server request individual approvals for edits and checks. Show that reads can occur without further prompts. Keep web search a separate opt-in.

Resolve access by the originating chat ID at dispatch. Transfer a new-chat grant only to the chat created for that draft. Clear grants on reload, folder replacement and permanent deletion. Start each branch without grants. Returning to another chat restores only its own in-memory selection.

Represent **/plan** with a visible draft flag, independent of the editable prompt text. Enforce its read-only ceiling in the shared request builder. Before sending, persist only the restriction by chat and request ID so replacing a draft cannot lift it. Require an explicit exit from planning and a new request for changes.

[Saved requests](../backend.py#L1347) omit tool access and plan intent. Default every Retry and Resume to tools off, including when the chat currently has a grant. Require fresh authorization to send tools. Honor known plan restrictions and limit retries with unknown intent to read-only at most. Never infer access from chat history.

| Event | UI response |
| --- | --- |
| Live tool activity | Update one row per chat, run and activity ID. Group consecutive successful reads. Keep failures and pending decisions expanded. Treat `tool_wait` as a heartbeat with no additional row or announcement. |
| Approval requested | Show the exact server preview and action target. For checks, show the check details. The server allows 120 seconds. Label any local countdown approximate. Never auto-approve. Avoid stealing focus from another chat. |
| Decision submitted | Send `{ approved: boolean }` once to `POST /api/chats/{chat_id}/tool-approval/{identifier}`. Disable duplicate clicks. Show Approved separately from execution success. On 409 mark the decision stale. On uncertain delivery wait for activity or reconcile with history. |
| Disconnected or expired | Disable stale controls. Explain that live approvals cannot be resumed from saved history. Show timeout, conflict, cancellation or denial when reported. Never turn replayed activity into a new approval request. |
| Undo | Offer only for server-marked eligible edits while idle. Confirm the target and call `POST /api/chats/{chat_id}/tool-undo/{identifier}`. Refresh history and show server conflicts without suggesting the file was restored. |

**Defer until backend support exists.** Durable projects, parallel inference, isolated worktrees, a repository-wide changes browser, persistent inline review threads and reconnectable approvals each need additional server contracts. Keep them outside preview scope. The current review unit is a single proposed tool action.

## Delivery and acceptance

1. **Prove the design.** Exercise the four prototype screens above with empty, loading, ready, streaming, failed and very long chat fixtures. Review light and dark captures at 360, 820 and 1440px. Check 320px reflow, zoom, keyboard and reduced motion. Reject clipped actions or page-level horizontal scrolling.
2. **Prove a real conversation.** Mount the production build. Discover and load a model, send, queue, switch chats during streaming, stop, recover and reopen. Include draft persistence, separate reasoning, search retry consent for existing chats and basic appearance switching. Use temporary chats and a fake model in automation. Smoke-test one local GGUF manually before release. Confirm the classic route still passes its checks.
3. **Prove the coding workflow.** Add Commands, Focus, read-only planning, Activity, Review and Compare. Test the walkthrough with a temporary workspace and fake model. Cover a denied check, expired approval, duplicate click, changed file, disconnect, undo conflict and keyboard-only mobile review. Verify that declining leaves files untouched and a branch inherits no grants.
4. **Complete customization.** Deliver all presets, preview, persistence, import and export. Switch mode mid-response with an open details section and unsent draft. Verify focus, scroll, selection, draft and stream survive. Test invalid imports, storage failures and accessible color combinations.
5. **Close feature gaps.** Track each feature against the [playground README](../README.md) and its scripts. Cover search, pins, bookmarks, archive and trash, branches and comparison, backup and restore, profiles, prompts, expanded editor, reasoning, usage, attachments, model guidance and downloads, search add-ons, workspace approval and undo. Preserve explicit consent and show when a feature contacts an external service. Keep a visible link to the classic UI.
6. **Review for adoption.** Compare both clients on the same machine, browser, fake stream and transcript. Record initial compressed JS, time to usable composer, input delay, long tasks and memory after repeated chat switches. Investigate regressions, review accessibility, reproduce the build and test switching back to `/classic/` with shared history intact.

### Regression tests required before each stage ships

| Stage | Exercise | Pass condition |
| --- | --- | --- |
| 1 | Try the four screens in Vite, then open `preview.html` offline with no server | Both versions support the same sample interactions. The offline copy needs no network, model or workspace. |
| 2 | Delay context preview and press Enter twice | One generation starts after preview releases the lock. Preview alone never shows Stop. A busy second tab cannot erase the draft. |
| 2 | Open an interrupted search from the original UI, then decline Retry | No generation or search occurs. Confirming a later retry shows the original query. Recovering an already completed answer makes no external request. |
| 2 | Type in two chats and New chat. Refresh, then block storage | Drafts and preferences restore separately. Failed writes produce a warning and typing still works. |
| 2 | Reorder three queued prompts, stop mid-run, refresh and change model | Queue stays paused. Resume requires the captured model. Reconciliation skips completed IDs and never duplicates a saved user prompt. |
| 2 | Manually unload a model, then reopen Fieldwork | Suppression is respected. When auto-load is eligible, restore the saved model without overwriting newly typed text. |
| 2 | Select B with A loaded. Press Enter, try Retry, then reselect A and edit GPU settings | No generation or branch starts while B awaits Load. Pending GPU settings for A leave its running values in effect. |
| 2 | Reload after the server saves a user prompt but before the assistant starts | Resume reuses the saved ID once. A user record alone never advances the queue. |
| 2 | Split reasoning tags across chunks. Stop inside a trace, reopen and copy | Reasoning stays separate throughout. Copy returns only the answer. Repeat with a completed trace. |
| 2 | Advance the chat in a second tab before pressing Continue | The stale action refreshes history without sending. Only the latest completed answer in an idle active chat allows Continue. |
| 3 | Authorize folder A, switch to chat B, branch and reload | No request from B or the new branch carries A's grant. Reload clears access. A deliberate new-chat grant transfers only once. |
| 3 | Select /plan while changes are enabled, edit the prompt and queue it | Preview and generation omit tools or send read-only access. Neither the editor nor the queue silently elevates access. |
| 3 | Interrupt a plan before any tool call. Replace the draft, refresh and select another folder | Retry inherits no grant. Fresh authorization cannot exceed read-only. Missing historical access appears as Unknown. |
| 3 | Run an unchanged alternative, edit a prompt, then try a stopped answer | Only the unchanged pair compares. The edit gets a distinct ID. The stopped answer offers Retry. No branch duplicates a user turn. |
| 3 | Create B from A, then run C from B's comparison. Reload between branch creation and generation | Resume finishes C in the same branch. Compare from each answer shows A with B and C as alternatives, with reasoning excluded. |
| 4 | Import a malformed theme, cancel a valid preview and switch OS mode | Previous applied settings survive. Only system mode follows the OS. No permissions or paths appear in exported preferences. |
| 5 | Run a prompt set with shared fields and interrupt it | The set uses the normal queue. The remaining items retain order and settings and wait for explicit Resume. |
| 5 | Attach a file containing a unique test phrase. Try blank and custom web queries through queue edits, refresh and Resume | Only the confirmed plain query reaches the mock search service. File contents and previous messages stay local. |
| 6 | Open 500 turns, prepend earlier messages, switch chats, jump to an old search result, change themes and export | The reading position and draft survive. Search can reach unmounted messages. Markdown contains all 500 answers. |
| 6 | Delay a chat response across a switch and return. Close Get models before its first poll completes. | The earlier request leaves the newer chat and draft unchanged. The closed dialog does not resume polling. |
| 6 | Traverse the transcript and controls by keyboard, then use narrow touch and forced-color layouts | Focus remains visible. Users can skip the transcript, scroll tables and code, and reach Send, Stop and Pin. |
| 6 | Rebuild from a frozen dependency cache and test default, `--frontend2` and `--classic` launches with and without a usable build | Distribution bytes match. Fieldwork opens by default when available. The classic app and the saved conversation remain available after fallback. |

### Performance budgets

The [Stage 6 measurements](./measurements/2026-12-17.json) record hardware, browser version, build hash and fixture seed. Retain the following targets for future builds and compare both clients over loopback with the same scripted model and transcript.

- Keep initial JavaScript at or below 200 KiB gzip. Count all chunks needed to type the first prompt. Load review, highlighting and advanced settings on demand.
- Across ten cold starts, target a median of 1 second or less from navigation to an editable composer, independent of model readiness.
- With 500 saved turns and a 30-token-per-second fixture, measure 100 keystrokes. Target a 95th percentile of 100ms or less from keydown to the next painted draft update.
- After 20 chat switches, check for duplicate readers, listeners and retained transcripts. Require one reader per live generation and no callbacks from disposed views. Record memory trends with the same browser tooling for both clients.

If a budget is missed, record the trace and cause before release. Revisit targets only with recorded measurements.

**Stage 4 review.** The [appearance checks](./scripts/check_appearance.py) covered the four sections at 320px and 1440px, including live changes during generation, custom accent validation, selection and focus recovery, OS mode changes and pinned shortcuts. Exported settings were checked with a private draft and an authorized temporary workspace. The JSON excluded both. The [schema tests](./scripts/appearance.test.mjs) cover malformed records, transfer limits, color pairs and upgrades. Stage 6 extends coverage to long conversations and accessibility.

### Stage 5 review

| Workflow | Evidence from isolated browser checks |
| --- | --- |
| Model discovery and download | [Model checks](./scripts/check_models.py) use a local Hub fixture to verify the catalog, hardware settings, idle timer, pinned revision, pause, byte-range resume, cancellation and selection without loading. |
| Profiles and reusable prompts | [Prompt checks](./scripts/check_prompts.py) cover shared fields, literal substitutions, saved settings, interrupted sets, queue order, reload and preservation of the source draft. |
| Attachments and search | [File checks](./scripts/check_files.py) cover separate file and search payloads, paused queue edits, missing attachments, page ranges, Office extraction requests, context preview and explicit consent. A changed search destination blocks dispatch. The service and document extractors use test doubles. |
| History, management and export | [Library checks](./scripts/check_library.py) cover message navigation, dates and model filters, bookmarks, branches, Markdown, usage, archive, undo, Trash, concurrent restoration, backup merge and optional browser data. |
| Existing chat, tools and themes | [Live](./scripts/check_live.py), [coding](./scripts/check_coding.py) and [appearance](./scripts/check_appearance.py) keep the core stream, workspace approval, undo, comparison, focus and theme workflows under test. |

The local server still chooses the final search URL from shared configuration. The client checks it again after confirmation, but the API has no atomic destination check. A live download, an actual SearXNG installation and third-party document converters remain outside the automated checks.

### Stage 6 review

| Check | Result on the measured Windows and Edge configuration |
| --- | --- |
| [Performance](./scripts/check_performance.py) | 123.3 KiB gzip startup JavaScript. Median composer readiness was 274.3 ms over ten starts. The 95th percentile input timing estimate was 20.4 ms during streaming. |
| [History](./scripts/check_history.py) | The newest 40 messages render first. Earlier and newer pages, direct search jumps, draft recovery and full-history export passed on 500 turns. |
| [Memory](./scripts/check_memory.py) | One stream reader and 51 event listeners after 20 switches. Fieldwork used 7.18 MiB of JS heap compared with 3.83 MiB in the original. A separate check found zero retained message elements after leaving the long chat. |
| [Accessibility](./scripts/check_accessibility.py) | Keyboard navigation, selected contrast checks for eight theme and mode combinations, reduced motion, forced colors and narrow touch layouts passed. |
| [Build](./scripts/check_build.py) and [rollback](./scripts/check_rollback.py) | A clean offline install reproduced all four distribution files. Launcher and saved-history checks passed with complete, incomplete and absent builds. |

**Follow-up after adoption.** Gather feedback on paged history, custom themes and syntax highlighting. Check real screen reader output, physical mobile keyboards and OS zoom, and review the extra heap use over longer sessions. The [fallback instructions](./adoption.md#build-and-fallback) explain how to return to the classic client.

### Later design experiments

Evaluate browser-local project labels without granting folder access, an **@** picker for already attached context, and additional Graphite, Paper, Midnight and Studio presets after the core workflows pass. Keep file discovery, durable shared projects and finer token accounting dependent on explicit API support. Use the same design tokens and permission rules for every layout.

### Foundation review

| Finding | Decision or test required |
| --- | --- |
| A second UI can drift from the Python API. | Derive request fixtures from the backend and validate stream events separately. Test split Unicode, multiple lines per chunk, malformed events, missing terminal events and completed replay. |
| Stop acts on the whole runtime. | Test two tabs and stale status. A status check cannot eliminate a race. If strict ownership is required, add a server-side conditional stop keyed to the generation before promising it. |
| Denser layouts can hide essential actions. | Put Send, Stop and loaded model first. Test long filenames, a software keyboard and a wide code block together. |
| The current docs describe different theme counts. | Use live controls and fixtures for the parity inventory. Include Playground and the three named alternatives from the README. |
| Appearance and streaming can interfere. | Change tokens in place. Keep message identities stable. Profile a 500-turn fixture while switching themes and typing. |
| New dependencies can compromise offline use. | Run a clean build and launch with Node absent at runtime. Block external requests and verify chat, fonts, icons and settings work locally. |

**Stage 2 review.** The [browser checks](./scripts/check_live.py) exercise the mounted production app against FastAPI with temporary data. The real-model smoke test loaded Qwen3-1.7B-Q8_0, sent a prompt, verified a completed reply and reopened it after reload. Stop is still global. Require a generation-specific server contract before claiming isolated cancellation.

**Stage 3 review.** The [coding checks](./scripts/check_coding.py) passed with real backend tools, a scripted model and disposable project files. Coverage includes read-only plans across edits and reloads, keyboard review on mobile, duplicate and expired approval attempts, file conflicts, undo, disconnects and comparison recovery. Qwen3-1.7B-Q8_0 also called `read_file` and answered a question about a temporary Python file correctly. Live review uses a unified diff and a resizable panel or mobile sheet. The comparison dialog groups matching answers. Saved tool activity cannot restore workspace permissions. Personalizing commands and expanding the available layouts remain for Stage 4.

## Research notes

- [Svelte overview](https://svelte.dev/docs/svelte/overview) and [Bits UI introduction](https://www.bits-ui.com/docs/introduction) inform the component model and choice of unstyled controls.
- [Vite production builds](https://vite.dev/guide/build) explains static output and the public base path for a nested deployment.
- [Design Tokens Format Module](https://www.w3.org/community/reports/design-tokens/CG-FINAL-format-20251028/) informs named values and aliases. The small user preference file is an application-specific format.
- [WCAG 2.2 quick reference](https://www.w3.org/WAI/WCAG22/quickref/) guides contrast, reflow, focus and keyboard checks. Target AA with at least 4.5× contrast for normal text and 3× for essential control boundaries.
