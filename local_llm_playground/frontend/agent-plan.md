# Fieldwork Agent · Browser integration plan

**Status** — Proposed for 0.3.0. The folder migration is complete. Agent mode has not shipped.

**First milestone** — In a temporary project, ask a local GGUF model “Where does the app validate a model path?” Show the files it inspected, answer with a verifiable reference, then switch back to normal chat without reloading the model. Stop must work before the first token, during a tool call and while waiting for review.

## 1. Product decisions

Fieldwork will use [SingleModelAgent](../../single_model_agent/agent.py) directly. It already has a provider interface, a multi-step controller, tool validation, verification requirements and checkpoints. Its CLI remains a separate consumer. Keep [myllm.py](../../myllm.py) available as the original terminal agent. Neither terminal entry point needs to be launched from a browser.

| Surface | What it owns |
| --- | --- |
| [frontend](./README.md) | Default Svelte client at `/` and `/frontend/`. All new agent UX goes here. |
| [frontendStandalone](../frontendStandalone/) | Classic client at `/classic/`. Keep its current chat and workspace tools working. |
| [FastAPI](../backend.py) | Model ownership, session authorization, request identity, cancellation and chat persistence. |
| [Single-model core](../../single_model_agent/README.md) | Controller loop, prompt protocol, validation, tool execution, run evidence and recovery. |

The previous [chat design](./plan.md) and [adoption review](./adoption.md) remain the regression baseline. Today's [workspace integration](../workspace_tools.py) already reuses the agent's parser, storage and tool registry. Its six-call loop and the full agent loop are separate execution paths. Dispatch a request to exactly one.

### Modes and permissions

| Composer choice | What happens on Send | Maximum authority |
| --- | --- | --- |
| Chat | Current streaming conversation. Existing workspace tools remain available by explicit selection. | Unchanged. No workspace by default. |
| Plan | Use today's read-only `/plan` behavior. Summarize relevant files, proposed steps, open questions and checks. | List, search and read within the selected folder. |
| Agent | Run a bounded multi-step task with visible actions and evidence. Require a checked folder and a loaded model. | Start read-only. **Ask before changes** permits individual proposals. |

Mode and permission are independent. **Start from plan** copies the selected plan to an editable draft. It never submits the draft or grants write access. Keep the terminal's trusted-auto feature outside the first browser release. No arbitrary shell input, background task replay, repository dependency installation or second inference process.

For a question about project code, explicitly require file evidence in the browser task requirements. The controller’s keyword heuristics can treat a question as ordinary conversation. Verify each cited path and line range against a successful read or search from this run. If a requested edit or check is blocked by read-only access, explain the missing permission immediately and leave the task unsent or blocked.

## 2. Browser experience

Keep the chat transcript central. Add the mode picker beside the model control and show a compact workspace chip with the resolved project name and access level. The existing **Activity** view opens automatically when the user has a decision to make.

```text
  Chats          Fix the CSV importer                Local · Ready
  ───────────    ──────────────────────────────────  ───────────────────
  New chat       Ignore blank rows and run tests.    Review · 1 file
  Pinned                                             src/importer.py
  Recent         ✓ Read src/importer.py              − rows.append(row)
                 ✓ Read tests/test_importer.py        + if any(row):
                 ◉ Waiting for approval               +     rows.append(row)

                 [Chat] [Plan] [Agent]                [Decline] [Approve once]
                 [sales-tools · Ask before changes]  Activity | Changes | Output
                 [Message…                   Stop]
```

1. **Connect.** Reuse **+ → Workspace → Check folder**. Show the resolved path, loaded model and permission before the first task. Offer **Choose folder** or **Load model** in place when either is missing.
2. **Follow progress.** Show the current step, elapsed time and status. Collapse successful reads into a count with expandable paths. Keep errors, changes and pending decisions visible. Browsing another chat never transfers authority.
3. **Review.** Show the exact relative path and full diff for edits. For a check, show its registered profile, executable, arguments, working directory and possible effects. Declining an action gives a clear outcome. No implicit approval on Enter, closing a panel or timeout.
4. **Inspect output.** Offer a read-only, selectable log with duration, exit code and a visible truncation notice. Keep focus stable and pause automatic scrolling when the user scrolls up. Treat tool output as plain text.
5. **Finish.** Summarize changed files, passed and failed checks, checks never run, and any unresolved conflicts. Keep **Undo latest edit** beside the eligible checkpoint. A stopped task may already have changed files.

