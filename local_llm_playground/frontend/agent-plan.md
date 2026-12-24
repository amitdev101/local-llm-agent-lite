# Fieldwork Agent · Browser integration plan

**Revision 13 · 24 December 2026.** Stages 1–5 and [Stage 6A](#stage-6-small-model-reliability) have working implementations. Stage 6B verifies numbered and whole-file literal lookups. Verified creation, stages 6C–6E and release verification remain open. The [backend plan](../../single_model_agent/PLAN.md#review-and-next-steps-for-small-local-models) owns the completion rules and evaluation.

[Try Agent in Fieldwork](./README.md#ask-agent-about-a-project) or see the [local model pilot](#stage-3-local-model-pilot). The browser uses the [controller adapter](../agent_runtime.py) and [Agent service](../agent_http.py) with the model already loaded in the playground. [Edit and check reviews](./README.md#review-edits-and-checks) are opt-in. [Review changes](./README.md#recover-an-agent-edit) covers undo and explicit resume for the latest edit-enabled Agent turn.

**Current limits.** Agent starts read-only. Answers require a complete read of the cited range and verified reference or a completed, approved action. Each run uses the visible task, the loaded model's context size, up to eight steps, a 1,024-token output budget per step and a 120-second deadline. Each review has its own 120-second window and pauses the run deadline. Agent does not yet report usage metrics or inherit Chat sampling overrides.

Run the isolated tests from the repository root.

```powershell
& '.\.venv\Scripts\python.exe' -B -m unittest discover -s local_llm_playground/tests -p 'test_agent*.py'
```

## Stage 6 small-model reliability

**Stage 6A implemented.** An approved `notes.txt` write succeeded on the first step,
yet the chat ended in an evidence error four model calls later. The browser now
reports verified edits alongside the actual stopping reason and avoids refilling
a task after a possible side effect. Direct completion for verified edits remains planned for 6B.
The [backend plan](../../single_model_agent/PLAN.md#delivery-order)
defines the sequence and the [test plan](../../single_model_agent/STAGE_6_EVALUATION.md)
defines the release checks.

### What the user sees

Put the confirmed result first in the reply. Follow with the remaining work and the
reason it stopped. Include one relevant next action when available. Keep technical
details in **Activity**. Never infer progress from a spinner, model statement or approval.

| Situation | Example reply or status | Available next action |
| --- | --- | --- |
| Edits are disabled | “Creating `helloworld.py` needs edit review. Your task is still in the composer.” | Open workspace permissions. Keep the task editable and require an explicit Send. |
| Only an empty file was requested | “Created `notes.txt` (empty file).” | **Review changes** when eligible. No model summary. |
| Generated source was saved | “Created `helloworld.py` from the approved source. Execution was not checked.” | Inspect the edit. Never imply that the program ran. |
| Requested output cannot be demonstrated | “I can save `hello.py`. No registered check can show its output.” | Explain this before the user approves. If saved, report that the output remains unverified. |
| Compile failed after editing | “Updated `parser.py`. The Python compilation check failed.” | Open the check in **Activity**. Keep the edit available for review. |
| Compilation passed but the requested reproduction is unavailable | “Updated `parser.py`. Compilation passed. I couldn’t verify whether the reported crash is fixed.” | Show the check result and the missing reproduction separately. |
| The user asks to report conflicting values | “`answer.txt` gives two values for `error_code`, E731 on line 1 and E856 on line 3.” | Cite both lines. This is a complete answer to the conflict question. |
| The user asks which conflicting value is active | “I found two values for `error_code`. I couldn’t verify which takes priority.” | Name the missing setting or precedence rule. Keep the task editable. |
| Two sources disagree and the active setting is missing | “The loaders return different codes. I couldn’t verify which loader is active.” | Identify the missing setting. Offer **Edit task** to supply it. |
| Stopped after the first edit | “Stopped. Updated `first.py` before stopping.” | Inspect the original run before offering **Review and resume**. |
| Existing target or stale preview | “`notes.txt` already exists. The create was skipped.” | **Edit task** for a fresh request. Never offer automatic replacement. |
| Second invalid proposal before any effect | “The model proposed a different file twice. No files were changed.” | **Edit task**. Show the rejected step in **Activity**. |
| Task exceeds available context | “Please choose a smaller section of `report.md` so I can include the relevant lines.” | Keep the draft if no action ran. Suggest a range when known. |
| Connection lost after approval | “Checking whether the edit was applied…” | Look up the request. If its state stays unknown, offer inspection and keep replay disabled. |

**One ordinary create, end to end.** For “create a python helloworld.py file”, keep the
filename visible during preparation. Present one full source preview with **Approve once**
and **Decline**. A successful approval response means the decision was received. Show
“Created” only after the verified result. Preserve the same statement after reload.
A request for an empty file uses the same controls and explicitly displays zero bytes.
Ambiguous instructions should produce one focused question with the original draft
available to edit. The composer never decides which requirements are satisfied.

### 6A · Keep the transcript and Activity consistent

Reuse the [version 1 stream](#agent-wire-format). Derive the visible result from the
saved outcome and matching successful activities. Preserve required review and evidence
events under backpressure. A missing or invalid sequence triggers reconciliation.

| Saved status and final event | Rendering rule |
| --- | --- |
| `complete` and `done` | Require verified reads for cited answers or a successful reviewed action. The controller checks all requirements. The browser still enforces approval and reference ordering. |
| `error` and `error` | Give the specific safe reason with any verified work. This includes a failed required check or a timeout after an edit. |
| `interrupted` and `stopped` when connected | Preserve Stop or interruption. Render the confirmed paths from matched activity and refresh the saved turn. The stopped event carries no answer. |
| Running, unknown or missing final record | Show pending or uncertain state. Reconcile once by the original request identity and refresh the saved message. Provide an explicit refresh if still active. |

Follow the [claim verification rules](../../single_model_agent/PLAN.md#verify-claims-before-answering).
Use plain language to distinguish an observation, a supported inference and an open
question. A source link identifies the lines used. It does not certify the entire answer.
If a required conclusion remains unknown, use the existing safe error summary with the
confirmed facts and specific missing evidence. Version 1 errors carry no reference array.
Keep matching reads in **Activity** and never invent a clickable citation.
For a supported answer about an active loader, preserve both the selection and the
return-line references after reload. If the selection changes before completion,
withhold the stale conclusion even when the model cites only the unchanged loader.

Keep partial progress within these statuses. A stopped reply can name the paths in
successful activity. Leave out pending filenames when the saved record lacks them.
A request for clarification with no accepted evidence uses a safe, editable error
message in version 1. Do not invent a citation or successful action to send `done`.
Send only negotiated fields to the
[strict parser](./src/live/api.ts). If a later feature needs structured pending steps,
negotiate a protocol revision and update history, validation and tests together.
Older clients must continue to read the bounded saved summary. Deduplicate progress
by run and action ID. Do not render the same edit twice when history replaces live data.

### 6B–6D · Drafts, approvals and recovery

- In [chat state](./src/live/chat.svelte.ts), preserve text typed while a run is active.
  Restore an unchanged cleared draft only after a confirmed failure with no side effects.
  A committed or uncertain edit, or a check that may have run, requires inspection first.
  **Edit task** starts a fresh request. It never reuses a grant, decision or control token.
- Show **Review changes** only on the latest recoverable turn. Under fresh access, show
  what is verified, undone or in conflict. Offer **Review and resume** only when the
  server permits it for that exact version. A restored or copied chat is display-only.
  If a file now differs, preserve the historical result and explain the current conflict.
- While correcting a proposal, use one short status such as “Checking the requested
  filename”. Keep rejected raw responses out of chat. Show “1 of 2 files updated” only
  when the total is known. Keep “Step 5 of 8” for the generation budget in **Activity**.
  Never count a local preview as a model call or create a fictitious step zero.
- Keep focus on the user's current control until review needs attention. Announce each
  change once and restore focus on dismissal. Enter, Escape, closing the panel and
  expiry must never approve. Distinguish stopped, failed and pending states in text.

### 6E · Browser acceptance

Replay the [scripted cases](../../single_model_agent/STAGE_6_EVALUATION.md#run-the-cheap-tests-first)
with a dropped stream, reload, duplicate click and concurrent draft edit. Assert exactly
one write and one approval after reconnecting to a committed create. Check 320px and
desktop layouts, keyboard focus, screen reader announcements and all four themes.
Verify the CLI, classic client and ordinary Chat remain usable.

Replay the [native read fixtures](../../single_model_agent/STAGE_6_EVALUATION.md#native-read-baseline)
in the browser. Confirm that both conflict orders show both assignments after reload.
If discovery stops at a search or directory listing, explain that the file was never
read. Avoid claiming that the requested key was missing.

**6B whole-file lookups passed [V1](../../single_model_agent/STAGE_6_EVALUATION.md#whole-file-key-results).**
The [Edge walkthrough](scripts/check_agent_key_browser.py) preserved seven literal
values through **Copy code**, **Copy answer** and reload at 320px. Source links
remain separate from values containing `[E1]`, `[E9]` or `<think>`. Asking for
all conflicting values keeps each result and its locations. Asking for one
ambiguous value leaves an editable error explaining the missing precedence rule.

**6B numbered lookups passed [V5](../../single_model_agent/STAGE_6_EVALUATION.md#unread-line-release-check).**
The controller verifies the requested line against a current file read and
can make one targeted follow-up read. The service rechecks sources before saving.
The stream reader rejects references outside the numbered excerpt and invalidates
earlier reads after approved actions. Reload keeps the saved answer and locations
without restoring access or reopening the files.

Run the [matched local pilot](../../single_model_agent/STAGE_6_EVALUATION.md#matched-local-pilot)
before choosing model settings. Native LFM3 edits, repeated native recovery runs, manual
screen reader checks and clean-checkout verification remain open. Keep these separate
from the existing Stage 3 read pilot and scripted Stage 5 walkthrough.

[First implementation](#first-implementation) · [Browser experience](#browser-experience) · [Runtime](#runtime) · [HTTP and streaming](#http-and-streaming) · [Delivery and verification](#delivery-and-verification)

## What we are integrating

Use [SingleModelAgent](../../single_model_agent/agent.py) from the [single-model package](../../single_model_agent/README.md) directly in [FastAPI](../backend.py). The controller already decides the next action, validates tool calls, observes results and checks completion. Keep [its CLI](../../single_model_agent/main.py) and the original [myllm.py](../../myllm.py) independent. No terminal process, terminal emulation or second model load is needed.

| Composer choice | What Send does | Access |
| --- | --- | --- |
| Chat | Keep the current streaming conversation and optional [workspace tools](../workspace_tools.py). | Existing user selection. No folder by default. |
| Plan | Keep the `/plan` draft and the current generation path. Allow the user to edit the instructions. | Read-only when a folder is connected. |
| Agent | Run the controller against one explicit task. Show its steps and cite evidence from this run. | Checked folder required. Read-only by default. Enable edits and registered checks independently, with one review per action. |

The existing workspace path already shares the agent's parser, storage and registry. It has its own six-call loop. Each submission uses exactly one loop. Keep [the classic client](../frontendStandalone/) at `/classic/` on its current API. Preserve the [chat design](./plan.md) and [adoption checks](./adoption.md).

## First implementation

The following read-only walkthrough describes the initial milestone. Today’s opt-in
edit, check and recovery flows are covered under [reviewed changes](#reviewed-changes-and-checks).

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
| [The system prompt](../../single_model_agent/prompts.py) advertises edits and checks, and uses an edit example. Startup and status can scan for build profiles. | Show only `list_files`, `search`, `read_file` and the `finish` control action for read-only runs. Skip build discovery in that mode. Enforce the allowlist before risk evaluation, preview, execution and any resumed action. Undo and resume require fresh edit access. |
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

### Agent wire format

The version 1 contract uses the prefix `/api/chats/{chat_id}/agent`. All request bodies use JSON with a strict field list.

| Endpoint | Fields |
| --- | --- |
| `GET /api/status` (absolute) | Advertise `agent: {version: 1, access: "read", model_instance_id: string or null, active_run_id: string or null, reviewable: ["edit_file","run_check"]}`. Absent review capabilities leave Agent read-only. |
| `POST /grants` | Send `{path, expected_model_path, model_instance_id}` with optional strict booleans `allow_edits` and `allow_checks`. Both default to false. Receive a one-use `{grant}` bound to those choices. |
| `POST /runs` | Send `{request_id, task, expected_model_path, model_instance_id, grant}`. A linked resume also supplies `resume_from` and `recovery_version` with the original task. Receive NDJSON. A duplicate returns 409. Reconcile by request ID without acquiring new authority. |
| `POST /runs/{run_id}/recovery` | Send a fresh `{grant}`. Receive `{edits, latest_checkpoint_id, can_resume, version}` after verification. |
| `POST /runs/{run_id}/undo` | Send `{grant, checkpoint_id, version}` after confirmation. The fresh grant must allow edits. Return the updated recovery view. |
| `GET /requests/{request_id}` | Receive `{status, run_id, message_id}` or 404. Status is `running`, `complete`, `interrupted` or `error`. Refresh the chat for the saved outcome. |
| `POST /runs/{run_id}/stop` | Send `{control_token}`. Receive `{stopping: true}`. |
| `POST /runs/{run_id}/decisions` | Send `{control_token, action_id, fingerprint, approved}`. An accepted decision returns `{accepted: true}`. Wait for the execution result on the stream. The endpoint rejects mismatched, expired and repeated decisions. |

Each event carries a string `run_id` and a `type`. The remaining fields follow this sequence.

1. `start` carries `message_id` and `control_token`.
2. `agent_step` carries integer `step`, integer `max_steps` and string `phase`. A `tool_activity` carries string `id`, `name`, `status` and optional `target` and `output` strings. An `approval` requires a target, complete preview and fingerprint. Other statuses include `running`, `OK`, `FAILED`, `REJECTED`, `CANCELLED`, `DECLINED`, `CONFLICT`, `UNAVAILABLE` and `TIMED_OUT`. A `tool_wait` heartbeat has no extra fields.
3. `done` carries `answer`, `references` and `metrics`. A `stopped` record carries `metrics`. An `error` carries `message` and `code`. Metrics may be null.

Each reference has a string `id` such as `E1`, a string `action_id` matching a successful read, a relative `path`, and positive integer `start_line` and `end_line`. Persist `mode: "agent"` and `run_id` on both messages. The assistant also carries `references` and `tool_activity` without live output. The client keeps bounded excerpts only during the session.

### Raw logs

The server advertises `agent.raw_logs: true` in status. Only a client that sees this capability sends `raw_logs: true` on an Agent run. Omitting it preserves the original version 1 stream. Between `start` and the terminal record, the requesting tab can receive `agent_log` events with the same run ID, step (zero during setup), Unix time in milliseconds, kind and text. Kinds are `output`, `reasoning`, `status`, `tool`, `decision` and `warning`. Treat their text as untrusted plain text. Never interpret it as an action, approval, evidence or chat answer.

Keep the [Raw logs dialog](./src/live/RawLogs.svelte) separate from Activity. Batch consecutive tokens and reserve queue capacity for run control. Signal omissions. Keep at most five runs per chat in page memory, with up to 1,000 entries and 262,144 UTF-16 code units per run. Exclude this stream from history, daily files, recovery and exports. The [browser check](./scripts/check_agent_raw_logs.py) pauses a scripted model mid-response to verify live delivery, then checks rejected text, run selection, copying, clearing and reload.

### Run identity and event order

- Reserve the request, run and assistant message IDs **before** inference or tool use. Within a chat, duplicate request IDs return 409. The browser checks the original outcome through the request lookup endpoint. Ordinary Chat Retry and alternative answers cannot restart an Agent task.
- Send `start` with run and message IDs and a private control token before inference. Before `start`, Stop cancels pending work with an `AbortController` and server disconnect detection. If `start` races with Stop, immediately request scoped cancellation. Never use the global Stop fallback.
- Add a typed observer at the controller's step, action and result boundaries. Send `agent_step`, `tool_activity` and `tool_wait` heartbeats with stable run and action identity. Coalesce repeated progress under backpressure. Preserve decisions and the terminal outcome. Restrict raw output to the negotiated diagnostic stream.
- Extend [api.ts](./src/live/api.ts) with a separate Agent event decoder sharing the existing UTF-8 line reader. Validate ordering, IDs, field limits and exactly one terminal record. On malformed data or early EOF, reconcile by request ID. Never dispatch the task again automatically.

| Controller state | Saved assistant status | Terminal record |
| --- | --- | --- |
| `COMPLETED` | `complete` | `done` with an accepted answer supported by verified references or a successful approved action, and `metrics: null` |
| `INTERRUPTED` | `interrupted` | `stopped` when connected. The transcript distinguishes a user stop from an interruption. |
| `FAILED`, `CONFLICT` or deadline reached | `error` | `error` with code `agent_failed`, `conflict` or `timeout` and a safe explanation |

### History and recovery

Keep chat history as the visible record. Persist the mode, run ID, bounded action summaries, source locations, accepted answer, outcome and usage. Keep live excerpts out of saved activity by default. The answer itself may quote project text. Update `chat_view`, branch copying, search, Markdown export and backup validation together. Branches and restored backups retain display data only. Never recover authority from copied IDs, imported settings or a deleted chat's history.

Keep private [event records and checkpoints](../../single_model_agent/storage.py) under `local_llm_playground/data/agent/`, separate from CLI sessions. Use a browser-specific storage policy. Avoid raw prompt archives, model responses, unbounded file contents, credentials and live tokens. Keep checkpoints and internal records out of HTTP exports. Define cleanup on permanent deletion. On startup reconcile missing transcript and usage entries once by stable IDs. Mark unfinished runs interrupted and require fresh access after reload.

## Reviewed changes and checks

**Approval boundary.** The current [CLI approval prompt](../../single_model_agent/main.py) returns `True` before asking the user. Keep its factory outside the browser path. Inject a browser-owned decision handler in ask mode. A missing handler or decision must deny the operation. Keep trusted automation, arbitrary shell commands, dependency installation and background replay out of scope.

1. **Review one action.** Add a typed proposal containing chat, run, action ID, fingerprint, workspace identity and expected file state. Keep the existing CLI callback compatible. Bind each decision to the run token and exact proposal. Reject stale, duplicate and mismatched decisions. Offer **Decline** and **Approve once**. Closing the panel, pressing Enter or reaching the two-minute timeout never grants approval.
2. **Commit the reviewed bytes.** Build preview and execution from one immutable change. Show the full relative path, diff, file creation, newline differences and missing final newline. Reject an incomplete preview. Recheck paths, hashes, permission and cancellation immediately before writing. On drift, show **Conflict** and require a new review.
3. **Run a registered check.** Show its [profile](../../single_model_agent/build_profiles.py), execution mode, working directory, executable and arguments when applicable. Explain that project code can have host-side effects beyond the workspace. Bound output while collecting it. Show duration, exit status, truncation and checks skipped or failed. Stop must interrupt a running check or a pending review.

**Stage 5 recovery.** [Private run records](../agent_recovery.py) bind the original chat file, workspace identity, model file and parent run. Each recovery or undo request consumes a fresh grant. **Undo latest edit** verifies current and backup hashes, the reviewed version and the exact latest active checkpoint. Replaying an undo cannot advance to another edit. **Review and resume** revalidates the original task and the linked file state, blocks edits to previously handled paths, and starts a new run with fresh evidence and decisions. The [browser check](./scripts/check_agent_recovery.py) interrupts a two-file task, reconnects after reload, completes the second edit, then restores only that file on mobile. [Server tests](../tests/test_agent_decisions.py) exercise conflicts, changed backups, stale grants and repeat requests. See [Agent logs](./README.md#find-agent-logs) for diagnostics.

## Delivery and verification

| Stage | Deliverable | Required evidence |
| --- | --- | --- |
| 1 · Controller and provider | Implement the [first test](#first-implementation), policy hooks, source validation and borrowed provider. | Premature and invented answers rejected. Verified result accepted. No writes or checks. Stop races covered. One healthy model remains usable. |
| 2 · Read-only browser | Dedicated endpoints, scoped Stop, mode picker, evidence links, history and recovery after disconnect. | Double Send, stale tabs, blocked paths, old backend, same-path reload, malformed streams, full queues and shutdown cannot duplicate work or strand the model lock. |
| 3 · Local model pilot | Compare read-only behavior across local models. | Try Qwen3-1.7B-Q8_0 first, then an LFM3 model to exercise different thinking controls. Require a real read, the exact hidden code, the correct source link, the saved answer after reload and a follow-up Chat turn on the same worker. Record settings, timings, memory and failures for each model. |
| 4 · Reviewed changes | Gate edits and checks separately. | Review one patch and one check. Decline, timeout, cancellation, wrong tab, file drift, missing approval and replay execute no unauthorized action. Failed checks stay visible. |
| 5 · Recovery and release | Guarded undo and explicit resume, updated guides and screenshots. | Recover after one of two edits without repeating it. Block external changes and repeated undo. Verify CLI, classic, all themes, keyboard, mobile and screen reader behavior. |
| 6A · Verified work | Preserve edits through errors, Stop and reload. | The approved blank create and two-file recovery walkthroughs passed with scripted models. |
| 6B · In progress | Verify claims and reduce model calls. | V5 and V1 passed. Next bind creates to the requested path and contents and complete verified creates without another model call. |
| 6C–6E · Proposed work | Bound retries, fit smaller contexts and run the matched pilot. | Measure success and cost per model. |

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

### Stage 4 verification

The [review walkthrough](./scripts/check_agent_review.py) passed with the scripted provider and Qwen3-1.7B-Q8_0. The model first produced malformed action text. Reviewed tasks now request JSON objects from llama.cpp and still validate the tool, arguments, approval and file state separately. The browser test checked the exact one-line patch, approved it, separately approved the built-in Python compilation profile, verified the file bytes and reopened the saved answer. The mobile test checked that Enter and closing the panel left the review pending and that declining kept the file unchanged.

[Decision tests](../tests/test_agent_decisions.py) cover wrong chat, token, action, fingerprint, replay, Stop and expiry. [Controller tests](../tests/test_agent_review_controller.py) and [tool tests](../tests/test_agent_review_tools.py) cover permissions, missing decisions, source drift, newline preservation, failure reporting, bounded output and cancellation. The native walkthrough used a disposable Python project. Other project profiles and native LFM3 edit requests remain unverified.

Before release, run the [Agent stream tests](./scripts/agent_stream.test.mjs), [backend recovery tests](../tests/test_recovery.py), [live chat](./scripts/check_live.py), [coding checks](./scripts/check_coding.py) and [launcher checks](./scripts/check_rollback.py) against a clean checkout.

**Rollback.** Disable the affected capability on the server, interrupt active work safely and preserve readable history. Keep Chat, Plan, classic, checkpoints and manually approved edits available. Disabling Agent never reverts project files automatically.
