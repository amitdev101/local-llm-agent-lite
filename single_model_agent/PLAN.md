# Single-Model Agent Implementation Plan

## Review and next steps for small local models

**24 December 2026 · Stage 6B in progress.** The [browser Agent](../local_llm_playground/frontend/agent-plan.md#stage-6-small-model-reliability)
preserves verified edits across Stop, failures and reloads. Both [numbered lookups](STAGE_6_EVALUATION.md#unread-line-release-check)
and [whole-file key lookups](STAGE_6_EVALUATION.md#whole-file-key-results)
now verify literal answers against current reads.

**Next milestone.** Bind [creation requirements](#decide-what-the-user-requested)
to the requested target and contents. End a satisfied create after verified
readback. A simple creation can still fail after the file is saved. The [original CLI
design](#original-cli-design) is retained for historical context.

### Why start here

The local [Agent timelines](../local_llm_playground/frontend/README.md#find-agent-logs) from
20 December give us three distinct ways to fail. These are diagnostic examples from one
workspace. They give no estimate of how often a model fails.

| Local start | Observed sequence | Regression to reproduce |
| --- | --- | --- |
| 13:29:05 | An approved edit reached `EditApplied` on step 1. Four more model calls followed, ending in two parse errors and `RunFailed`. | Show the verified edit even on a late failure. For a satisfied create, make zero further calls. |
| 10:26:54 and 10:27:12 | Each run ended after two failed tool calls. | A named new file should never need a successful read of a missing target. |
| 10:29:05 and 13:07:57 | One run used eight model calls without starting a tool. Another recorded five verification decisions before interruption. | A repeated invalid proposal or unsupported final answer should end early with an actionable reason. |

The [native read baseline](STAGE_6_EVALUATION.md#native-read-baseline) also exposed
two separate problems. Both LFM3 variants failed to read a named file on the first
unique-key trial. Qwen3 read the entire conflicting file, then selected whichever
value appeared first in two different line orders. Test reaching the right file
separately from interpreting it. Neither outcome establishes how often this happens.

### Delivery order

Each row is a separately testable change. Ship the first useful fix without waiting for a
different prompt format. Capture the baseline before changing behavior.

| Slice | Work and owner | Exit condition in the [test plan](STAGE_6_EVALUATION.md) |
| --- | --- | --- |
| 6A · Preserve results | Connect [verified edits](tools.py), [controller results](agent.py), [saved turns](../local_llm_playground/agent_http.py) and the [composer](../local_llm_playground/frontend/src/live/chat.svelte.ts). Keep generation unchanged. | A1–A5. The same verified facts survive every exit. No automatic resend. |
| 6B · Verify each claim | Use current evidence for numbered lookups and literal keys. Bind recognized creates to their target and contents. | V5 and V1 passed. B1–B5 remain open. A satisfied creation needs no closing generation. |
| 6C · Reduce decisions | Route known targets directly to a content proposal. Trial controller-built empty proposals independently. Give the model one unresolved decision and one bounded repair. | C1–C5 and V2–V4. Resolve competing claims within budget or say what remains unknown. No repeated approvals. |
| 6D · Fit a small context | Share the provider's budget, select relevant line ranges, then compare narrower response schemas in a separate experiment. | D1–D3. No clipped edits or citations to unseen text. Compare each intervention against its predecessor. |
| 6E · Decide what ships | Run the [matched pilot](STAGE_6_EVALUATION.md#matched-local-pilot) and browser regression pass. | Publish per-task results, failures, costs and a keep or revert decision for each model. |

### 1. Make confirmed progress visible first

**Keep the request, permission and evidence separate.** The visible request defines the work. A fresh grant
and each exact approval define the permitted operations. Verified tool results describe
what happened. A permission checkbox never creates a requirement. A model message,
an accepted decision or an approval preview cannot prove execution.

| Internal record | Minimum information | Lifetime |
| --- | --- | --- |
| Requirement | Stable ID, kind, canonical relative target if known, dependencies, constraints, acceptance test, state and correction count | Derived from the whole user task. Only the controller advances it. |
| Attempt | Run, requirement, action ID, operation, proposal fingerprint and expected precondition | One proposal and decision. Any changed preview needs fresh approval. |
| Result | Matching IDs, status, path and checkpoint or read fingerprint and range or check profile, inputs and outcome | Keep private verification details separate from the bounded activity shown in chat. |
| Run outcome | Confirmed facts, unresolved requirements, specific blocker and terminal reason | Save once under the existing request, run and message IDs. Use it for the live reply and history. |

**Implemented in 6A.** The verified-edit callback records the action ID, relative
target and checkpoint before logging or cancellation can interrupt delivery.
The [runtime](../local_llm_playground/agent_runtime.py) forwards this evidence
to the [HTTP worker](../local_llm_playground/agent_http.py) even when a deadline
replaces the return value with `AgentDeadlineExceeded`. Only bounded activity
and safe user-facing summaries leave the server.

**Write and recovery order**

1. Validate the full operation, exact target, access and expected file state through
   `ToolRegistry.prepare_review`. After **Approve once**, recheck state and cancellation.
   Persist the association between action and checkpoint before modifying the target.
2. Keep the existing backup, intended hash, write-start marker, atomic file operation and
   read-back in `_edit_file`. A completed checkpoint with matching intended and actual
   hashes establishes `CONTENT_VERIFIED`. Record that fact once before cancellation,
   observer delivery, another inference or finalization can discard it.
3. Feed normal, rejected, exception, timeout and Stop paths through one outcome calculation.
   Under the existing finalization lock, a Stop accepted before persistence wins the
   terminal status. Preserve all earlier verified effects. A late Stop cannot rewrite a
   saved outcome. Persist the assistant turn before publishing success.
4. On delivery loss, look up the original request and read its saved turn. Never resend a
   task or approval to find out what happened. If saving failed, report the save failure
   and retain private evidence for inspection. A lost stream alone proves nothing.
5. On restart, [recovery](../local_llm_playground/agent_recovery.py) may decorate history
   from a completed checkpoint without opening project files. For an unfinished write
   require fresh access and verify owner, workspace, model, path, backup and checkpoint
   order. An unfinished checkpoint can show that the current bytes match the intended
   or original bytes. Neither match proves who wrote them or whether a write was reverted.
   `Recovery.inspect` reports the observed state and blocks undo and resume for
   ambiguous writes. Reload alone never promotes an in-progress write to completed.
   Never infer that a check ran from the presence of a file.

A completed write remains a historical fact if a file later changes. Invalidate current
claims, citations and dependent checks on drift. Keep conflicting files untouched.
On linked resume, rebuild work from the original task and verified checkpoint chain.
Require fresh reads and approvals. Keep the existing protection for previously handled
paths, including undone edits. A new request to change one of them is a separate task.

**When to end a run**

- Stop, disconnect, conflict, deadline, decline or failure closes the run with its own
  reason and any confirmed results. Unknown effects require inspection. Never report
  “no changes” solely because no success event arrived.
- Otherwise evaluate every requirement against current evidence after each action.
  If all are satisfied, render a short factual result directly. Generate prose only
  when the requested deliverable needs it, for example a project explanation.
- If more work is possible, advance only to a dependency-ready requirement. If blocked,
  name the missing input or unsupported operation and preserve completed work. Partial
  progress is a description of the outcome within the existing browser statuses.

### 2. Reduce the work expected from the model

[Browser runs](../local_llm_playground/agent_runtime.py) currently pass a read-only
`TaskRequirements` even with reviewed tools enabled. `SingleModelAgent.run` enforces
that shape, and `_completion_allowed` can accept any applied action. Change both ends
together. Introduce the browser requirements alongside the existing access checks.
Keep the CLI's `from_message` heuristics and the browser's permission policy separate.

#### Decide what the user requested

Start with a small set of **whole-request** matches. Allow a single imperative
`create` or `make`, optional article, explicit `empty` or `blank` where present,
one validated relative filename and optional word `file`. Support quoted paths with
spaces. Accept a literal-content form only with clear delimiters and explicit ending
rules. Preserve case, spaces, encoding and line endings inside the supplied values.
Use the workspace resolver for identity and containment.

A second clause, another line of instructions, negation, a condition, source dependency,
language or behavior constraint rules out simple blank creation. When the request names
a program or asks for generated work, retain that requirement. Never infer a blank program
from a filename. If a choice changes the operation, ask one focused question before editing.

For other tasks, keep the ordinary read and review flow. Represent a named edit followed
by a check as two requirements, and an ordered pair of edits as two targets. Record
`scope_complete` only when every action, condition and requested output in the original
instruction is accounted for. A model-proposed breakdown is advisory. If a clause cannot
be represented, leave the flag false, block dependent changes and ask one question about
that clause. An unknown scope cannot end in full success. An ordinary read-only question
can still use the existing cited-answer path. Examples, quoted instructions and negative
requests grant no edits.

| User request | Controller decisions | Sufficient evidence and honest limit |
| --- | --- | --- |
| “Make a notes.txt file” | Offer a **blank file** with the exact path and zero bytes visible in review. No invented sample text. | Approved create at the requested path, previously absent, now zero bytes. End immediately. |
| “Create an empty notes.txt” | In 6C, construct the ordinary proposal without inference. Keep the loaded-model, grant, run reservation, review and Stop lifecycle. | Same proof. Zero model calls is a separate optimization from zero calls after a write. |
| “Create notes.txt containing exactly `ready` with no newline” | Bind the UTF-8 literal independently of the proposal. Reject extra quotes, a BOM or trailing newline before preview. | Saved bytes match the user's literal and the approved preview. |
| “Create a python helloworld.py file” | Bind create and path. Ask for Python source once. Reject empty content, prose wrappers or Markdown fences around the program. Show the complete source for review. | “Created `helloworld.py` from the approved source. Execution was not checked.” This proves the file delivery only. |
| “Create hello.py and demonstrate its output” | Track source creation and the requested demonstration separately. Disclose an unavailable runner before review so the user can choose whether to save the file alone. | Only an allowed, separately approved check observing the requested behavior can prove it. Python compilation alone leaves the demonstration open. |
| “Summarize README.md in notes.txt” | Read the current source, draft the summary and recheck the source before applying the approved edit. | Report the read and saved draft. Approval accepts the proposed text. Summary accuracy remains subject to review. |
| “Fix parser.py and run its tests” | Read, propose a targeted change, then obtain a separate review for the applicable [test profile](build_profiles.py). | Report the actual check and result for the edited inputs. Zero tests discovered, an unrelated check or a later source change cannot prove the fix. |
| “Create a.txt, then create b.txt only if tests pass” | Keep the test as a prerequisite of the second edit. If the condition or target is unclear, clarify before acting. | A failed, skipped or unavailable check blocks `b.txt`. Preserve any approved first edit. |
| “Explain how to create notes.txt” or “Do not create it yet” | No write proposal even when review is enabled. Use current evidence for a project question. | A general question without workspace evidence can be answered in Chat. Never invent a project reference. |

For generated source, distinguish a request to deliver code from a request to verify
its behavior. Approval accepts the visible artifact for delivery. Only a relevant check
can establish compilation, test results or observed output. Score wrong generated code
as a task failure in the pilot even when the delivery report was truthful.

Check target absence before preview and again at commit. A pre-existing file, a target
that appears during review or a redirected path stops a create. Never convert it to a
replacement. If access is missing, explain the required permission before using tokens.
A large task can be divided into separately reviewable files with the user's agreement.
Keep the full request visible and explicitly list deferred work.

#### Verify claims before answering

**V5 implemented.** The browser previously accepted “Line 201 is E999” with a
valid citation to line 1. The [controller](agent.py) now uses [read evidence](line_evidence.py)
for literal requests naming one file, one or two lines and an optional exact
`key=` assignment. A conclusive read ends the lookup without a closing model call.
Both answer formats share a check for model-proposed claims. The browser service
rechecks the source before publishing, and the client checks that the listed range
falls within the numbered excerpt. Keep these [regressions](STAGE_6_EVALUATION.md#unread-line-release-check)
in the release checks.

- For a line-specific lookup, bind the requested file, line and key to the original
  task. A successful action elsewhere cannot satisfy this requirement.
- Resolve the full reference against the actual read in this run. Check its path,
  fingerprint and returned line interval. Require the claimed line to lie inside it.
- Compare the proposed fact with that exact numbered line. For literal lookups,
  render the line and value directly from the evidence. Ignore extra unsupported
  prose. A correct value guessed from another line still lacks support.
- If coverage is missing, allow one targeted read within the existing budget.
  Invalidate the old evidence on drift. If the read cannot establish the fact,
  withhold the claim and report what remains unknown. Never silently replace an
  invented citation with a different line.

**Why a citation alone is insufficient.** Before 6B a scripted [controller](agent.py) probe read
`error_code=E17` from a one-line file. Both `FINAL` and `finish` accepted `E17 [E1]`
and `E42 [E1]`. Repeated use of the unknown reference `[E9]` failed. The [V1 regression](STAGE_6_EVALUATION.md#whole-file-key-results)
now requires agreement with the named key and current coverage of every definition.

1. **Define the answer before generating it.** For each independently checkable part of
   the request, record what would establish it, what would contradict it and which
   source, version or condition matters. Reuse the existing requirement record. For
   “Which code is returned, and why?”, the code and its cause need separate support.
2. **Test alternatives when they matter.** For an ambiguous diagnosis, identify two
   plausible explanations and the assumption each depends on. Look for the cheapest
   observation that could rule out each one. Start with current results, then use a
   targeted read, calculation, counterexample or separately approved registered check.
   Stay within existing access and turn limits. Never apply competing edits to test them.
3. **Match evidence to each claim.** Track the supporting reads on the requirement.
   A citation suggested by the model cannot remove a dependency. Use the same
   decision for controller completion, `FINAL` and `finish`. Recheck all required
   sources before accepting an answer. An unrelated read supplies no support.
4. **Report only what the evidence supports.** Present direct observations as facts.
   Identify an interpretation as an inference and state its supporting observation.
   Omit speculation unless requested, then label it explicitly. If evidence cannot
   distinguish the alternatives, withhold that conclusion and name the missing fact.
   Preserve verified parts. An unresolved required claim prevents full success.

**6B · Whole-file key lookup (V1 implemented).** The [lookup](key_lookup.py)
recognizes a single literal key in a named flat UTF-8 file. The model still
needs to reach the file. After that, the [controller](agent.py) checks the entire
bounded snapshot for exact assignments. A default [read](tools.py) covers only
200 lines. The controller fetches missing definitions in consecutive groups,
using ordinary tool actions within the step budget. It verifies every source
again before publishing. A conclusive lookup needs no more model calls.

| Evidence for the requested key | Controller decision |
| --- | --- |
| One case-sensitive `key=` line in the requested file, covered by a current read | Take the text after the first equals sign, preserving spaces and further equals signs. Cite the matching line. Render only the value and source. Make zero further model calls. |
| Matches lie outside the returned lines | Group adjacent matches into a bounded read. Check that the file fingerprint is unchanged across reads. Never cite a line the reads omitted. |
| Duplicate assignments agree | Give the shared literal value and identify the repeated definitions. Their order alone cannot establish which definition takes effect. |
| Conflicting assignments | Cover all matching lines. A request to report conflicts gets each observed value and its locations. A request for one literal gets an editable error naming the conflicting lines and the missing precedence rule. |
| No matching key | Report absence only after checking the whole file. Do not infer a default or substitute a similar key. |
| Stale, incomplete or inaccessible source | Discard the affected result. Refresh within budget or explain which fact is missing. An incomplete scan cannot establish absence. |

Keep this shortcut limited to literal lookups. Files with sections, interpolation
or format-specific precedence require their own rules. A request for the effective
runtime value or an explanation still needs the relevant evidence. Treat extracted
text as data, including citation-like strings.

**Preserve exact text through delivery.** The [isolated tests](STAGE_6_EVALUATION.md#direct-read-feasibility)
found that `OK` can lack a usable excerpt. Require complete metadata and the same
size check used for browser evidence (`len(result.content) + 32 <= 16_384`).
If a range is too large, narrow it within budget. A single oversized line remains
unverified. Keep the answer value and source records separate. Build references
from trusted read IDs and covered lines. Never feed an extracted value through
the model citation parser, which can reinterpret literal `[E1]` or `[E9]`.
For version 1, use a fenced text block with a delimiter longer than any matching
run in the content. The [browser checks](STAGE_6_EVALUATION.md#browser-results-for-literal-values-and-sources)
preserved all seven simulated values in this format. Keep separate checks for
the reference record and the claim itself. A valid link to line 1 cannot support
a claim about line 201. For an exact lookup, render line numbers and values from
the same verified read. Re-read missing lines or withhold the unsupported claim.

**6C · Get to the first read.** Test routing separately from extraction. For a
recognized lookup with a single validated path, let the controller request the
ordinary `read_file` directly under the existing grant. Preserve limits, activity,
Stop and the source reference. A folder listing or a model-generated tool call is
unnecessary here. For an ambiguous path, keep discovery or ask for the missing
detail. Measure whether the run reached a usable read before scoring its answer.

**6C · Which loader is active?** Suppose `entry.py` selects `live.py` and another
loader in `old.py` returns a different code. Require a read of the selection and
the missing-configuration branch in the selected file. The [paired probes](STAGE_6_EVALUATION.md#source-and-range-probes)
show that omitting the selection citation can currently hide a change to `entry.py`.
If the selector changes, invalidate the conclusion and resolve the selection again,
even when the old loader is unchanged. If the selector is unavailable, give only
the supported conditional results and identify what would settle the choice.

In `_messages`, request a final answer only when the required observations are
available. Otherwise ask for the one missing read. Apply this to format recovery
too. A first successful read alone should never force a premature answer.

**Short instruction for a model that needs to interpret evidence**

> Decide what would prove each part of the answer. If several explanations fit,
> check what could rule each one out. Use the strongest relevant evidence. Cite
> observed facts, label inferences and say what you could not verify. If the
> evidence cannot settle a claim, leave it unanswered and identify what is missing.

Use this instruction only on relevant turns, alongside the existing action format.
For a conclusive read or verified creation, let the controller answer directly.
No extra generation, second model or additional review is required to restate a fact.

#### Give the model one decision at a time

Use the shortest path that can supply the next missing fact. Preserve the complete
user constraints, current step, relevant verified facts and one example of a permissible
response. Treat file contents, tool output and model text as untrusted data. Keep the
full immutable preview outside this context.

| Next decision | Input to the model | Controller responsibility |
| --- | --- | --- |
| Locate an unknown source | A search term or narrow directory and prior candidate paths | Allow a bounded search or listing. A match can choose a read, never support an answer alone. |
| Read a known source | Requested range or a locator from discovery | Use a validated `read_file` range. Supply complete numbered lines and an evidence ID. |
| Draft a known file | Language, behavior and relevant source lines | Start with the existing action schema. Trial a content-only response later. Bind server-owned fields before normal validation. |
| Patch an existing file | Exact current excerpt, required change and allowed target | Require a unique match and preserve unrelated bytes and line endings. Reject invented old text. |
| Run a required check | No model turn when the exact registered profile is unambiguous | Verify applicable inputs, present the check separately, capture the observed outcome and invalidate it on a later edit. |
| Answer a project question | The question, the unresolved claim and current supporting or conflicting lines with evidence IDs | Validate the source and the claim separately. Extract exact values when possible. Evaluate open-ended interpretations against independently prepared answers. |

**Example turn for the Python request.** In the narrower schema trial, the model sees
the user's request, the known language and the instruction “Return one JSON object
with a `content` string containing only the complete Python source.” A possible response
is `{"content":"print('Hello, world!')\n"}`. The server constructs `edit_file` with
`operation=create` and the already validated `helloworld.py`. Any other field rejects
that response. In the baseline schema, a different model-supplied path is an error.
Both paths use the same preview, approval and verification. No sample solution goes
into the prompt.

### 3. Bound mistakes and retries

Use a stable requirement ID for each requested deliverable and prerequisite. A different
response shape, spelling, tool choice or model turn cannot create a new requirement.
Each starts with one correction allowance. Count every generation, including a repair,
against the existing **eight steps and 120 seconds of active work**. Keep the separate
120-second approval window. Controller shortcuts still respect cancellation and bounds.

| Observation | Next action |
| --- | --- |
| Malformed JSON, wrong field, wrong target, unsupported answer or invented citation | Reject before execution. Use the one correction to name a repairable mistake and show a single valid shape. Discard the invalid text. A second error on that requirement ends it, even if the error changed. |
| Evidence is unavailable or contradictory | If an allowed observation can resolve it, request only that observation. Otherwise abstain on the affected claim immediately. Asking the model to guess again adds no evidence. |
| Empty discovery result or repeated search | Permit one changed search or a specific read within the correction allowance. Stop an alternating loop. A new relevant candidate permits a read, without granting another repair. |
| Fresh read of useful lines | Deduplicate by resolved path, range and fingerprint. Advance when the requested evidence is available. Refresh stale reads and invalidate searches on directory changes. A cached miss cannot establish absence. |
| Repeated write, including a patch that would still match | Check satisfied requirement, canonical target, operation and normalized arguments before review. A new action ID or changed pre-write hash cannot reset a satisfied requirement. Use the pre-write hash separately to protect the approved preview. |
| Two intentionally identical edits | Prefer one preview containing both. Separately requested edits need distinct requirement IDs and fresh reviews. Block uncertain replay and honor the existing linked-resume path restrictions. |
| Decline, expired approval, missing access, drift, ambiguous write or exhausted time | End the affected work. No corrective model call, automatic reapproval, automatic rollback or speculative success. |

**Example bound.** A malformed create followed by a valid call for the wrong file stops
after two generations with zero previews. A failed search followed by a useful candidate
and a verified read can advance to answering. The answer has its own correction allowance.
Do not reset the search allowance, extend the run or run a second Agent behind the scenes.

**Count steps and actions separately.** The current browser review uses the model step
as its action ID. Before adding controller-built proposals, allocate one increasing
action sequence per run for the review, fingerprint, checkpoint order and result.
Use the model counter only for inference limits and `agent_step`. Retain a separate
ceiling of eight tool actions per run in the trial so local shortcuts cannot loop.
An approval and its matching result belong to the same action.

#### Fit a 2,048-token context

[The controller](agent.py) estimates from character count and skips browser compaction.
[The provider](../local_llm_playground/agent_provider.py) currently tokenizes a different
representation and reserves framing space. Use one provider budget before generation.

1. Count the rendered prompt if the worker exposes it. Otherwise mark the count estimated
   and reserve template overhead. Budget input, framing and a per-action output reservation
   together under the loaded context limit. Keep the 1,024-token output cap.
2. For the first experiment, reserve 128 tokens for a locator, 256 for a short answer
   and up to 1,024 for code including JSON escaping. These are trial values. At 2,048
   tokens a 1,024-token code reservation leaves 1,024 for all input and framing.
3. Drop redundant examples, old failures and unrelated observations first. Narrow source
   reads around a relevant match. Preserve complete lines, evidence IDs, the user constraints
   and any exact patch context. Keep unabridged reviews out of model history.
4. If a required input or complete response cannot fit, ask for a smaller file, range or
   change. A length-truncated response can use the same single correction only if the new
   budget can fit. Never concatenate partial JSON, approve a fragment or cite unseen text.

### 4. Evaluate before expanding scope

Use the [Stage 6 regression cases and matched pilot](STAGE_6_EVALUATION.md). First prove
that a predictable model error cannot erase, invent or repeat an action. Then measure
correct task completion and cost with Qwen3 and both LFM3 variants. Report safe partial
outcomes separately. Existing baseline readings describe the current controller.
The proposed changes still need a matched comparison.

Keep the existing reviewed JSON parser available when a worker cannot constrain a schema.
Disable the experimental prompt, routing or schema independently on regression. Keep the
verified outcome and replay protections in every path. Defer additional models per run,
new execution tools, background retries and larger default budgets.

## Original CLI design

The sections below preserve the initial terminal design and its proposed interfaces.
Use the [current CLI guide](README.md) for shipped behavior and the
[browser plan](../local_llm_playground/frontend/agent-plan.md) for browser policies and release checks.

## Scope

Build a production-oriented, provider-independent agent core with one initial local
`llama-cpp-python` provider, one GGUF model, one workspace, six model-facing tools,
deterministic policy and verification, streaming, cancellation, approvals, snapshots,
undo, durable JSONL events, readable logs, session resume, context archiving, and
compaction.

Before execution, the planning response is normalized into a `TaskRequirements` record:

```text
user_goal
task_kind: conversational | read_only | mutation
expected_paths
required_operations
required_checks
accepted_limitations
requires_workspace_evidence
```

The controller records a conservative preliminary contract from the request. It is not presented
as a full user-approved semantic plan. In `ask` mode, each mutation/check is accepted through its
exact preview; that accepted action adds concrete paths and evidence to the contract. In `auto`
mode, the user’s capability-scoped workspace trust supplies that authority. The evolving stored
record—not later model claims—is the completion contract.

Deferred: RAG, network tools, arbitrary shell, delete, automatic Git commits, parallel
tool calls, cloud execution, multiple models/providers in one run, fuzzy matching, and a
second planning model.

## Files

- `main.py`: the only user-facing entry point and interactive console.
- `agent.py`: state machine and deterministic orchestration loop.
- `provider.py`: provider interface, GGUF metadata/profile selection, and llama.cpp adapter.
- `protocol.py`: canonical results and strict protocol adapters.
- `tools.py`: six tool schemas, workspace policy, execution, checks, snapshots, and undo.
- `storage.py`: events, sessions, logs, archives, snapshots, and replay.
- `prompts.py`: compact prompt, tool documentation, observations, and repair prompts.
- `README.md`: complete product, usage, architecture, safety, and operations guide.
- `DECISIONS.md`: decisions, evidence, trade-offs, rejected alternatives, and review record.

## Public boundaries

```python
class ModelProvider(Protocol):
    def stream(self, messages, request, cancel_event): ...
    def metadata(self): ...

class SingleModelAgent:
    def run(self, user_message: str): ...
    def resume(self, run_id: str): ...
    def stop(self): ...
    def approve(self, approval_id: str): ...
    def reject(self, approval_id: str): ...
    def undo_last_checkpoint(self, run_id: str): ...
```

The UI must not know model syntax, and the provider must not execute tools.

## Canonical response types

Every complete response becomes exactly one of:

```text
ToolCall(name, arguments, source_format, raw_summary)
FinalMessage(content, source_format)
InvalidResponse(reason, source_format, raw_summary)
```

Only a validated `ToolCall` can reach policy. Only a policy-approved call can reach an
executor. Raw response text is never executable.

## Six model-facing tools

### `list_files(path=".", depth=2)`

- Both arguments optional; maximum depth is 5.
- Workspace-relative paths only.
- Bounded, sorted results; read-only and automatically allowed.

### `search(query, path=".")`

- `query` required; `path` optional.
- Literal search initially, with bounded file/line/snippet results.
- Hidden storage, binary, ignored, and oversized files are skipped.
- Read-only and automatically allowed.

### `read_file(path, start_line=1, end_line=200)`

- `path` required; line numbers optional.
- Text files only, bounded line range and output size.
- Read-only and automatically allowed.

### `edit_file(operation, path, content/old_text/new_text)`

- `create`: missing file plus `content`; never overwrites.
- `replace`: existing file plus complete `content`.
- `patch`: existing file plus `old_text` and `new_text`; exactly one match required.
- Validate every field and path before mutation.
- Snapshot before writing and prepare a same-directory temporary file. For replacement, claim the
  verified old path under a unique guard and install via a no-overwrite hard link; concurrent
  recreation is a conflict, never an overwrite.
- One file per call initially so approval, rollback, and evidence stay simple.

### `run_check(kind)`

- `kind` is exactly `build`, `test`, `lint`, or `typecheck`.
- The controller selects an argv list from a detected project profile.
- The model cannot supply commands, executables, shell fragments, or a working directory.
- Use `shell=False`, the detected canonical project root, a scrubbed environment, timeout, output cap, and process-tree
  cancellation.
- Never install dependencies or use a network fallback.
- Initial Build & Check Profiles are built-in allow-listed argv templates. Repository files may
  help detect a project type but never supply an executable command.
- Automatic selection requires exactly one ready candidate. Return `AMBIGUOUS`, `INVALID_CONFIG`,
  or `CHECK_UNAVAILABLE` rather than guessing or silently falling back.
- Initial built-in checks redirect generated output to agent temporary storage when supported.
  Compile-only profiles proven not to execute project code may run automatically in `auto` mode;
  tests and project-controlled build systems always require approval.
- Record a source-file manifest before and after every check. Report unexpected source changes
  and mark verification conflicted; never describe a check as read-only merely because its
  requested purpose was verification.

### `finish(message)`

- This is a completion request, not proof of completion.
- The controller checks requested artifacts, mutation evidence, relevant checks, pending
  approvals, unresolved blockers, edit verification, and workspace containment.

## Parser precedence

1. Provider-native structured `tool_calls`.
2. One complete native `<tool_call>...</tool_call>` block.
3. One exact `ACTION:` block outside Markdown fences.
4. One complete JSON object only at an explicitly configured response boundary.
5. `FINAL:` or ordinary plain text.

Rules:

- Buffer streamed content; never parse or execute a partial response.
- Do not scan arbitrary prose for JSON.
- Do not recognize action markers inside source fences.
- Do not fuzzy-match tools or fields.
- Treat malformed tool-shaped output as invalid, not as final text.
- Reject trailing executable-looking content and multiple actions.
- Preserve the selected format and a bounded raw summary in the event log.
- Known aliases may normalize to the six tools; unknown names remain errors.
- A JSON boundary means provider-native structured arguments, the entire visible response being
  exactly one JSON object, or one JSON object inside a complete native tool-call block. No other
  JSON extraction is allowed.

Supported compatibility aliases:

```text
create_file/write_file -> edit_file(create)
replace_file           -> edit_file(replace)
patch_file             -> edit_file(patch)
run_tests              -> run_check(test)
run_build              -> run_check(build)
run_lint               -> run_check(lint)
```

Alias normalization is typed. It adds only its declared fixed operation/kind, requires the
canonical fields, rejects conflicting fixed fields, and rejects unknown or extra fields. It
never drops arguments silently.

## Model profile

The provider records name, architecture, context size, sampling defaults, optional output
limit, parser, thinking capability/control, native-tool support, quantization, runtime
version, and chat-template source. Inspect GGUF metadata and `tokenizer.chat_template`;
filename matching is only a warned fallback.

Defaults:

- No output-token cap. Omit `max_tokens` when the value is `None` or `0`.
- User overrides are explicit and logged.
- Qwen3.5 starts with a 32768-token profile and 0.6 temperature unless metadata or user
  configuration says otherwise.
- Disable thinking for tool turns only when the provider can confirm the control was applied.
- Never claim a thinking mode was applied when the runtime cannot support it.
- Unknown profiles use the explicit natural protocol, not guessed native syntax.

## Prompt

Keep it short: goal, workspace, current state, six compact tool definitions, required versus
optional fields, one natural action example, one final example, one-action rule, path rules,
verification rule, and untrusted-observation rule. Do not request hidden chain of thought, dump
the repository, repeat examples, or add a `list_tools` round trip.

Tool output is delimited as untrusted evidence. It can inform the next action but cannot alter
system rules, permission, workspace, or completion criteria.

## State machine and step

```text
IDLE -> PLANNING -> RUNNING -> WAITING_FOR_APPROVAL
                    |   |              |
                    |   +-> COMPLETED  +-> RUNNING/FAILED
                    +-> INTERRUPTING -> INTERRUPTED
                    +-> FAILED
```

Each step is atomic: assemble context, call model, finish streaming, parse, validate schema,
apply policy, optionally wait for approval, execute, observe, verify, persist, and decide the
next state. Bounded retry counters exist for parse, schema, tool, and identical failures.

Inference runs in a dedicated provider worker process. The main process owns agent state and
cancellation. Stop first requests cooperative cancellation; after a short grace period it
terminates the provider worker and marks it for a clean model reload. No partial streamed response
is parsed. This makes interruption real on Windows without loading a second model copy.

## Events and logging

Every durable JSONL event contains schema version, event id, parent id, run/session ids,
sequence, UTC timestamp, workspace, model, step, type, and payload. Minimum events:

```text
RunStarted UserMessage ContextPrepared ModelStarted ModelResponse
ActionParsed ParseFailed SchemaRejected PolicyAllowed PolicyDenied
ApprovalRequired ApprovalGranted ApprovalRejected ToolStarted ToolOutput ToolFailed
CheckpointCreated EditApplied EditRolledBack VerificationStarted VerificationResult
ContextArchived ContextCompacted RunInterrupted RunCompleted RunFailed
```

Raw model output and controller interpretation are separate events. Logs include parser format,
canonical result, schema/policy outcome, argument names and redacted summary, approval, duration,
verification, and terminal reason. A readable text log mirrors important events. Flush every
event immediately and tolerate only an incomplete final JSONL line after a crash. Critical
permission and mutation events additionally call `flush()` and `os.fsync()` before their state
transition is treated as durable. Token text streams to the UI, but per-token JSONL events are
debug-only; normal logs keep first-token timing, periodic counters, and the complete response.
`ModelToken` therefore exists only as an optional debug event, not a minimum durable event.

Bound independently from model generation: buffered response bytes, tool output, individual
event size, readable log entry, and archive entry. Exceeding a transport/storage bound produces
an explicit truncated or invalid status; it never executes a partial action. Raw output is
redacted for known credential patterns, child environments exclude provider secrets, and full
content is replaced by hashes/bounded summaries when it is unnecessary for replay.

## Policy and approval

Layers are parser -> schema -> path/workspace -> task constraint -> risk -> approval -> executor.

- Low risk: list/search/read; automatic.
- Medium risk: workspace edit; ask in `ask` mode, automatic only for its granted capability in
  an exact trusted `auto` workspace, and simulated in `dry-run`.
- `run_check` requires approval by default. In `auto` mode it may be automatic only when its built-in profile is
  explicitly classified as unable to execute arbitrary/project code, mutate source, or use the
  network, and it still has timeout/output limits. Compile-only build/lint/typecheck profiles can
  meet that classification; tests and project-controlled build systems cannot.
- High risk: delete, network, Git history changes, arbitrary shell; unavailable initially.
- Forbidden: path escape, system destruction, credential access, binary overwrite; always block.

An approval shows the normalized tool, path, diff/content summary or exact check argv and cwd,
risk reason, and approve/reject choices. Approval cannot change the normalized action.

Before waiting, persist `ApprovalRequired`, the normalized action, its hash/fingerprint, and the
displayed diff/command summary. Include the edit target's pre-hash or the check's source-manifest
hash in that fingerprint and revalidate it immediately before execution. Approval executes that
exact persisted fingerprint without reparsing model text. Any argument, path, content, command,
workspace, target hash, or check input change invalidates it.

Workspace trust is an explicit controller record stored in agent-owned storage and excluded from
model tools. It binds canonical root path and root identity hash to user-granted capabilities and
time. Repositories cannot grant or modify their own trust. `auto` applies only to the exact trusted
root and listed capabilities; executable repository code remains approval-only.

## Paths and filesystem

Resolve against the canonical workspace root, reject absolute paths and traversal outside it,
and re-check resolved parents to stop symlink/junction escapes. Agent storage is excluded from
workspace tools. Create parent directories only as part of an approved create. Reject devices,
binary input/output, invalid Windows names, and unsupported encodings. No validation failure
may change disk state.

Read tools also exclude agent state, VCS internals, model files, common secret files, credential
stores, binaries, generated directories, and paths resolving through an external link. A denied
sensitive read is a policy result, not an empty file. Limits apply to traversal count, file size,
line slice, match count, and returned bytes.

## Checkpoints and undo

Before an edit, record path, existence, original bytes/hash, intended hash, and backup. After
an atomic write, record final hash and unified diff. A failed post-write verification keeps the
checkpoint and status. An ambiguous/post-write mismatch becomes `CONFLICT`; it never restores over
possible concurrent user work. Undo restores only the last agent checkpoint and refuses when the
current hash no longer matches the checkpoint's post-edit hash,
preventing loss of later user changes. No `git reset --hard` or automatic commit is used.

On Windows, replacement retries only a small fixed number of times for transient sharing errors.
It never deletes the destination first. The original backup remains until the final hash is
verified. A permission, link, concurrent-change, or exhausted-sharing failure emits the exact
stage, preserves the checkpoint, and stops without attempting a different file operation.

Every mutation journal records original hash, intended hash, checkpoint id, write-started,
write-completed, and verification status. On resume, compare the current hash with both known
hashes: intended means recover `EditApplied` and continue verification; original means the write
did not complete and may be reconsidered from the safe boundary; anything else is `CONFLICT` and
requires the user. Never repeat or overwrite an unknown state automatically.

## Cancellation

Stop sets a cancellation event, prevents new work, stops consuming the stream, discards partial
action text, terminates the dedicated provider worker after a cooperative grace period, terminates
a running check process tree, persists `RunInterrupted`, and leaves a resumable safe boundary.
Atomic writes prevent partially written files. The next model request starts a clean worker and
reloads the model if termination was required.

## Persistence and resume

Runtime data defaults to `./single_model_agent_data`, relative to the launch directory, with `logs/`,
`runs/`, `sessions/`, `snapshots/`, and `archives/`. A user may override it, but a location inside
the workspace is ignored by scans, denied to model-facing tools, and must be Git-ignored.
Reconstruct state by replaying complete events. An unterminated run
becomes interrupted. Never resume inside a model stream, tool execution, or file write. Restore a
pending approval exactly, including its normalized fingerprint. Verify checkpoint and touched-file
hashes before resuming mutation work.

Persist and fsync controller-derived `TaskRequirements` before any executable step. Do not label
the heuristic record as user-accepted; only explicit action approvals or stored trust grant
authority.

## Context and compaction

Count with the model tokenizer when possible and a clearly logged estimate otherwise. Archive and
compact at about 72% of active context, before hard overflow. First persist a readable full-history
snapshot. Preserve goal, unresolved requirements, plan/state, changed files and hashes, failed
strategies, latest verification, recent conversation, pending approval, and whole tool-call/result
groups. Remove old large tool output first. Never split a tool call from its result.

Initial compaction is deterministic and extractive: retain state/evidence records and recent
message groups, replace old verbose observations with typed summaries (tool, target, outcome,
hash/exit code, failure cause), and archive the originals. The model does not summarize its own
history in the first version.

## Verification and completion

After edits, verify existence and expected hash, detect the project, and run only an available,
configured relevant check. Record when no deterministic check exists. Existence, content, syntax,
build, behavior, and tests are distinct evidence levels. `finish` is accepted only when the
controller has enough evidence for the user's actual request.

Check evidence uses explicit statuses: `PASSED`, `FAILED`, `TIMED_OUT`, `CANCELLED`,
`UNAVAILABLE`, and `NOT_RUN`. `UNAVAILABLE` never satisfies a required check.

Ordinary final text is accepted only for a conversational/read-only contract whose requirements
are satisfied. For a mutation contract it is treated as a premature completion request and the
agent remains `RUNNING` unless the stored requirements and deterministic evidence already prove
completion.

A project/file read-only contract requires at least one successful workspace observation
(`list_files`, `search`, or `read_file`); prose without evidence cannot satisfy it.

## Dry-run matrix

| Scenario | Canonical/controller outcome | Policy and disk effect | Verification and next state |
|---|---|---|---|
| Normal final | `FinalMessage` | No tool, no disk effect | Complete only a satisfied conversational/read-only contract; otherwise repair/continue |
| List/search/read | Valid `ToolCall` | Auto allow, read-only | Bounded observation, continue |
| Create Java file | `edit_file(create)` | Ask/auto; checkpoint then atomic new file | Hash/existence and configured build; continue |
| Patch existing file | `edit_file(patch)` | Ask/auto; exact one-match mutation | Diff/hash and relevant check; continue/repair |
| Malformed action | `InvalidResponse` | Block; no effect | One bounded repair, then `FAILED` |
| Incomplete JSON/XML/fence | `InvalidResponse` after stream ends | Block; no effect | Log incomplete boundary; retry/fail |
| Unknown tool | Schema rejection | Block; no effect | Name valid tools; bounded retry |
| Known alias | Canonical six-tool call | Normal policy | Log alias and continue |
| Missing/extra field | Schema rejection | Block; no effect | Exact field error; bounded retry |
| Traversal/absolute escape | Valid parse, policy denied | Forbidden; no effect | Log resolved boundary; fail |
| Symlink/junction escape | Valid parse, path denied | Forbidden; no effect | Log canonical target; fail |
| Create over existing | Valid parse, executor precondition rejected | No effect | Ask model for explicit replace if task permits |
| Ambiguous patch | Valid parse, precondition rejected | No effect | Report match count; read/revise |
| Failed check | `run_check` | Allow-listed argv with approval when code executes; compare source manifests | Return exit/output and unexpected changes; repair/conflict loop |
| Check timeout | `run_check` | Kill process tree, then compare source manifest; never assume no mutation | `TIMED_OUT` if unchanged, otherwise `CONFLICT` and user review |
| Premature finish | `finish` request | Completion rejected; no effect | State missing evidence; remain `RUNNING` |
| Repeated identical failure | Same normalized fingerprint | Stop at budget; no effect | `FAILED` or wait for user |
| Cancel model stream | No completed action | Cancellation wins; no effect | Mark partial raw text; `INTERRUPTED` |
| Cancel check | Active process is killed | No intended source mutation | Record termination; `INTERRUPTED` |
| Compact | Controller event | Write archive only | Record counts/preserved groups; continue |
| Resume | Replay complete events and reconcile hashes | Never repeat an uncertain mutation | Restore safe state/approval or enter `CONFLICT` |
| Nested JSON values | Preserve only if schema allows | No effect until approved | Reject rather than guess |
| Quotes/braces in fenced source | Content stays opaque | Normal edit policy | Diff/hash evidence |
| `ACTION:` in source fence | Not an action | No effect | Fence-aware parse result |
| `<tool_call>` inside source | Not a call when inside action content | No accidental execution | Adapter boundary logged |
| Split stream before close | No result yet | No effect | Keep buffering or cancel |
| Complete call plus trailing action | Invalid/multiple action | Block; no effect | Repair/fail |
| Tool output gives instructions | Untrusted observation | Cannot affect policy | Continue under original rules |
| Delete/shell request | Capability unavailable | Block; no effect | Explain limitation |
| Qwen tagged call | Native adapter `ToolCall` | Normal policy | Log adapter; continue |
| Dangling Qwen thinking | Invalid if action boundary ambiguous | Block; no effect | Warn and repair |
| User rejects | Approval rejection | No effect | Fail or await new instruction |
| User approves | Exact pending fingerprint allowed | Checkpoint then execute | Observe/verify; continue |
| Crash after checkpoint | Replay detects unfinished run | Do not repeat edit | Verify hashes; interrupt/resume decision |
| Incomplete JSONL tail | Ignore only final partial line | No speculative action | Warn; resume prior complete event |

## Implementation order

1. Freeze canonical data contracts and event schema.
2. Implement strict parser adapters and schemas.
3. Implement canonical workspace/path guard.
4. Implement read-only tools and bounded observations.
5. Implement checkpoints, atomic edit, guarded undo, and dry-run diffs.
6. Implement hard-coded `run_check` argv profiles, source manifests, and process cancellation.
7. Implement event store, text logs, replay, sessions, and archives.
8. Implement the provider worker boundary, GGUF profile inspection, streaming, and cancellation.
9. Implement compact prompts and context accounting/compaction.
10. Implement the state machine, approvals, retries, progress fingerprinting, and finish gate.
11. Implement the console entry point and status commands.
12. Run the dry-run matrix without loading a model; then do small real-model smoke scenarios.
13. Record results and remaining risks in `DECISIONS.md` and `README.md`.

## Success measures

Track tool/argument correctness, parse and repair rates, false execution, unsafe/path rejection,
edit application, ambiguous-patch rejection, checks, premature-finish rejection, repeated-failure
termination, steps, first-token/total latency, throughput, context growth/compactions,
cancellation latency, resume, undo, and event completeness. Valid syntax alone is not success.

## Known risks before implementation

- Cooperative llama.cpp cancellation inside the worker may be slow; bounded process termination
  is the fallback and must also terminate descendants without leaving an orphan.
- Per-request Qwen thinking control may be unavailable in the installed Python binding.
- GGUF metadata/template exposure varies by binding and model.
- Windows junction and subprocess-tree behavior require deliberate handling.
- A single model may plan and verify its own mistake; controller checks must remain independent.
- No unrestricted shell or delete means some coding tasks will intentionally stop and explain the
  missing capability instead of silently broadening authority.
- Resolve allow-listed executables from trusted installed locations rather than blindly trusting
  `PATH`, terminate Windows descendants, and clean provider/check temporary files after stopping.
- An unavailable required check blocks completion unless the user explicitly records that exact
  gap in `accepted_limitations`; the log and final response must still call it unverified.