Use [Live.svelte](./src/live/Live.svelte), [Workspace.svelte](./src/live/Workspace.svelte), [ActivityPanel.svelte](./src/live/ActivityPanel.svelte) and [activity state](./src/live/activity.svelte.ts). On small screens, use a single review sheet with an accessible close action and restore focus to the opener. Preserve drafts and transcript position across theme changes. Verify Default, ChatGPT, Claude and GitHub Copilot in both color modes. Announce phase changes to assistive technology without reading each output line aloud.

## 3. One model and one active run

```text
 Fieldwork → FastAPI generate → shared runtime reservation
                                  ├─ Chat / Plan → existing pipeline
                                  └─ Agent → SingleModelAgent.run()
                                             ├─ provider adapter → ProcessModel
                                             ├─ validated workspace → ToolRegistry
                                             └─ structured events → queue → NDJSON
```

**Proposed files** — Add `agent_runtime.py` and `agent_provider.py` beside [backend.py](../backend.py). Keep HTTP, browser state and FastAPI imports out of the single-model package.

- Acquire `ModelRuntime.generation_lock` once for the entire run. Check the selected chat, folder, `expected_model_path` and loaded settings under that lock. Bind the run to the active model instance and set `active_chat_id`. Competing chat, load, unload, idle unload and undo operations must respect that reservation.
- Inject an implementation of [ModelProvider](../../single_model_agent/provider.py) into the controller. Borrow [ProcessModel](../model_worker.py) from the runtime. Return a small validated model profile on worker readiness instead of the current empty payload. Map streaming chunks, sampling, context and model-specific thinking controls explicitly. Report unsupported features accurately. Use the controller's text protocol for the first version.
- Close each completion iterator and drain its stop handshake. Closing the adapter releases only its per-run resources. Report total usage across steps separately from the current context window. Do not imply that unsupported model settings took effect.
- Run the synchronous controller on one worker thread with a bounded event queue. Waiting for a human must leave the HTTP server responsive. Bound output and coalesce progress without dropping decisions or the final outcome.
- Add an optional typed observer to the controller. Emit step, tool, check output and decision records at their source. The current `approval_callback(call, preview, risk)` omits the controller’s fingerprint and expected file state. Pass both in a structured proposal before waiting for the decision. Keep the existing callback for CLI consumers. Do not scrape terminal text or forward raw event logs.
- Stop, disconnect and shutdown signal both the controller and the model, wake approval waiters, interrupt checks and wait for worker exit before releasing the lock. Guard against `run()` clearing a cancellation issued during startup. If native inference remains blocked, the runtime owns termination and reports that the model needs reloading.

## 4. Browser contract and recovery

Extend the existing `POST /api/chats/{chat_id}/generate` contract. An omitted mode keeps existing clients on their current path. Require an updated backend capability flag before enabling Agent, so a newer client cannot silently fall back to ordinary chat on an older server.

| Proposed contract | Behavior |
| --- | --- |
| Request | Explicit `mode: "agent"`, user message, fresh request ID, expected model path and validated workspace access. Reject incompatible web search, queued execution and unreviewed imported instructions in the first release. |
| Start | One `start` record with message and run IDs. Duplicate submissions with the same request ID reconcile against the saved run. They never start another edit. Reject reuse with different inputs. |
| Progress | Reuse `tool_activity`, stable action IDs and `tool_wait`. Add a typed `agent_step` for phase and step counts. Update [api.ts](./src/live/api.ts) and the consumer together. Handle partial UTF-8, multiple lines and invalid ordering. |
| Answer | Only a controller-accepted answer becomes assistant text. Show structured progress during inference. Raw `response` callbacks may contain proposed tool syntax, invalid replies or retries. Never present them as a completed answer. |
| End | Persist once and release resources before the terminal record. Map completed to `done`, interrupted to `stopped`, failed and conflict to `error` with distinct codes. On disconnect, save the interrupted state even if no record can be delivered. |
| Controls | Bind approval and undo to the chat, run and action. Stop an agent through a run-scoped operation that checks ownership. While an agent is active, reject the global `/api/generation/stop` request with HTTP 409. Keep its current behavior for ordinary generation. |

### The browser owns the decision

**Release blocker** — [The CLI approval function](../../single_model_agent/main.py) currently returns `True` before its interactive prompt. Do not call the CLI factory from the server. Build the agent directly in ask mode, inject a browser approval callback, and test that a missing decision denies execution. Track the CLI issue separately.

