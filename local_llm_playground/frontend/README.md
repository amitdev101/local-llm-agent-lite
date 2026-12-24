# Fieldwork · Local chat

This directory contains the default browser client. [Agent mode](#ask-agent-about-a-project) can answer project questions and [propose edits and checks](#review-edits-and-checks). The [standalone client](../frontendStandalone/) serves the classic interface.

## Run with a local model

Fieldwork is the default playground. Run this from the repository root.

```powershell
python local_llm_playground/main.py
```

The launcher opens [Fieldwork](http://127.0.0.1:8000/frontend/). The [server root](http://127.0.0.1:8000/) serves the same app. Existing commands with `--frontend2` still work. To open the [original playground](http://127.0.0.1:8000/classic/), use `--classic` or follow **Original playground** in Fieldwork.

The launcher reuses a working Python environment. If dependencies are missing, it creates or reuses `local_llm_playground/.venv` and installs the [runtime packages](../requirements-runtime.txt) there as needed. First-time installation may require internet access. The repository includes the built app in `frontend/dist/`, so you can start it without Node.js. See the [playground guide](../README.md) for setup details.

### Start a chat

1. Put a GGUF file in the repository's `models/` folder or use **Local models → Get models** to download one.
2. Click the model name below the message box or the status at the top. Choose a model, set context size, GPU layers and CPU threads, then click **Load**. Use **0** GPU layers for CPU inference. If memory is tight, start with a small context such as **2,048** tokens. Select **Reload** to apply changes to the current model.
3. Send with Enter. Shift+Enter inserts a line break. **Tune response** opens system instructions, sampling controls, supported thinking options and the Ctrl/Cmd+Enter preference. **Context** estimates prompt size while the model is idle.
4. Enter a follow-up during generation to queue it. **Stop** or Ctrl/Cmd+Shift+X stops the current reply and pauses the queue. **Retry** reuses the last interrupted prompt. **Resume queue** restarts pending prompts with the model captured when you queued them.

The two clients use the same server, saved chats, model and load settings. Opening Fieldwork automatically loads a saved model if it is still available and the server allows it. Manual unload suppresses this until the server restarts. One generation can run at a time. Only the tab that started an Agent run can stop it with the Stop button.

### Ask Agent about a project

1. Load a local model. Open the **Chat** menu beside the model picker and select **Agent**.
2. Click **Choose folder**. Accept the suggested folder, pick a recent workspace, or enter a full path and click **Check folder**. Confirm the path and select **Use workspace**.
3. Ask a specific question, such as “Where does this project validate a model path? Cite the lines that handle a missing file.” Send the task and follow the file reads in **Activity**.
4. Select a file and line range below the answer to inspect the excerpt the model read. **Back to Chat** keeps the model loaded. **Edit task** lets you revise the question before sending a new run.

The **Workspace folder** field remembers up to ten confirmed paths in this browser and preselects the last one you used. If there’s no history or the last folder is missing, Fieldwork creates or reuses `workspaceLLM/` in the repository root. Open **Recent workspaces** and click **Clear** to forget saved paths. Your files stay in place. Reloading clears workspace permissions.

Agent starts with read-only access. It can list, search and read files in the selected project. A citation confirms which lines the model read. Check the excerpt to judge its conclusion. If the model cannot provide a valid source, try naming a file or narrowing the question.

For an exact lookup, try “What exact error_code is on line 201 of answer.txt?” Agent can read the requested line separately if the first excerpt misses it. It checks the file and the exact `error_code=` assignment and shows the value with its source. If the line is missing, the key differs or the source changed, Agent withholds the answer. Ask for an explanation separately.

If you don’t know the line number, try “What is the exact error_code in answer.txt? If the file gives conflicting values, say so.” Once Agent reads the file, it checks the whole file for that case-sensitive key. It shows matching definitions and their locations. If you ask for a single value and the definitions disagree, Agent asks for a precedence rule. This lookup supports plain UTF-8 `key=value` files. Sections, interpolation and runtime overrides need separate checks.

Each task starts with the text in the composer. Include any context you need, or use **Start from plan** to prepare an editable draft. Agent skips prior turns, attachments, web search and the chat queue. **Stop** ends the current run. If the connection drops, Fieldwork checks for a saved result without resending the task.

Agent has a two-minute run limit that pauses during review. When the model's template supports a thinking switch, Agent turns thinking off for its own calls. Chat keeps your settings. The [local model pilot](./agent-plan.md#stage-3-local-model-pilot) covers Qwen3 and two LFM3 variants.

The conversation keeps the question, answer, file locations and activity summaries. Live excerpts and folder access expire on reload. Reconnect the folder and send a new task to read the files again. The [integration plan](./agent-plan.md) covers the runtime and verification checks.

### Review edits and checks

Try “Create a Python file named helloworld.py that prints Hello, World!” in an empty folder. If you send a direct file creation request with edits disabled, Fieldwork keeps it in the composer. Click **Open workspace**, enable **Review file edits**, choose **Use workspace**, and send again. Check the proposed file before choosing **Approve once**. **Send read-only** lets you ask for an explanation with edits and project checks disabled for that turn.

1. In **Agent**, click the folder chip or **Choose folder** and check the project path. Enable **Review file edits**, **Review project checks**, or both, then click **Use workspace**. These choices let Agent propose actions. Each action still requires a separate decision.
2. Ask for a small, specific change. For example, “In parser.py, rename the local variable result to parsed_value and run the Python lint check.”
3. Review the full target path and diff. Quoted lines show spaces and line endings, including `\r\n` and `\n`. **Approve once** applies only this proposal. If a file changes during review, ask for a fresh proposal. Agent skips edits that cannot fit in a complete preview.
4. For a check, review the registered profile, working directory, executable and arguments. **Only approve checks in projects you trust.** A test runner can execute project code with your account's permissions and affect files outside the selected folder. Agent cannot submit arbitrary shell commands. Inspect the result and any truncated output in **Activity**.

To approve with the keyboard, focus **Approve once** and press Space. Enter and closing the panel leave the request pending. **Review action** reopens it. A decision expires after two minutes. **Decline** or **Stop** prevents the pending action. Changes already applied remain on disk, even if a later check fails.

### Recover an Agent edit

An Agent run can stop or fail after saving a file. Check the saved paths and **Activity** before sending the task again. Fieldwork keeps a new draft you typed and avoids refilling a request that may already have changed the project.

Open **Review changes** beneath the latest Agent reply. After a reload, choose **Workspace settings**, reconnect the original folder and enable **Review file edits**. Load the same model file. The dialog lists the files created, edited or undone for this task.

If a write started but the Agent could not verify completion, undo and resume stay unavailable. Inspect the file before deciding what to change next.

- **Undo latest edit** names the file it will restore or remove. Choose **Confirm undo** to apply that one reversal. If the file or its backup changed, Fieldwork stops. Undo covers approved file edits only. A project check can have other effects.
- **Review and resume** starts a new run for an interrupted or failed task. It keeps your original request, checks completed file changes and asks again before each new action. Previously handled files, including edits you undid, are protected from repeat edits during resume. Start a new task to change one of those files deliberately.

Recovery is available on the latest turn of the original chat for edit-enabled runs recorded with this feature. A branch or imported backup does not carry recovery access. Permanently deleting the chat removes its recovery links. Private checkpoints under `local_llm_playground/data/agent/snapshots/` may contain previous file contents and remain on disk with the logs.

### Find Agent logs

In **Agent** mode, open **Raw logs** beside **Activity**. You can watch output arrive while the model is working or open the dialog afterward. Each entry shows the time and step. Follow a proposed answer through verification, see why it was rejected, or check which file lines the agent used. Some local models also stream a separate reasoning field. Treat these drafts as unverified. The final reply appears in chat, and approvals stay in **Activity**.

Scroll up to pause automatic scrolling and choose **Follow latest** to resume. Use the run selector to revisit up to five runs per chat in this tab. **Copy logs** copies the selected run, which may contain private project data. **Clear** removes that run's logs. During a run, it clears the entries so far and keeps listening. Long runs show a notice if entries are omitted.

Reloading clears the raw logs. They are kept in memory and excluded from chat history, backups and the daily log files.

#### Daily files

Open `single_model_agent/single_model_agent_data/logs/` and choose today’s date. Browser and terminal Agent runs share this folder by default. Filenames start with local time in hours, minutes, seconds and milliseconds. The run ID pairs each readable timeline with its JSONL events. Runs crossing midnight continue in the next day’s folder. Paths below are relative to the repository root.

| What to inspect | Location |
| --- | --- |
| Readable Agent timeline | `single_model_agent/single_model_agent_data/logs/YYYY-MM-DD/HH-MM-SS-fff-agent-<run-id>.log.txt` |
| Structured Agent events | Same folder and filename prefix with the `.jsonl` extension |
| Playground server messages | `local_llm_playground/logs/YYYY-MM-DD/HH-MM-SS-fff-playground.log.txt` |
| Browser recovery records | `local_llm_playground/data/agent/runs/<run-id>.jsonl` |
| Browser chat transcripts | `local_llm_playground/data/chats/<chat-id>.jsonl` |

Daily browser Agent diagnostics include step numbers, timing, tool names and outcomes. They omit prompts, model output and file contents. Event timestamps in JSONL use UTC. Terminal logs may contain project text. Use `--data-dir` to put terminal logs under a custom runtime directory.

From PowerShell at the repository root, follow the most recently updated Agent log with

```powershell
Get-ChildItem -LiteralPath .\single_model_agent\single_model_agent_data\logs -Recurse -File -Filter '*.log.txt' |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 1 |
  ForEach-Object { Get-Content -LiteralPath $_.FullName -Tail 20 -Wait }
```

Press Ctrl+C to stop following the file. A new run starts a new log.

If a log ends with `RunInterrupted`, search for the same run ID in the matching chat transcript. The assistant record includes the final status and, when available, the error message or interruption reason. New logs also record `RunTimedOut` when the Agent hits its deadline. Older browser timelines may still be under `local_llm_playground/data/agent/logs/`.

## Work with models, files and saved chats

Use Ctrl/Cmd+K to find chats by title. Pin a chat in its header. [Compare all four themes](../../README.md#fieldwork-themes) or open **Settings** to switch between Default, ChatGPT, Claude and GitHub Copilot. Drafts, appearance and per-chat response edits stay in this browser. Queues survive a refresh within the same tab. The server stores submitted messages. Fieldwork asks before repeating a saved web search on Retry or Resume.

| Action | Where to find it |
| --- | --- |
| Find a GGUF model | Open **Local models → Get models**. **Browse** offers a local catalog and accepts a public Hugging Face repository. **Browse files**, **Download**, **Resume** and **Retry** contact Hugging Face. **Downloads** shows progress and lets you pause or cancel a transfer. Use **Select model**, then **Load**. |
| Check capacity | **Get models → Hardware** shows available RAM and disk space, offers starting values for CPU inference and lets you set the server’s idle unload timer. Selecting the starter values leaves the current model running until you choose Load or Reload. |
| Write a longer prompt | **Expand editor** opens the same draft. Enter inserts a line break and Ctrl/Cmd+Enter sends or queues. **Tune response** can save response settings as defaults for new chats on this server. |
| Reuse instructions | **Add → Prompt library** contains prompts, profiles and sets. Use a shared field such as `{{topic}}` anywhere in a prompt or set. A set starts a fresh chat with the current model and response settings. Your previous draft stays put. Workspace tools and web search stay off for the set. |
| Add context | Choose the paperclip or drop files onto the chat. Select an attachment to inspect it. When the model is idle, open **Context usage → Preview draft context** to see the messages for the draft before any web search. |
| Find a turn | **Search chats** matches titles and messages. **Filters** narrows results by date or model. Click a result to jump to the message. **Answer actions → Bookmark** adds an answer to **Chat library → Bookmarks**. |
| Organize conversations | **Manage chat** in the header supports renaming, Markdown export, branch navigation, archive and Trash. **Chat library** includes Archived, Trash, Usage and Backups. Restore a chat to reopen it. Permanent deletion from Trash retains recorded usage. |

### Attachments and web search

Text and code files must be UTF-8 and at most 64 KiB each. PDFs and Office documents can be up to 10 MiB each. The playground server extracts their text locally. A large PDF prompts for a range of up to 200 pages. Scans need an OCR text layer. DOCX, PPTX and XLSX require MarkItDown in **Add → Add-ons**. Attachment text stays in this tab’s session storage until removed or sent. Another tab can see filenames and needs the missing files reattached or removed. Sending includes the extracted text in the saved conversation.

Configure SearXNG under **Add → Add-ons**. The optional local setup can download and run SearXNG. Testing a connection sends a test query. **Add → Web search** enables search for one prompt. Enter a separate query or leave it blank to use only the typed prompt. You can review the query and destination before dispatch. SearXNG can forward queries to external search engines. You can inspect returned sources in **Activity**.

Queued searches keep their original query through prompt edits and reloads. Edit the separate **Queued search query** field to change it. Cancelling confirmation leaves the item paused. Retrying a saved search requires fresh confirmation. **Add to draft without search** lets you review the original message and send it as a new turn.

### Backups

**Chat library → Backups** creates a JSON file with saved chat history, your prompt library and appearance. You can include draft text and token usage. Unsent file contents, queued prompts and workspace permissions are excluded. Treat a backup as private because submitted files, instructions and saved activity can appear in the history. Restore merges missing chats and library entries. Restoring usage, draft text or appearance requires a separate selection. Existing drafts are preserved.

## Long conversations and keyboard navigation

Long chats open at the latest 40 messages. **Show earlier messages** adds a page above your reading position. Use **Search chats** or **Bookmarks** to jump to an older result. Search returns up to three matching messages per chat and 60 results overall. From an older result, choose **Show newer messages** to read forward or **Jump to latest** to return to the end. The model context preview and Markdown export still use the saved conversation. Browser Find only sees messages currently displayed.

Tab past the appearance button to reach **Skip to message**. Press Enter to focus the composer or Tab again to scroll the transcript with the keyboard. Wide tables and code have their own keyboard scroll regions. In the composer, use the arrow keys to choose a slash command and Escape to keep the text. On narrow screens, **Manage chat** also includes Pin and Unpin.

## Syntax highlighting

Ask your model to put code in a Markdown block with a language label such as `python`, `ts` or `sql`. After the reply finishes, Fieldwork highlights the code locally in chat, saved replies and **Compare answers**. **Copy** in the block header copies just the code, including tabs and blank lines. The colors follow your theme in light and dark mode.

Highlighting is on by default. Open **Settings → Layout → Syntax highlighting** to preview a change, then choose **Apply** to save it. The [supported languages and aliases](./code-highlighting-plan.md#engine-decision) are bundled with Fieldwork. There is nothing extra to install. Unlabeled, unsupported, unfinished and very large blocks stay plain and copyable.

See the [Python example in Default](./docs/images/fieldwork-code.png) and the SQLite example in GitHub Copilot [light](./docs/images/themes/github-copilot-light.png) and [dark](./docs/images/themes/github-copilot-dark.png).

## Customize Fieldwork

Open the palette in the chat header or **Settings** in the history panel. The live preview also updates the current chat. **Apply** saves the look in this browser, **Cancel** or Escape discards the preview, and **Reset** previews the original defaults.

| Section | What you can change |
| --- | --- |
| Theme | Choose Default, ChatGPT, Claude or GitHub Copilot and Light, Dark or System. Each theme keeps its own accent. **Custom** accepts a separate six-digit hex color for each mode. Both colors must meet the contrast check before saving. |
| Layout | Start with Balanced, Reading or Workbench. Adjust the typeface, text size from 14 to 22px, line spacing, reading width, density, corners and inline response metrics. The Details button remains available when inline metrics are off. |
| Workspace | Set the history panel to open or collapsed. Choose adaptive or full-screen review, collapse successful reads and pin up to two commands above the message box. Pinning Workspace adds a shortcut to the folder picker. You still choose and authorize the folder separately. |
| Transfer | **Export JSON** downloads the current preview. **Import JSON** previews a version 1 appearance file up to 16 KiB. Review it and select Apply to keep it. Exports exclude messages, drafts, model settings, folder paths and access grants. |

### Bring over an existing theme

Use **Transfer → Use original playground theme** in the same browser and origin where you used the [original theme settings](../docs/themes.md). The preview reads only the saved theme and color mode. Fieldwork leaves the original app's preference record unchanged.

| Original preference | Fieldwork equivalent |
| --- | --- |
| Playground | Default |
| ChatGPT, Claude, GitHub Copilot | Same named theme |
| Light, Dark, Follow system | Light, Dark, System |
| Theme CSS, custom selectors, logos, labels and component positioning | Kept in the original playground. Fieldwork accepts only the values in its appearance schema. |

Fieldwork saves to `playground.frontend2.appearance.v1`. Earlier Fieldwork settings under `playground.frontend2.prototype.v1` are used when the new key is absent. If a record is unreadable, a warning appears and defaults keep the interface usable. The live build includes the [font and library licenses](./dist/licenses.txt).

## Work with a local project

Open **Commands** or press Ctrl/Cmd+K to find actions and chats. You can also type `/` in an empty composer. Escape dismisses the suggestions and keeps the text. Use `/focus` to hide the panels and **Exit focus** to restore them.

1. Choose **+ → Workspace**. Use the suggested folder, select a recent workspace, or enter a full project folder path and select **Check folder**. Confirm the path, leave **Read only** selected and choose **Use workspace**. The model can list, search and read eligible files inside the selected project. Tool support varies by model. Open **Activity** to see which actions actually ran.
2. Select **/plan** to draft a plan and verification steps. You can edit the prompt. This turn stays read-only even when changes are enabled, including when queued. **Exit plan** removes the restriction on an unsent draft.
3. To request an edit, select the folder chip, choose **Ask before changes** and confirm. Send a new prompt. Inspect the exact proposed edit or check, then **Approve once** or **Decline**. Select a line number to add a note to the draft. The note stays unsent. For an eligible edit, choose **Activity → Undo edit** and confirm the file. The server rejects undo if the file has changed since the edit.
4. To compare answers, load the desired model, then use **… → Run alternative** under a completed answer. Review settings and confirm. Fieldwork opens the original and alternative together when both finish. **Regenerate** keeps the original prompt and settings. **Edit prompt** starts a distinct conversation. **Compare answers** and `/compare` display saved results without starting inference.

Workspace access belongs to one chat in this tab. **Disconnect** removes access for future prompts. Reload clears access and ends live review. Approval requests expire after two minutes and cannot be approved from saved history. Queued workspace prompts require confirmation at dispatch. Retry and Resume default to tools off. An explicit read-only retry is available after you choose a folder again. Branches start with tools off and share the underlying files. The server stores tool activity in the conversation, which may include snippets of file contents.

## Offline design preview

Open [preview.html](./preview.html) in a desktop browser. The file includes the JavaScript, styles, fonts, illustration and sample data. You can copy it to another folder and open it offline.

This file preserves stage 1 of [the frontend plan](./plan.md). All replies, timings, model names, file changes and approval decisions are simulated. The preview makes no API calls. Applying an appearance saves it in this browser when storage is available. Reloading resets conversations, drafts, approvals and queues.

### Try the four sample screens

- **Chat** opens on Alpine color palette. Select a swatch to copy its color. Press Play beside the paused prompt to stream CSS. Type a follow-up and press Enter to queue it. Stop pauses the queue. Switch chats before sending to check draft retention.
- **Coding** is the pinned Streaming parser plan. Read the plan, check the access indicator and choose Review sample change.
- **Review** shows a fictional diff. Select a line number to add a note to your draft. Approve once to see Undo edit, or decline. The Demo menu can restart this scenario.
- **Settings** opens Appearance. You can also click the palette button at the top of the chat. Select **Default** for the original Fieldwork design, **ChatGPT** for a neutral chat layout, **Claude** for warm colors and serif replies, or **GitHub Copilot** for a compact developer workspace.

Each theme remembers its own accent. Light, Dark, System, layout and text size apply across themes. Apply saves the settings in the browser. Cancel or Escape restores the previous appearance. Reset previews the original Default theme with system color mode. Theme changes only affect the local interface. They do not connect to any of the named services.

Use **Demo** in the header for all screens, including the loading, error and 500-turn samples. Ctrl/Cmd+K searches titles, Shift+Enter inserts a newline and Ctrl/Cmd+Shift+X stops the current simulated reply.

## Development

Use Node.js 24 and pnpm 11.25.0 to change the frontend. Start the Python server from the repository root with `python local_llm_playground/main.py --no-browser`. In a second terminal, run these commands from `local_llm_playground/frontend/`. The live build also reads the shared [prompt presets](../frontendStandalone/presets.json).

```powershell
pnpm install --frozen-lockfile
pnpm run dev
```

Open the Vite URL with the `/frontend/` path. Vite proxies `/api`, `/classic` and `/assets` to the Python server at `127.0.0.1:8000`. To type-check and rebuild the production app, run the following commands.

```powershell
pnpm run check
pnpm run build
```

Keep the verified `dist/` output with the source. The [launcher](../playground_startup.py) checks that the entry page and its referenced scripts and styles are present. It does not detect source edits.

If the build is incomplete, the launcher tries `pnpm install --frozen-lockfile` and `pnpm run build`, using `npx` to run the pinned pnpm version when needed. If it cannot restore the build, it opens the classic playground at `/`. Restore `dist/` or rebuild it and restart the server to enable Fieldwork again. Launching with `--classic` skips the rebuild.

For the separate simulated app use `pnpm run dev:demo` or `pnpm run build:demo`. The latter writes `dist-demo/` and regenerates `preview.html`.

### Refresh the README screenshots

After building, run the [capture script](./scripts/capture_readme.py) from this folder with the repository Python environment, Playwright and Edge on Windows. It captures all four themes in light and dark mode plus mobile views using temporary sample conversations and a simulated model. The [gallery](../../README.md#fieldwork-themes) uses images from `docs/images/`. Add `--themes-only` for the theme gallery or `--code-only` for the three code examples.

```powershell
& '..\..\.venv\Scripts\python.exe' -B scripts/capture_readme.py
```

## Live checks

The [Stage 6 review](./adoption.md) describes the performance fixtures, known limits and the path back to the original client. From this directory, run the following checks after building. The clean rebuild uses the pnpm cache populated by the frozen install above. Run the benchmark separately from builds and other tests.

```powershell
& '..\..\.venv\Scripts\python.exe' -B scripts/check_build.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_rollback.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_accessibility.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_history.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_memory.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_performance.py
```

The benchmark writes `test-results/performance.json`. Use `--quick --client fieldwork` for a single-client diagnostic with one cold start.

The stream, highlighting and appearance tests use Node 24 and the installed frontend dependencies.

```powershell
node --experimental-transform-types --test scripts/live_stream.test.mjs scripts/agent_stream.test.mjs scripts/highlighting.test.mjs scripts/appearance.test.mjs
```

From this folder, use the repository environment with Playwright and Edge. The first command exercises FastAPI with deterministic inference. The second uses a temporary copy of a real model and needs enough free disk space for it. Substitute an installed filename as needed.

```powershell
& '..\..\.venv\Scripts\python.exe' -B scripts/check_live.py --screenshots
& '..\..\.venv\Scripts\python.exe' -B scripts/check_live.py --gguf '..\..\models\Qwen3-1.7B-Q8_0.gguf'
```

Both use temporary chats, configuration, a loopback port and a fresh browser profile. The tests check the production build and the original client at `/classic/`.

The feature checks below use disposable chat data, simulated inference and local substitutes for external services. The files test simulates document extraction and exercises the real attachment routes. These checks do not install add-ons, download real models or run a live search.

```powershell
& '..\..\.venv\Scripts\python.exe' -B scripts/check_files.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_models.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_prompts.py --screenshots
& '..\..\.venv\Scripts\python.exe' -B scripts/check_library.py
```

Use the appearance test to check the four sections at desktop and mobile sizes, change layout during a reply and exercise imports, exports and browser storage recovery. The highlighting test covers copying, selection, theme contrast, comparison panes, stopped replies and worker failures.

```powershell
& '..\..\.venv\Scripts\python.exe' -B scripts/check_appearance.py --screenshots
& '..\..\.venv\Scripts\python.exe' -B scripts/check_highlighting.py
```

The coding checks use a disposable Python project. The deterministic run exercises workspace permissions, planning, approvals, conflict handling, undo, branch recovery and mobile review. The optional model run asks one read-only question and reports the observed call and answer.

```powershell
& '..\..\.venv\Scripts\python.exe' -B scripts/check_workspace_history.py --screenshots
& '..\..\.venv\Scripts\python.exe' -B scripts/check_coding.py --screenshots
& '..\..\.venv\Scripts\python.exe' -B scripts/check_coding.py --gguf '..\..\models\Qwen3-1.7B-Q8_0.gguf'
```

### Agent verification

The Agent check uses a temporary project with a random error code and a decoy file. It verifies the answer, source lines, saved history, unchanged files and a follow-up Chat turn on the same model. The scripted run also checks cancellation, duplicate submissions and recovery after a dropped response. Each optional native run needs room for a temporary copy of its GGUF. Run the models one at a time. The `PILOT_REPORT` line includes settings, timings, tool outcomes and peak worker memory on Windows. A failed run reports which phase it reached.

```powershell
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent.py --screenshots
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent.py --gguf '..\..\models\Qwen3-1.7B-Q8_0.gguf'
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent.py --gguf '..\..\models\LFM3-1.7B-Q4_K_M.gguf'
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent.py --gguf '..\..\models\LFM3-1.7B-Q6_K.gguf'
```

The review test approves a specific one-line patch to a disposable file and a registered Python compilation check. The scripted run also tests declining on mobile, closing and reopening a review, Enter on the approval button and resetting workspace access after reload.

```powershell
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent_review.py --screenshots
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent_review.py --create --screenshots
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent_recovery.py --screenshots
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent_create_recovery.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent_unread_line.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent_line_browser.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent_key_browser.py
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent_review.py --create --gguf '..\..\models\Qwen3-1.7B-Q8_0.gguf'
& '..\..\.venv\Scripts\python.exe' -B scripts/check_agent_review.py --gguf '..\..\models\Qwen3-1.7B-Q8_0.gguf'
```

## Offline smoke tests

Use the repository Python environment with Playwright and installed Edge on Windows. Run from this folder.

```powershell
& '..\..\.venv\Scripts\python.exe' -B scripts/check_preview.py --screenshots
```

Screenshots are written to the ignored `test-results/` folder. The script verifies offline operation, layout bounds, queue behavior, keyboard focus, per-chat drafts, review decisions, line notes and appearance persistence. It uses fresh browser contexts, separate from your normal profile.
