# Fieldwork Agent · Browser integration plan

**Revision 4 · Stages 1–3 complete.** [Try Agent in Fieldwork](./README.md#ask-agent-about-a-project) or see the [local model pilot](#stage-3-local-model-pilot). The browser uses the [controller adapter](../agent_runtime.py) and [Agent service](../agent_http.py) with the model already loaded in the playground. Stages 4 and 5 cover reviewed changes, recovery and release checks.

**Current limits.** Agent can list, search and read files. Answers require evidence from a complete `read_file` result. Search helps locate the file. Each run uses the visible task, the loaded model's context size, up to eight steps, a 1,024-token output budget per step and a 120-second deadline. The provider measures text tokens and estimates template framing. Agent does not yet report usage metrics or inherit Chat sampling overrides. Editing and running checks remain outside Agent mode.

Run the isolated tests from the repository root.

```powershell
& '.\.venv\Scripts\python.exe' -B -m unittest discover -s local_llm_playground/tests -p 'test_agent*.py'
```

**First deliverable.** A user selects a project, asks a local model a question, opens the exact lines behind its answer and returns to Chat with the same model loaded. The first browser build has read-only access. Editing, running checks and recovery each have separate acceptance tests.

[First implementation](#first-implementation) · [Browser experience](#browser-experience) · [Runtime](#runtime) · [HTTP and streaming](#http-and-streaming) · [Delivery and verification](#delivery-and-verification)

## What we are integrating

Use [SingleModelAgent](../../single_model_agent/agent.py) from the [single-model package](../../single_model_agent/README.md) directly in [FastAPI](../backend.py). The controller already decides the next action, validates tool calls, observes results and checks completion. Keep [its CLI](../../single_model_agent/main.py) and the original [myllm.py](../../myllm.py) independent. No terminal process, terminal emulation or second model load is needed.

| Composer choice | What Send does | Access |
| --- | --- | --- |
| Chat | Keep the current streaming conversation and optional [workspace tools](../workspace_tools.py). | Existing user selection. No folder by default. |
| Plan | Keep the `/plan` draft and the current generation path. Allow the user to edit the instructions. | Read-only when a folder is connected. |
| Agent | Run the controller against one explicit task. Show its steps and cite evidence from this run. | Checked folder required. Initially limited to listing, searching and reading files. |

The existing workspace path already shares the agent's parser, storage and registry. It has its own six-call loop. Each submission uses exactly one loop. Keep [the classic client](../frontendStandalone/) at `/classic/` on its current API. Preserve the [chat design](./plan.md) and [adoption checks](./adoption.md).

## First implementation

The [controller](../tests/test_agent_controller.py) and [runtime tests](../tests/test_agent_runtime.py) exercise a temporary project, a fake model that speaks the controller's [text protocol](../../single_model_agent/protocol.py), and the real controller and read tools. The following question illustrates the acceptance criteria.

> Where does this project validate a model path, and which error code does it return for a missing file?

Put a randomly generated error code on a known line of `src/model_loader.py`. Keep the value and path out of the question. Include a similarly named decoy file. Capture the starting file hashes.

1. Have the fake model try a premature answer, then search for the validation code and read the matching lines. Require a correction for a fabricated reference. Exercise both `FINAL` and `finish`.
2. Accept only an answer with evidence from this run. Assert the exact generated value, relative path and line range in the result. The browser test will also open that reference. A citation verifies the source location. The fixture also tests whether the answer is correct.
3. In separate runs, request an edit, a check and a protected file. Assert zero writes, zero check launches, unchanged project hashes and no protected content in the response or logs.
4. Stop during startup, inference and search. Follow each healthy run with ordinary chat on the same model instance. Test a stuck native worker separately and require a clear reload message.

The [browser check](./scripts/check_agent.py) asks about `loader.py` explicitly, withholds the error code, verifies that the linked range includes line 3 and opens the corresponding excerpt. Finding an unnamed file in a larger project remains a separate model quality check.

### Controller design

| Original behavior | Read-only adaptation |
| --- | --- |
| [`SingleModelAgent.__init__`](../../single_model_agent/agent.py) accepts a provider but creates a new workspace with only its data root protected. | Accept an optional prevalidated `Workspace` and server-owned policy. Keep CLI defaults. The browser factory must always supply the borrowed provider and the workspace from `resolve_workspace(path, tool_protected_paths())`. |
| `run()` clears cancellation, guesses requirements from keywords and allocates its own run ID. | Accept a fresh run context with a reserved ID, cancellation event and explicit `TaskRequirements` for `read_only` with `requires_workspace_evidence=True`. Pass the reserved ID to `EventStore`. Never clear a stop already requested for this run. |
| [The system prompt](../../single_model_agent/prompts.py) advertises edits and checks, and uses an edit example. Startup and status can scan for build profiles. | Show only `list_files`, `search`, `read_file` and the `finish` control action. Give a read example. Skip build discovery in read-only runs. Enforce the allowlist before risk evaluation, preview, execution and any resumed action. Keep resume and undo disabled in this build. |
| `_record_result()` tracks successful tool names. Even an empty search can return `OK`. | Add structured evidence to [`ToolResult.metadata`](../../single_model_agent/tools.py). Pass the candidate answer into the completion check for both final-answer paths. A successful listing or an empty result cannot satisfy the evidence rule. |

### Verified sources

For each qualifying file read, assign a short reference such as `[E1]` to the **complete lines actually shown to the model**. Record the run, action ID, canonical workspace-relative path, line interval and content fingerprint. Give the model the reference alongside the excerpt. Exclude missing, partial, redacted, truncated and empty lines. Search can guide a narrower read.

Resolve references against this run's evidence. Reject unknown or absent references and request correction within the remaining step budget. If the file changed, refresh the evidence or report a conflict. Render the verified path and line range from server data. Never turn arbitrary model text into a file operation. A task with insufficient evidence ends with an explanation and no success claim.

## Browser experience

```text
  Chats           Locate model validation                Local · Ready
  ───────────     ──────────────────────────────        ───────────────────────
  New chat        Where is the model path checked?      Activity · Step 3 of 8
  Pinned                                                ✓ Search for is_file
  Recent          The loader checks the path before     ✓ Read model_loader.py
                  opening the model. [E1]                 Lines 7–9

                  [src/model_loader.py · 7–9]           7  if not path.is_file():
                                                        8      raise ModelError(
                  [Chat] [Plan] [Agent]                 9          "MODEL_MISSING")
                  [my-project · Read only] [Qwen3]
                  [Ask about this project…       Send]
```

1. **Connect.** In [Live.svelte](./src/live/Live.svelte), place the mode control beside the model picker. Reuse [Workspace.svelte](./src/live/Workspace.svelte) and **Check folder**. Show the resolved folder, model and access level. Offer **Choose folder** or **Load model** when needed. A previous Chat grant to ask before changes cannot upgrade Agent.
2. **Prepare.** Keep mode on the active draft. **Start from plan** copies the chosen plan into an editable Agent draft and waits for Send. Initially send only the visible task and reviewed model settings. Exclude hidden history, inherited system prompts, attachments, web search and prompt sets. Keep incompatible draft content intact and explain how to continue in Chat.
3. **Run.** In [chat.svelte.ts](./src/live/chat.svelte.ts), snapshot the task and identities at Send. Bypass ordinary context preview, queueing, Retry and Continue. If busy or a queue is pending, preserve the draft and explain the conflict. Show the phase, elapsed time, step budget and **Stop** immediately. Switching chats keeps the run with its original thread. Show a way back to it.
4. **Inspect.** Reuse [ActivityPanel.svelte](./src/live/ActivityPanel.svelte) and [activity state](./src/live/activity.svelte.ts). Group successful reads. Keep failures and pending decisions visible. Selecting a reference opens its exact action and read-only excerpt, with line numbers. Use [CodeBlock.svelte](./src/live/CodeBlock.svelte) for recognized code, respecting the highlighting preference. Keep logs as plain text. Use the existing review sheet on mobile and restore focus on close.
5. **Finish.** Render the accepted answer through [Answer.svelte](./src/live/Answer.svelte). Save a compact source list and outcome. After reload, show the recorded location. Reopening file contents requires fresh access and a matching fingerprint. Offer **Back to Chat** and **Edit task**. Neither resubmits a run.

Preserve drafts, selections and scroll position through theme changes. Announce phases and decisions once. Keep keyboard access, reduced motion, forced colors, all four themes in light and dark mode, and widths down to 320px in the acceptance suite.

## Runtime

```text
Fieldwork → FastAPI → ModelRuntime.generation_lock
                         ├─ Chat or Plan → existing generate handler
                         └─ Agent → SingleModelAgent.run() on one controller thread
                                      ├─ provider → loaded ProcessModel
                                      ├─ policy → protected Workspace → ToolRegistry
                                      └─ typed observer → bounded queue → NDJSON
```

**One owner.** Add `agent_runtime.py` and `agent_provider.py` beside [backend.py](../backend.py). Keep FastAPI imports out of the agent package. Acquire the generation lock once, nonblocking, for the entire run. Under the reservation recheck active chat, model instance, settings and folder identity. Set the active chat and run atomically. Coordinate competing Chat, context preview, load, unload, idle unload, undo, deletion and visibility changes with the same reservation. Keep status and Stop responsive.

**One model.** The [borrowed provider](../agent_provider.py) implements [`ModelProvider`](../../single_model_agent/provider.py) over the loaded [`ProcessModel`](../model_worker.py). The worker supplies model metadata when it becomes ready. Read-only Agent requests `enable_thinking=false` when the loaded template exposes that option. Other templates keep their defaults. Chat retains its own thinking settings. The adapter's `close()` releases per-run resources only.

**Bounded work.** Trial a limit of eight model steps, counting repairs. Set a run deadline and bound each response by the remaining context and a configured output limit. Check the actual prompt budget after compaction, and stop with a useful error if it cannot fit. Track cumulative usage separately from current context occupancy. Prune protected directories before traversal, validate resolved link targets, check cancellation during long reads and searches, and treat file contents as untrusted data.

**Cancellation.** Only the thread consuming the model stream may advance or close its iterator. `cancel_current()` signals cancellation. The reader closes the iterator and drains the worker's `stop` / `done` exchange. If a native receive or tokenization stalls, a watchdog rechecks the run and worker identity before terminating that worker after a bounded grace period. Mark the model as requiring reload. A late watchdog must never terminate a replacement worker.

**Finalization.** Check cancellation after inference, tool execution and approval waits and before accepting an answer. On Stop, disconnect or shutdown, wake blocked producers and waiters. Stop any active check. A server-owned finalizer handles disconnects even before the first stream yield. Join the controller, persist the outcome, clear ownership and release the reservation once. On persistence failure, release safely, report failure and reconcile the recorded run on restart. Never emit success before durable completion.

## HTTP and streaming

Fieldwork uses dedicated Agent routes because an older `/generate` handler could ignore a `mode` field. Chat and Plan keep their existing payloads. The version 1 routes are registered in [backend.py](../backend.py).

| Request | Contract |
| --- | --- |
| `GET /api/status` | Advertise versioned `agent` capabilities, supported actions, active mode and a model instance ID that changes on every successful load. Hide Agent on older servers. Never silently retry through Chat. |
| `POST /api/chats/{chat_id}/agent/grants` | On explicit Send, validate the checked path again. Bind a short-lived, single-use grant to the chat, resolved root, [workspace identity](../../single_model_agent/storage.py), read access and model instance. A folder check alone grants no execution rights. |
| `POST /api/chats/{chat_id}/agent/runs` | Require a fresh `request_id`, visible `task`, expected model path and instance ID, and the grant. Use a strict schema. Reject incompatible fields, busy state, stale access and changed models before inference. Stream NDJSON. |
| `GET /api/chats/{chat_id}/agent/requests/{request_id}` | Reconcile a lost response using a bounded status and saved message ID. Never return a grant or control token. |
| `POST /api/chats/{chat_id}/agent/runs/{run_id}/stop` | Require the initiating page's run token. Signal the matching run only. While Agent owns the runtime, return HTTP 409 from global `/api/generation/stop` before setting its cancellation event. |

Validate loopback Host and allowed local Origin on Agent mutations and require JSON. Issue unpredictable credentials. Keep grant and run token in page memory only, carry them outside URLs, redact them from logs and errors, and expire them on use or termination as appropriate. The browser and server share a local trust boundary. This does not isolate the host from arbitrary local processes.

### Stage 2 wire format

The version 1 contract uses the prefix `/api/chats/{chat_id}/agent`. All request bodies use JSON with a strict field list.

| Endpoint | Fields |
| --- | --- |
| `GET /api/status` (absolute) | Add `agent: {version: 1, access: "read", model_instance_id: string or null, active_run_id: string or null}`. Retain `active_chat_id`. |
| `POST /grants` | Send `{path, expected_model_path, model_instance_id}`. Receive `{grant}`. |
| `POST /runs` | Send `{request_id, task, expected_model_path, model_instance_id, grant}`. Receive NDJSON. A duplicate returns 409. Reconcile by request ID without acquiring new authority. |
| `GET /requests/{request_id}` | Receive `{status, run_id, message_id}` or 404. Status is `running`, `complete`, `interrupted` or `error`. Refresh the chat for the saved outcome. |
| `POST /runs/{run_id}/stop` | Send `{control_token}`. Receive `{stopping: true}`. |

Each event carries a string `run_id` and a `type`. The remaining fields follow this sequence.

1. `start` carries `message_id` and `control_token`.
2. `agent_step` carries integer `step`, integer `max_steps` and string `phase`. A `tool_activity` carries string `id`, `name`, `status` and optional `target` and `output` strings. Status is `running`, `OK`, `FAILED`, `REJECTED` or `CANCELLED`. A `tool_wait` heartbeat has no extra fields.
3. `done` carries `answer`, `references` and `metrics`. A `stopped` record carries `metrics`. An `error` carries `message` and `code`. Metrics may be null.

Each reference has a string `id` such as `E1`, a string `action_id` matching a successful read, a relative `path`, and positive integer `start_line` and `end_line`. Persist `mode: "agent"` and `run_id` on both messages. The assistant also carries `references` and `tool_activity` without live output. The client keeps bounded excerpts only during the session.

### Run identity and event order

- Reserve the request, run and assistant message IDs **before** inference or tool use. Within a chat, duplicate request IDs return 409. The browser checks the original outcome through the request lookup endpoint. Ordinary Chat Retry and alternative answers cannot restart an Agent task.
- Send `start` with run and message IDs and a private control token before inference. Before `start`, Stop cancels pending work with an `AbortController` and server disconnect detection. If `start` races with Stop, immediately request scoped cancellation. Never use the global Stop fallback.
- Add a typed observer at the controller's step, action and result boundaries. Send `agent_step`, `tool_activity` and `tool_wait` heartbeats with stable run and action identity. Coalesce repeated progress under backpressure. Preserve decisions and the terminal outcome. Raw response callbacks can contain tool syntax, reasoning or rejected drafts. Keep them off the wire.
- Extend [api.ts](./src/live/api.ts) with a separate Agent event decoder sharing the existing UTF-8 line reader. Validate ordering, IDs, field limits and exactly one terminal record. On malformed data or early EOF, reconcile by request ID. Never dispatch the task again automatically.

| Controller state | Saved assistant status | Terminal record |
| --- | --- | --- |
| `COMPLETED` | `complete` | `done` with accepted answer, verified references and `metrics: null` |
| `INTERRUPTED` | `interrupted` | `stopped` when connected. The transcript distinguishes a user stop from an interruption. |
| `FAILED`, `CONFLICT` or deadline reached | `error` | `error` with code `agent_failed`, `conflict` or `timeout` and a safe explanation |

### History and recovery

Keep chat history as the visible record. Persist the mode, run ID, bounded action summaries, source locations, accepted answer, outcome and usage. Keep live excerpts out of saved activity by default. The answer itself may quote project text. Update `chat_view`, branch copying, search, Markdown export and backup validation together. Branches and restored backups retain display data only. Never recover authority from copied IDs, imported settings or a deleted chat's history.

Keep private [event records and checkpoints](../../single_model_agent/storage.py) under `local_llm_playground/data/agent/`, separate from CLI sessions. Use a browser-specific storage policy. Avoid raw prompt archives, model responses, unbounded file contents, credentials and live tokens. Keep checkpoints and internal records out of HTTP exports. Define cleanup on permanent deletion. On startup reconcile missing transcript and usage entries once by stable IDs. Mark unfinished runs interrupted and require fresh access after reload.

## Changes and checks in later releases

**Approval boundary.** The current [CLI approval prompt](../../single_model_agent/main.py) returns `True` before asking the user. Keep its factory outside the browser path. Inject a browser-owned decision handler in ask mode. A missing handler or decision must deny the operation. Keep trusted automation, arbitrary shell commands, dependency installation and background replay out of scope.

1. **Review one action.** Add a typed proposal containing chat, run, action ID, fingerprint, workspace identity and expected file state. Keep the existing CLI callback compatible. Bind each decision to the run token and exact proposal. Reject stale, duplicate and mismatched decisions. Offer **Decline** and **Approve once**. Closing the panel, pressing Enter or reaching the two-minute timeout never grants approval.
2. **Commit the reviewed bytes.** Build preview and execution from one immutable change. Show the full relative path, diff, file creation, newline differences and missing final newline. Reject an incomplete preview. Recheck paths, hashes, permission and cancellation immediately before writing. On drift, show **Conflict** and require a new review.
3. **Run a registered check.** Show its [profile](../../single_model_agent/build_profiles.py), execution mode, working directory, executable and arguments when applicable. Explain that project code can have host-side effects beyond the workspace. Bound output while collecting it. Show duration, exit status, truncation and checks skipped or failed. Stop must interrupt a running check or a pending review.
4. **Recover deliberately.** Show applied edits even after interruption. **Undo latest edit** requires fresh access, the exact newest eligible checkpoint ID, and verified current and backup hashes. Replaying an undo cannot advance to another edit. Undo covers tracked edits only. **Review and resume** starts a linked run after rechecking the same folder, model and file state. Reconcile interrupted writes, preserve undone edits, invalidate stale evidence and seek fresh approval for outstanding actions.

## Delivery and verification

| Stage | Deliverable | Required evidence |
| --- | --- | --- |
| 1 · Controller and provider | Implement the [first test](#first-implementation), policy hooks, source validation and borrowed provider. | Premature and invented answers rejected. Verified result accepted. No writes or checks. Stop races covered. One healthy model remains usable. |
| 2 · Read-only browser | Dedicated endpoints, scoped Stop, mode picker, evidence links, history and recovery after disconnect. | Double Send, stale tabs, blocked paths, old backend, same-path reload, malformed streams, full queues and shutdown cannot duplicate work or strand the model lock. |
| 3 · Local model pilot | Compare read-only behavior across local models. | Try Qwen3-1.7B-Q8_0 first, then an LFM3 model to exercise different thinking controls. Require a real read, the exact hidden code, the correct source link, the saved answer after reload and a follow-up Chat turn on the same worker. Record settings, timings, memory and failures for each model. |
| 4 · Reviewed changes | Gate edits and checks separately. | Review one patch and one check. Decline, timeout, cancellation, wrong tab, file drift, missing approval and replay execute no unauthorized action. Failed checks stay visible. |
| 5 · Recovery and release | Guarded undo and explicit resume, updated guides and screenshots. | Recover after one of two edits without repeating it. Block external changes and repeated undo. Verify CLI, classic, all themes, keyboard, mobile and screen reader behavior. |

**Stage 2 verification.** [Agent browser tests](./scripts/check_agent.py) passed with the scripted provider and Qwen3-1.7B-Q8_0 in disposable projects. Both runs checked the hidden code, linked excerpt at 320 and 1440 pixels, saved answer after reload, unchanged project and follow-up Chat on the same worker. The scripted run also checked scoped Stop, duplicate requests, a lost final record and an older backend.

### Stage 3 local model pilot

All three GGUFs passed the same [browser walkthrough](./scripts/check_agent.py). Each read `loader.py` once, returned a randomly generated error code and cited a range containing line 3. The test opened the excerpt at both widths, reloaded the saved answer and sent an ordinary Chat message on the same worker. The project files stayed unchanged.

| Model | Agent temperature | Load | Agent | Steps | Follow-up Chat | Chat thinking | Peak worker memory |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| Qwen3-1.7B-Q8_0 | 0.6 | 5.25 s | 20.17 s | 2 | 5.56 s | Off | 2,111 MiB |
| LFM3-1.7B-Q4_K_M | 0.2 | 8.59 s | 14.59 s | 2 | 40.89 s | On | 1,938 MiB |
| LFM3-1.7B-Q6_K | 0.2 | 4.81 s | 25.88 s | 3 | 33.64 s | On | 1,569 MiB |

**How to read the results.** Each row represents one successful run on Windows 11 with a 2,048-token context, two CPU threads, zero GPU layers and a 1,024-token limit per Agent step. The runner used Python 3.12.14, llama-cpp-python 0.3.37+llamacpp.b12387 and headless Edge. Load includes interacting with the model picker. Agent and Chat times run from Send to the completed turn in Fieldwork. Peak memory is the Windows model process's peak working set across load, Agent and Chat. Browser memory and the initial copy of the GGUF are excluded. System load and sampling vary. These observations do not establish a speed or memory ranking. The prompt names the file and requests a citation, so file discovery in a large project remains untested here.

**Failures that changed the implementation**

- Qwen3 read the file but ran out of time on step two with template defaults (120.64 s). The user prompt no longer needs a model-specific thinking directive. Agent now requests the template switch for short tool calls, and deadline expiry produces a distinct error.
- LFM3 Q6_K produced malformed tool output twice (21.83 s). Neither response executed. On a format retry, the controller now asks for one JSON object and validates it through the existing parser, read-only policy and citation checks. The successful run used one retry.

The [test commands](./README.md#agent-verification) emit `PILOT_REPORT` JSON with the stage reached, timings and worker settings for each native run. The report excludes prompts, excerpts and access credentials.

Before release, run the [Agent stream tests](./scripts/agent_stream.test.mjs), [backend recovery tests](../tests/test_recovery.py), [live chat](./scripts/check_live.py), [coding checks](./scripts/check_coding.py) and [launcher checks](./scripts/check_rollback.py) against a clean checkout.

**Rollback.** Disable the affected capability on the server, interrupt active work safely and preserve readable history. Keep Chat, Plan, classic, checkpoints and manually approved edits available. Disabling Agent never reverts project files automatically.