1. Reuse [resolve_workspace](../workspace_tools.py) and `tool_protected_paths()`. Pass the validated workspace into the controller instead of reconstructing a less restrictive one. Enforce allowed tools on the server, including during resume. Read-only blocks edits and checks even if the model asks for them. Dry-run alone does not enforce this policy.
2. For an edit or check, pause the controller before execution. Present an immutable preview with an action fingerprint, workspace identity and expected file state. Block oversized edits that cannot be reviewed in full. Permit only registered check profiles. A check can change files and must be reviewed too.
3. Bind each decision to the initiating tab, chat, run, action and fingerprint. Issue an unpredictable per-run token on start, retain it only in the initiating page’s memory, and require it on approval and Stop. Cookies alone are shared across tabs. Validate the local origin, never log or persist the token, and expire it on disconnect or completion. Reject stale, duplicate, mismatched or replayed requests. Each approval expires after two minutes.
4. Revalidate paths, hashes, grant and cancellation just before execution. On drift, show **Conflict** and request a new review. If Stop arrives during approval, report interruption. A denial, timeout or failed check must never be presented as success.

### Durable state

- Keep the existing chat history as the user-visible record. Store a bounded summary of the run, final status, changed paths and check evidence. Persist the private [event store and checkpoints](../../single_model_agent/storage.py) under `local_llm_playground/data/agent/`, separate from CLI sessions. Do not expose raw events, credentials, internal prompts, snapshot files or live grants through HTTP, backups or exports.
- Record the relationship between chat, request, message, run, canonical workspace and model on the server. Validate identifiers against that mapping before reading any file. Rehydrate only eligible prior conversation turns. Preserve compatibility with existing chat reconstruction, search, backup validation and branch creation.
- On reload, reconcile history and clear access. If interrupted, offer **Review and resume** only after reselecting the same folder and model. Recheck changed files and obtain fresh approval for any pending action. Resume starts a new linked run. A normal Retry must never repeat completed edits.
- [ToolRegistry.undo](../../single_model_agent/tools.py) operates on the newest eligible edit in a run. Show exactly that checkpoint, verify the current file hash and refuse undo on external changes. Do not map every historic action to a single run-level undo button.

## 5. Delivery and acceptance

Keep Agent behind a capability flag until the review and recovery paths pass. The milestones below are implementation tasks, not claims about current behavior.

| Stage | Deliverable | Evidence required to proceed |
| --- | --- | --- |
| 1 · Adapter | Inject the shared provider and protected workspace into a read-only agent. Use a scripted model and a disposable project. | One GGUF worker, one active run. Reject a premature answer and a made-up citation. Accept a verified path and line. Edit and check requests leave the project unchanged. Chat still works afterward. |
| 2 · Browser | Mode picker, workspace guard, progress, Stop and final answer. | Split stream records, invalid model actions, duplicate submissions, stale tabs and cancellation before first token all resolve without a stuck lock or duplicate turn. |
| 3 · Review | Edit proposals, complete diffs, one-time decisions, typed check activity and bounded output. | Approve one patch and one check. Decline, timeout, stop, changed file, path escape and wrong-session tests execute no unauthorized action. A failed check is visible. |
| 4 · Recovery | Run history, checkpoint review, guarded undo, crash reconciliation and explicit resume. | Restart after one of two edits. No repeat write. The correct checkpoint can be undone. External changes block undo. Imported history grants no permissions. |
| 5 · Release | All themes, keyboard and narrow-screen review, real local model trials and updated guides. | Show a real read, approved change, verification result and undo in a throwaway project. Record model, settings, memory and outcomes. Document failed trials. Confirm classic and CLI regression tests pass. |

**Test map** — Extend [backend recovery tests](../tests/test_recovery.py) with a separate agent suite using fake providers and isolated data. Add controller tests for approval races, protected paths and cancellation. Extend [stream tests](./scripts/live_stream.test.mjs) and [browser coding checks](./scripts/check_coding.py) with scripted text actions for the agent protocol. Run [launch and rollback checks](./scripts/check_rollback.py) and [live chat checks](./scripts/check_live.py) against a clean staged checkout. Test 320px and desktop widths, keyboard-only review, reduced motion and a screen reader.

**Rollback** — Disable the Agent capability, interrupt active work safely and leave saved summaries readable. Keep normal chat, Plan, classic, checkpoints and manually approved changes available. Disabling the feature never reverts project files automatically.
