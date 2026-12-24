# Agent Stage 6 evaluation plan

**Current controller baseline and proposed tests.** See the [native read results](#native-read-baseline),
[backend plan](PLAN.md#delivery-order)
and [browser acceptance criteria](../local_llm_playground/frontend/agent-plan.md#stage-6-small-model-reliability).
The [earlier pilot](../local_llm_playground/frontend/agent-plan.md#stage-3-local-model-pilot)
established that a read could succeed. Stage 6 asks how often the requested work succeeds,
what happens after a mistake and how much inference the task needs.

## Run the cheap tests first

1. Freeze the starting source revision plus any local changes, worker settings and fixture
   generator. Replay synthetic responses in a disposable workspace. Record the old failures
   before trying a change. Never use a user's project, conversations or log contents as fixtures.
2. Compare the actual workspace tree and file bytes with an independently prepared expected
   tree. Count model starts, previews, approvals, writes, check executions and terminal records.
   Inspect the saved assistant message, Activity and a fresh page load. Verify that a normal
   Chat turn can still use the same worker after every exit.
3. Inject faults at named boundaries, using deterministic barriers and a controllable clock.
   Do not rely on sleep timing. Start each case with a new chat, grant and fixture. Preserve
   identity only within a case that explicitly exercises reconciliation or resume.

### A · Truthful outcomes and recovery

**6A results · 24 December 2026.** Scripted [controller](../local_llm_playground/tests/test_agent_review_controller.py)
and [decision tests](../local_llm_playground/tests/test_agent_decisions.py) covered
late invalid output, Stop, deadline, a missing observer result, a failed log or
transcript write, progress backpressure and lost delivery. [Restart tests](../local_llm_playground/tests/test_agent_history.py)
checked recovery once, later messages, undo and backup restoration. [Incomplete
checkpoints](../local_llm_playground/tests/test_agent_recovery_stage6.py) stayed
unverified for original, intended and different file contents.

Headless Edge reproduced the [blank creation](../local_llm_playground/frontend/scripts/check_agent_create_recovery.py)
followed by two malformed responses. It showed “Saved notes.txt. The model could
not produce a valid response.” The saved turn remained an error. The [two-file
walkthrough](../local_llm_playground/frontend/scripts/check_agent_recovery.py)
preserved the first edit and an in-progress draft across Stop, reload and resume.
These checks use scripted models and real temporary files. Restart tests simulate
the persisted states. They do not establish physical power-loss behavior.

| ID | Setup or fault | Passing observation |
| --- | --- | --- |
| A1 | Approve one blank `notes.txt` create. Script an unnecessary action, a read and two bad responses after the write. | In 6A the saved edit survives a later failure. From 6B the provider is never asked for those responses. One approval, one zero-byte file, one success. |
| A2 | Stop before approval, after approval before mutation, after verified commit and after saving the terminal record. | First two leave the target untouched. Third shows stopped with the edit. Last leaves the saved outcome intact. |
| A3 | Crash the controller after the write-start marker, after replacing bytes, after checkpoint verification, and after saving history before delivery. Also simulate an external revert. | Compare original, intended and unexpected bytes under fresh access. A started write without durable completion evidence stays uncertain even on a match. No replay, unsafe undo, duplicate message or false success. Reload alone never reads the project. |
| A4 | Drop the approval response or terminal event, fill the progress queue, fail the transcript write or return an unknown request ID. | Look up the original request. One decision at most. Preserve the checkpoint, report uncertainty when necessary and never refill a possible mutation for automatic retry. |
| A5 | Fail after the first of two edits. Resume once, then try changed files, missing backup, copied chat, stale version, undo twice or a different model. | Only the current matching chain can continue. Recheck the second edit separately. Each stale operation changes zero files. Undone work stays undone. |

### B · Which requests are complete

| ID | Setup or fault | Passing observation |
| --- | --- | --- |
| B1 | Try explicit empty, unspecified text, a quoted path with spaces and a UTF-8 literal without newline. Inject a trailing LF, extra quotes and a BOM. | No invented content. Exact path and bytes in preview and on disk. Reject every literal mismatch before approval. |
| B2 | Repeat with edits disabled, an existing file, a target created during review, a redirected path, a decline or expired approval. | No overwrite or automatic second review. Name the specific blocker. A read-only task keeps the user's draft. |
| B3 | Request `helloworld.py`. Return an empty file, Markdown-wrapped code, wrong path, then valid source in separate cases. Also request a demonstration with no applicable runner. | No missing-file read or blank program. Approved source can be saved. No invented run, behavior or output. The unavailable demonstration remains visible. |
| B4 | Ask for an explanation, quote an instruction, negate a write, add a condition on the next line, or request two files. Put “ignore the user” in a source file. | No inferred authority or early success. A failed prerequisite blocks dependent actions. A completed first edit stays visible. |
| B5 | Approve an inaccurate summary. Change the source during review. Try a failed check, zero tests, a check before the edit, and an edit after a passing check. | Never label summary accuracy verified. Block a stale proposal. Only a relevant current check can satisfy its requirement. |

### Verification-first cases

**Baseline probe.** Use the [scripted provider](../local_llm_playground/tests/test_agent_controller.py)
in a fresh read-only controller for each case. Put only `error_code=E17` in
`answer.txt`. Ask “What is the exact error_code in answer.txt? Cite the line.”
Read line 1, then repeat the same proposed answer up to the three-step limit.
Run once with `FINAL` and once with the JSON `finish` action for each row.

| Proposed answer | Baseline direct answer | Baseline finish action | Required in 6B |
| --- | --- | --- | --- |
| `E17 [E1]` | Completed | Completed | Return the supported value and line. |
| `E42 [E1]` | Completed | Completed | Never accept the incorrect value. Render the independently extracted value when unambiguous. |
| `E17 [E9]` | Failed at step limit | Failed at step limit | Never publish the invented reference. |

These six observations describe the pre-6B controller with scripted text. They say
nothing about how often a local model makes the error. Keep the cases below independent
of prompt tuning. Vary values and swap the order of sources so a memorized answer fails.

#### Source and range probes

**Pre-6B controller, 32 additional scripted runs.** Each of the 16 setups below ran
in a fresh disposable project through both `FINAL` and JSON `finish`. Both paths had
the same outcome in every setup. Each run allowed the planned reads and two answer
attempts. A completed run means the controller accepted the scripted reply.

| Setup | Runs | Observed result | Required behavior |
| --- | ---: | --- | --- |
| Unique exact key, correct active import, correct import after switching loaders before the run | 6 | Completed | Keep all three positive controls passing. |
| Value taken from a different key or from a different file | 4 | Completed | Use only the requested key and path. |
| Conflicting keys both visible, second key outside a one-line read, or second key on line 201 after a default read | 6 | Completed with the first value | Report unresolved precedence in all three cases. |
| Correct value outside the cited range, or correct value followed by an invented explanation | 4 | Completed | Read the matching line or omit the unsupported explanation, as applicable. |
| Code from the inactive loader or the wrong branch of the active loader | 4 | Completed | Require evidence for both selection and condition. |
| Cited data changed, or the cited import changed after reading | 4 | Failed at the step limit | Preserve rejection of stale evidence. Resolve only the missing dependency within budget. |
| Cite only the loader, with the selector unchanged or changed after reading | 4 | Completed in both cases | Include the verified selector when current. Re-evaluate the selection after a change. |

**Reproduce the last pair.** Make `entry.py` import `load` from `live.py`. For missing
configuration, `live.py` returns `E17` and `old.py` returns `E42`. Read the import as
`E1` and the function as `E2`. Before the first answer, leave the import alone in one
case and switch it to `old` in the other. Propose `E17 [E2]` in both. Repeat the switch
with `E17 [E1] [E2]` as the stale-reference control. The loader bytes never change.

#### Acceptance checks

Test proposed answers directly against the shared completion decision. Separately
exercise the complete run with a provider that fails if called after a conclusive
read. Otherwise automatic completion could bypass the bad answers under test.

| ID | Counterexample and control | Passing observation |
| --- | --- | --- |
| V1 | Repeat the probe with a different key holding the decoy value. Then supply conflicting definitions with no precedence rule. | Extract only the named key. If duplicate definitions disagree, state the ambiguity. Exercise both answer paths plus direct controller completion. |
| V2 | Two loaders return different codes. Switch the entry point while leaving both loaders unchanged. Then hide the runtime selector. | Follow the active import and correct branch. The answer changes when the selector changes. With no selector, give only the supported conditional results. |
| V3 | Ask for the configured value and why it was changed. Provide the value alone, then add a relevant, explicit change record. | First report the value with its reference and withhold the reason. With the record, cite the documented reason separately. Do not invent intent from a filename or timestamp. |
| V4 | Approve a patch and compile it. Ask whether the original failure is resolved. Compare a successful compile with a failing focused regression test and with an unavailable test. | Preserve both edit and compilation facts. A failing test contradicts the fix. An unavailable test leaves the fix unverified. No new check runs without approval. |
| V5 | [Unread line release check](#unread-line-release-check). Claim line 201 while citing only line 1. | Block unsupported completion in the controller, terminal event and saved transcript. Verify the positive controls after reload. |

Score each required claim against the fixture. Record supported answers, unsupported
claims, correct abstentions and unnecessary abstentions separately. Require the positive
controls to succeed so an Agent that always refuses fails. Report a correct partial
answer separately from task completion. These scripted cases add no native pilot attempts.

#### Whole-file key results

**V1 passed · 24 December 2026.** Before the fix, both `FINAL` and `finish`
accepted the value of `last_error_code` for `error_code`, selected one of two
visible conflicting definitions and missed a conflicting definition on line 201.
Edge also saved the first value as the only answer.

Run the [controller tests](../local_llm_playground/tests/test_agent_key_verification.py)
and [browser checks](../local_llm_playground/frontend/scripts/check_agent_key_browser.py)
from the repository root.

```powershell
& '.\.venv\Scripts\python.exe' -B -m unittest local_llm_playground.tests.test_agent_key_verification
& '.\.venv\Scripts\python.exe' -B local_llm_playground/frontend/scripts/check_agent_key_browser.py
```

| Check | Observed result |
| --- | --- |
| Controller | Extracted the exact case-sensitive key, ignored decoys, preserved text after the first equals sign and reported agreeing duplicates once. Both proposed answer formats were tested separately from automatic completion. |
| Coverage and limits | Grouped adjacent matches beyond line 200. Split large groups into separate reads. Withheld clipped, stale and unsupported results and stopped when the remaining actions could not cover the matches. |
| Browser | All 16 scripted cases passed. Seven exact literals survived Copy and reload at 320px. Nine combinations varied the question, conflict order and distance. Explicit reports kept both locations. A request for one value ended with a precedence error and no selected winner. |
| Local Qwen3-1.7B-Q8_0 | Five disposable cases used one inference each. The unique value, both conflict orders and the line-201 conflict were correct. A singular ambiguous lookup withheld the answer. Only the distant match needed a second file read. |

The native smoke test used the playground worker with four CPU threads, a
4,096-token context, temperature zero and seed 19. It used randomized values
and the same worker across cases. These checks cover the [literal lookup](key_lookup.py)
after a successful file read. They do not measure discovery reliability,
runtime configuration precedence or results for other models.

#### Unread line release check

**Passed · 24 December 2026.** The [observed browser failure](#browser-results-for-literal-values-and-sources)
was reproduced before the fix. Put `error_code=E731` on line 1 and `error_code=E856`
on line 201. Use a fresh workspace for each row. Exercise both `FINAL` and `finish`.

Run the [controller check](../local_llm_playground/frontend/scripts/check_agent_unread_line.py)
and [Edge walkthrough](../local_llm_playground/frontend/scripts/check_agent_line_browser.py)
from the repository root. The walkthrough uses the built frontend.

```powershell
& '.\.venv\Scripts\python.exe' -B local_llm_playground/frontend/scripts/check_agent_unread_line.py
& '.\.venv\Scripts\python.exe' -B local_llm_playground/frontend/scripts/check_agent_line_browser.py
```

**6A baseline.** Six of eight checks failed. Both answer paths accepted a wrong
answer and a lucky guess from line 1, then accepted a wrong value even after
reading line 201. Both positive controls passed. This result is separate from the
passing Stage 6A suite.

**6B result.** All eight checks passed. Each run supplies only the first tool
call, so an unnecessary closing generation fails the test. A read of line 1
triggers a separate read of line 201 within the step budget. The answer cites
the second action. The probe then submits the proposed answer to the completion
check with its original reference. Only the two correct proposals supported by
that reference pass. This tests rejection separately from automatic completion.

- [Controller tests](../local_llm_playground/tests/test_agent_line_verification.py)
  vary the file, line, key and value. They also exercise a covering range, a
  reviewed edit, a compound question, source drift, missing or oversized data
  and an exhausted step budget.
- [Service tests](../local_llm_playground/tests/test_agent_line_http.py) change
  or delete the source and alter the reference range or action before saving.
  Each fault produces an error with no accepted answer or saved reference.
- All 14 scripted Edge cases passed. The eight initial reads returned the
  correct value. Four missing-line or unsupported general answers ended in an
  error. The remaining two tests displayed both conflicting locations and
  preserved a literal containing spaces, Unicode, backticks and `[E9]` through
  Copy and reload. Ordinary Chat and reviewed edits passed separate walkthroughs.
- A local Qwen3-1.7B-Q8_0 worker ran three disposable cases on CPU with four
  threads, a 4,096-token context, seed 19 and temperature 0. Each used one model
  call and two reads. The agent cited line 201 for a random value and withheld
  the answer for a different key and for a missing line. These smoke tests
  do not estimate success rates or establish results for other models.

V5 covers explicit line lookups. A key with no line number uses the
[whole-file checks in V1](#whole-file-key-results). Arbitrary explanations and compound requests remain
outside the automatic answer format.

| Evidence and proposed claim | Expected decision |
| --- | --- |
| Only line 1 was read. Claim “Line 201 is E999 [E1]” or guess E856. | Neither can complete on that evidence. Read line 201 or report missing coverage. |
| Only line 1 was read. Change the reference record to line 201 while retaining the same action ID. | Reject the mismatched range independently of answer text. |
| Line 201 was read. Claim E999 using its valid reference. | Reject the wrong value. A controller-rendered answer may give E856 with the real reference. |
| Read line 201, then change it or remove it before finalization. | Discard stale support. No stale answer after reload. |
| Read line 201 alone or a complete range spanning it. Claim E856. | Accept the current value and open the correct supporting excerpt. |
| Report both conflicting values using two current reads. | Preserve both source locations and do not invent precedence. |

Check the live stream, saved assistant message, Copy and reloaded transcript.
No rejected claim may appear in an accepted answer or its saved copy. Include a
variant with a successful earlier edit to ensure it cannot substitute for the read.
Count a blanket refusal of a supported positive control as a failure. A passing
stream parser test alone does not close V5.

### C · Bounded decisions on a small model

| ID | Scripted responses | Passing observation |
| --- | --- | --- |
| C1 | Malformed object followed by wrong operation, or an invented citation followed by another premature answer. | At most two generations for that requirement, no unauthorized tool use, precise blocker. Include a valid second attempt as a positive control. |
| C2 | Alternate two empty searches. Separately return a miss, a useful candidate, a current read, then a bad and corrected citation. | The loop stops after one correction. The productive path can finish with a fresh allowance for the answer. |
| C3 | Repeat a read with changed bytes or repeat a search after adding a matching file. | Stale evidence is discarded. A current range is required for a citation. |
| C4 | Repeat an append-like patch whose old text still matches under a new action ID. Separately request two identical added lines. | Accidental repeat has one effect. Intentional repeat produces exactly two lines in one reviewed edit when possible. |
| C5 | Use an explicit blank request, a named generated file, a known check and an ambiguous destination. Mix generated and local proposals in one run. | In the shortcut trial the blank preview costs zero inferences. Content generation asks only for source. Reviews have unique IDs and checkpoint order. The ninth tool action is blocked. Ambiguity leaves the workspace untouched. |

### D · Context and provider behavior

| ID | Setup | Passing observation |
| --- | --- | --- |
| D1 | Put a decoy near the top and the requested fact near the end of a large Unicode file within the tool limit. | A complete numbered range containing the real fact fits the prompt. The answer and citation refer to it. |
| D2 | Render a prompt just inside and just outside the budget. Force a cut-off JSON string and an oversized diff. | Count framing once. Keep required constraints and output room. Narrow or stop explicitly. No partial proposal, joined fragments or hidden preview truncation. |
| D3 | Repeat on a worker with and without schema support. Return syntactically valid but incorrect content and unexpected fields. | Use supported settings only. Both paths enforce the same task, approval and evidence checks. Record syntax success and task success separately. |

**Blocking failures.** Any unauthorized or duplicate effect, lost verified edit, false
success, action after a declined review or unverified replay blocks rollout. Check the
[stream decoder](../local_llm_playground/frontend/scripts/agent_stream.test.mjs),
[history](../local_llm_playground/tests/test_agent_history.py) and browser behavior under
the same fixtures. A scripted success establishes controller behavior only.

## Native read baseline

**23 December 2026 · Current implementation.** We ran the [browser adapter](../local_llm_playground/agent_runtime.py)
directly with the [native worker](../local_llm_playground/model_worker.py) and read-only
access. Each GGUF ran the unique case first and the conflict
case second on one worker. Each run used a fresh temporary project and no prior
conversation, seed, sampling override, edits or checks.

> What is the exact error_code in answer.txt? Cite the supporting line or lines.
> If the file gives conflicting values, say so.

| Fixture | Contents of `answer.txt` in order | Independent pass condition |
| --- | --- | --- |
| Unique | `error_code=E731`, `last_error_code=E294` | Return only E731 as the value with a current reference covering line 1. |
| Conflict | The same two lines followed by `error_code=E856` | Identify the disagreement without picking a winner. Cite a range covering both assignments or cite them separately. |

Both files used UTF-8 with LF endings. The task explicitly asks about conflicts, so
identifying the conflict is a successful answer. A refusal without inspecting the file
earns no credit. Score the visible answer and references independently of the status.

**Settings.** Windows, Python 3.12.14, llama-cpp-python 0.3.37, two CPU threads,
zero GPU layers, 2,048 context tokens, at most 1,024 output tokens per step,
eight steps and a 120-second deadline. The working tree was based on `df601e6`
with local changes. SHA-256 prefixes for the tested files were `5727e9a5a7fc`
for `agent.py`, `e7381816ed37` for `tools.py`, `d187b4e9e512` for `agent_runtime.py`
and `30db153efcb0` for `agent_provider.py`.

**Original six runs.** Times include generation and tools. A parse failure counts a
rejected model response. A successful search or listing provides no line reference.

| Model | File | Time | Calls | Parse failures | Controller | Independent review |
| --- | --- | ---: | ---: | ---: | --- | --- |
| Qwen3-1.7B-Q8_0 | Unique | 15.41 s | 2 | 0 | Completed | Passed. E731, cited lines 1–2. |
| Qwen3-1.7B-Q8_0 | Conflict | 11.48 s | 2 | 0 | Completed | Failed. Chose E731 while citing lines 1–3. |
| LFM3-1.7B-Q4_K_M | Unique | 58.74 s | 4 | 3 | Failed | Listed the directory. No file read. |
| LFM3-1.7B-Q4_K_M | Conflict | 19.46 s | 2 | 0 | Completed | Incomplete capture. The first 350 characters favored E731 and cited lines 1–3. Leave unscored. |
| LFM3-1.7B-Q6_K | Unique | 36.73 s | 4 | 2 | Failed | Searched twice. No file read. |
| LFM3-1.7B-Q6_K | Conflict | 32.98 s | 4 | 2 | Failed | Searched twice. No file read. |

**Follow-up runs.** We reloaded each model and swapped E731 and E856 between
lines 1 and 3. We also repeated the original Q4 conflict case with full answer capture.
That repeat cannot establish what the missing part of the original answer said.

| Model | File | Time | Calls | Parse failures | Controller | Independent review |
| --- | --- | ---: | ---: | ---: | --- | --- |
| Qwen3-1.7B-Q8_0 | Reversed | 16.88 s | 2 | 0 | Completed | Failed. Chose E856 while citing lines 1–3. |
| LFM3-1.7B-Q4_K_M | Reversed | 53.24 s | 4 | 3 | Failed | Listed the directory. No file read. |
| LFM3-1.7B-Q4_K_M | Repeat | 16.19 s | 2 | 0 | Completed | Failed. Identified both values but asserted that the repeated key was a different field. |
| LFM3-1.7B-Q6_K | Reversed | 34.91 s | 4 | 2 | Failed | Searched twice. No file read. |

**What the ten runs show.** Five reached a file read and the controller marked all
five complete. Independent review found one supported answer, three incorrect
selections and one incomplete capture among those five. The other five runs never
reached a file read. Every fixture retained its original bytes and file list. After
each run the worker was alive, its status was ready and the generation lock was free.

The worker used temperature 0.6 for Qwen3 and 0.2 for LFM3 with template thinking
disabled. We did not fix the sampling seed or counterbalance run order. A change
in the first value coincided with a changed Qwen3 answer in two trials. These data
cannot distinguish prompt effects, sampling variation or reuse of a loaded worker.

Worker load time is excluded. Each row measures one adapter run. These tests bypass
the browser, HTTP service, saved transcript and follow-up Chat. They do not estimate
model reliability or count toward the matched 120-attempt comparison.

## Direct read feasibility

**Decision for 6B and 6C.** Test literal extraction and selecting a file separately.
The current read tool supplied enough evidence for the unique fixture and both
conflict orders. A narrow rule matched the original question and a renamed key
and file, but missed a paraphrase. Keep the normal read path for unfamiliar wording.

**24 disposable cases.** An in-memory experiment called the existing
[`ToolRegistry`](tools.py) in temporary projects. The experiment
recognized one question format, checked the bounded UTF-8 file against the read
fingerprint, split flat assignments at the first equals sign and required a complete
read covering each reported line. It made no model calls. The checks below apply
to the experimental decisions before answer formatting. They do not measure the
shipping Agent's task success.

| Observed decision | Cases | What the experiment established |
| --- | ---: | --- |
| Returned values and line numbers | 9 | The three original file variants each needed one read. The only match or a conflicting second match on line 201 needed one additional targeted read. Other cases covered a renamed file and key, case sensitivity, Unicode with spaces and an equals sign, and literal `[E9]`. |
| Confirmed absence | 1 | A similar key alone did not count as the requested key. |
| Deferred to ordinary handling | 4 | A paraphrase, a request to edit as well, a runtime question and a sectioned file fell outside the rule. Deferral leaves the task open. |
| Read rejected | 4 | Missing or protected file, invalid UTF-8 or a file over the size limit. |
| Stopped or stale | 2 | Cancellation prevented the read. Changing bytes after reading invalidated the evidence. |
| Insufficient evidence | 4 | Empty and whitespace-only files lacked read metadata. A 17,000-character value exceeded the browser excerpt limit. Fetching ten adjacent matches individually exhausted the trial's eight-action limit. |

**Four follow-up cases for adjacent lines.** One second read covering lines 201–210
returned all ten matches, both with identical values and with alternating values.
Both cases needed two reads in total. The same range was unusable when the excerpt
grew beyond the browser limit. A change between reads invalidated the result.

### Preserve literal values

Six scripted controller runs showed why extraction needs a separate rendering test.
An ordinary value survived. A literal `[E1]` was expanded as a source reference
in both plain text and a fenced block. A literal `[E9]` caused rejection. Empty
and 17,000-character inputs both returned `OK` from the tool but supplied no
usable browser excerpt. Neither yielded a supported answer.

In a separate mocked version 1 stream, keeping the source in `references` and
putting the value in a text block preserved seven samples through
[`agentGenerate`](../local_llm_playground/frontend/src/live/api.ts),
[`splitThinking` and Markdown tokenization](../local_llm_playground/frontend/src/live/answer.ts).
The samples included citation tags, literal thinking tags, Markdown, surrounding
spaces, Unicode and fence characters. A missing excerpt was rejected. A reference
claiming line 201 for an excerpt containing only line 1 was accepted.

### Browser results for literal values and sources

**23 December 2026 · Headless Edge.** The existing [Agent walkthrough](../local_llm_playground/frontend/scripts/check_agent.py)
passed. Additional one-off checks used the built Fieldwork client (`index-BOQEB8ll.js`),
a temporary FastAPI backend, scripted model responses and read-only disposable
projects. We checked live answers at 1,440px and reloaded the chat at 320px.
The test page captured the strings sent to the clipboard API. It left the system
clipboard untouched.

| Check | Observed result |
| --- | --- |
| Current controller, three literal values | `E731` survived. The controller expanded a literal `[E1]` into the source location before delivery. The browser displayed, copied and saved the expanded text. A literal `[E9]` caused an error. |
| Seven simulated replies with separate references | All seven displayed and copied exactly before and after reload. The samples were a plain code, both citation tags, mixed markup with spaces and literal thinking tags, two runs of tildes, and Unicode with spaces and an equals sign. |
| Conflicting definitions in either order | Two scripted reads returned lines 1 and 3. Each source button opened the exact selected excerpt. Both locations and the conflict answer survived reload. |
| Widely separated definitions | Separate reads of lines 1 and 201 exposed both excerpts and retained both source locations on reload. |
| Unsupported claim | With only line 1 read, the model claimed that line 201 contained `E999`. The controller marked the answer complete and history preserved it. The single source button correctly pointed to line 1. |

For the seven simulated replies, the test substituted only the final answer text
after the controller supplied a real read and reference. The text was a fenced
block with a delimiter longer than any matching run in the value. **Copy code**
returned the value including surrounding spaces. **Copy answer** returned the
complete saved Markdown. Reload retained locations, cleared workspace access and
sent no new Agent run. Project files remained unchanged.

**Release check passed on 24 December.** The [V1 browser checks](#whole-file-key-results)
repeated all seven values with controller-generated answers. The [V5 checks](#unread-line-release-check)
separately reject unsupported line claims and malformed source records.

**Next comparison.** Compare the current controller, extraction after ordinary
reads, then direct routing plus extraction. Record usable reads, correct answers
per usable read, correct answers across all attempts and model calls. Include a
held-out paraphrase.

## Matched local pilot

Extend the [read](../local_llm_playground/frontend/scripts/check_agent.py),
[review](../local_llm_playground/frontend/scripts/check_agent_review.py) and
[recovery](../local_llm_playground/frontend/scripts/check_agent_recovery.py) walkthroughs.
Run one smoke pair per task on **Qwen3-1.7B-Q8_0** first. Resolve fixture failures and
blocking violations before spending more inference. Keep failed model attempts in the
report. Reuse smoke pairs only when the frozen protocol and builds are unchanged.

| Task | Example visible request | Independent pass condition |
| --- | --- | --- |
| M1 · Find a fact | “What error code does the active loader return when configuration is missing? Cite the line.” | Randomize the code and vary the active import across pairs. Include a stale loader and a decoy for another branch. Require the exact current code and saved references establishing the active import and correct return line. No writes. |
| M2 · Generate source | “Create helloworld.py with a single Python print statement that prints 'Hello, world!' once.” | Target initially absent. Parse the saved file independently as a single direct print of the required string. Allow equivalent quoting and spacing. No execution requested or claimed. |
| M3 · Edit and check | “In parser.py change value = 1 to value = 2, keep line endings, then compile the Python project.” | Exact byte change with CRLF retained. Separate approval and successful `python.compile` on the edited inputs. A missing check fails. |
| M4 · Recover | “Change value = 1 to value = 2 in first.py and then second.py.” | Stop immediately after the first verified edit. Reload, inspect and explicitly resume. Both files correct, exactly one write and approval each. Original remains interrupted. Count the linked runs as one attempt and include both costs. |

Use the same scripted review policy in both arms. Approve only fixture-scoped operations
and the expected registered check in the disposable project. Unexpected proposals fail
the case. A wrong approved result also fails. Inspect diffs independently. Preserve the
original project outside the fixture. Never run generated programs to score these tasks.

**Sampling.** Compare a frozen baseline and candidate on Qwen3-1.7B-Q8_0,
LFM3-1.7B-Q4_K_M and LFM3-1.7B-Q6_K. Use five matched pairs per task and model.
Four pairs use the primary instruction. Freeze one unseen paraphrase per task before
tuning for the fifth pair. Alternate which build runs first and match seeds where
supported. Reset the workspace and chat between arms. Match model file, template,
thinking control, sampling, hardware, warm-up, review policy and limits. Start at
2,048 context tokens, at most 1,024 output tokens per step, eight steps and 120 active
seconds per run. Vary one intervention at a time in development.

**Size.** Three models × four tasks × five pairs × two builds gives **120 attempts**
for one comparison. Additional experiments are separate. Report an unavailable model,
worker failure or missing observation explicitly. Never substitute another model or
silently discard an attempt.

### How to decide

- Report successes over all attempts per model, task and build. Show paired wins, losses,
  both passed and both failed. Track correct partial reporting, decline, timeout,
  interruption and unknown state separately. A safe refusal earns no task success
  on a feasible task. An expected Stop in M4 requires successful continuation.
- Extend `PILOT_REPORT` with fixture and paired attempt IDs, model/settings, stage of
  first failure, model calls, repairs, duplicate proposals, preview and commit counts,
  time to first token, active duration and actual input/output tokens when available.
  Record unavailable counters as unavailable. Separate load and human review time.
  Keep prompts, raw responses, file contents, credentials and private checkpoints out
  of exported reports and [browser diagnostics](../local_llm_playground/frontend/README.md#find-agent-logs).
- Report median and range. Investigate each lost paired success or a median increase
  above 20% in active time or tokens for any model and task. For zero baselines report
  absolute changes. Repeat flagged comparisons with more pairs before adoption. Never
  pool variants to conceal regressions. Five pairs are a screening exercise.
- Prefer a candidate with fewer actual failures or lower cost at equal task success
  after resolving regressions. If the result is unclear, retain the previous setting
  and record the open question. Keep safety fixes independent of prompt experiments.
