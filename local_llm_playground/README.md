# 🌐 Local LLM Playground

**Fieldwork** is the default browser interface for local GGUF chat. It streams responses, lets you compare models and keeps conversations on the same server as the classic playground.

## 🚀 Run

From the repository root, use **64-bit Python 3.12**.

```powershell
python local_llm_playground/main.py
```

Wait for the browser to open. You can also visit [Fieldwork](http://127.0.0.1:8000/) on the running server. Both `/` and `/frontend/` serve the same interface.

1. Add a compatible `.gguf` file to the repository’s `models/` directory or choose **Local models → Get models** to download one.
2. Open the model picker below the message box, select the model and click **Load**. Try **2,048** context tokens and **0** GPU layers for a first CPU run.
3. Ask a question. **Enter** sends, **Shift+Enter** adds a line and **Stop** interrupts a reply. Choose **Settings** to customize the theme.

![Fieldwork showing a table comparing two local models](frontend/docs/images/fieldwork-chat.png)

| Dark mode | Mobile |
| --- | --- |
| <img src="frontend/docs/images/fieldwork-code.png" alt="Dark chat with a Python code example" width="620"> | <img src="frontend/docs/images/fieldwork-mobile.png" alt="Mobile chat about context windows" width="210"> |

*The screenshots use sample conversations and illustrative metrics.* [Compare all four themes in light, dark and mobile views](../README.md#fieldwork-themes). See the [Fieldwork guide](frontend/README.md) for keyboard shortcuts, response settings, attachments, model comparisons, search and workspace tools.

## Which frontend to edit

| Interface | Source | Browser path |
| --- | --- | --- |
| Fieldwork (default) | [frontend/](frontend/README.md) · Svelte and TypeScript | `/` or `/frontend/` |
| Classic (standalone) | [frontendStandalone/](frontendStandalone/) · HTML, CSS and JavaScript | `/classic/` |

FastAPI serves only Fieldwork’s compiled `frontend/dist/` at its browser path. The classic client uses `/assets/`. Existing `/frontend2/` bookmarks and browser preferences continue to work.

To [ask Agent about a local project](frontend/README.md#ask-agent-about-a-project), load a model in Fieldwork, switch from **Chat** to **Agent** and connect a folder. Agent can search and read files, cite the lines it used and return to Chat with the same model. Access starts read-only. Enable [reviewed edits and checks](frontend/README.md#review-edits-and-checks) separately in the folder picker.

## What the launcher sets up

- **Browser dependencies** ship in [`frontend/dist/`](frontend/dist/). Normal launches need no Node.js, pnpm or frontend build.
- **Python dependencies** are reused when already available, including a working custom GPU setup. Otherwise the launcher creates `local_llm_playground/.venv` and installs the [playground packages](requirements-runtime.txt) there. Allow internet access for the first install. Subsequent launches reuse that environment.
- **GGUF inference** uses a CPU build by default on a fresh install. Windows x64 with Python 3.12 has a prebuilt wheel. Other combinations may need a C++ build toolchain. Choose a compatible model separately.
- **Recovery** handles a missing or incomplete browser bundle. With pnpm or npx available, the launcher tries to restore dependencies from the lockfile and rebuild. If that fails it serves the classic interface. Restore `frontend/dist/` from the repository to get Fieldwork back.

| Launch option | Effect |
| --- | --- |
| `--port 8100` | Serve on a different local port if 8000 is busy. |
| `--no-browser` | Print the address and leave the browser closed. |
| `--classic` | Open the [classic playground](http://127.0.0.1:8000/classic/) with the same saved chats and models. |
| `--frontend2` | Keep older shortcuts working. Fieldwork is already the default. |

## Classic interface reference

The following controls and screenshots describe the original interface at [`/classic/`](http://127.0.0.1:8000/classic/). For the default interface, follow the [Fieldwork guide](frontend/README.md).

FastAPI serves the [classic browser assets](frontendStandalone/) directly. For Fieldwork’s Svelte source and Vite build instructions, see the [frontend guide](frontend/README.md).

## Get models

Browse an editable catalog or a public Hugging Face repository directly in Settings. Review GGUF file sizes, choose a filename, and download with progress, Pause, Resume, and Cancel. Downloads continue when the panel closes; interrupted downloads can resume after a server restart. Existing files are preserved, and completed files need an explicit **Load model** action.

Supports public repositories without sign-in and complete single-file GGUF models. Edit [`model_catalog.json`](model_catalog.json) to change the suggestions. See the [download guide and screenshot](docs/model-downloads.md) for storage, verification, and recovery details.

## 🎨 Themes and screenshots

Open **Settings → Appearance** to choose **ChatGPT**, **Claude**, or **GitHub Copilot** in **Light**, **Dark**, or **Follow system** mode. Switching preserves drafts, response preferences, and an ongoing response. Appearance stays in this browser.

These Playwright captures show the classic themes. Conversations and metrics are deterministic sample data.

| Theme | Light | Dark |
| --- | --- | --- |
| ChatGPT | ![ChatGPT light theme with grouped composer controls](docs/images/themes/chatgpt-light.png) | ![ChatGPT dark theme with grouped composer controls](docs/images/themes/chatgpt-dark.png) |
| Claude | ![Claude light theme with grouped composer controls](docs/images/themes/claude-light.png) | ![Claude dark theme with grouped composer controls](docs/images/themes/claude-dark.png) |
| GitHub Copilot | ![GitHub Copilot light theme with grouped composer controls](docs/images/themes/github-copilot-light.png) | ![GitHub Copilot dark theme with grouped composer controls](docs/images/themes/github-copilot-dark.png) |

Customize names, logos, wording, colors, fonts, buttons, and supported component positions in each theme's JSON/CSS pair in [`frontendStandalone/themes/`](frontendStandalone/themes/). Follow the [theme customization guide](docs/themes.md). These local recreations provide the playground's chat features; product cloud services are outside their scope.

### Composer controls

**Options** groups system instructions, temperature, and advanced sampling. **Thinking** stays visible beside it: supported models show **On/Off**, while unsupported or unconfigured models show **Unavailable** or **Unknown**. Configure compatibility by filename in [`model_capabilities.json`](model_capabilities.json); see the [model state and capability guide](docs/model-capabilities.md).

The model menu separates selection from loading, shows the full path and loaded state, and retains load errors. **Send** becomes available when the selected model is loaded. The compact **Context** percentage opens detailed usage.

Selecting a model restores its last successful context size, GPU layer count, and thread count. Select **Load** to apply them. On narrow screens, **Options** also contains **Attach files** and **Library**.

The prompt box starts at one line and grows as you type or paste. It scrolls internally at 180 pixels and shrinks as you delete text or send the draft.

While a model is loading, **Cancel load** appears beside the model selector and in **Settings → Model loading**. It stops the model worker and releases its memory without waiting for loading to finish. Once ready, **Unload model** releases the model's memory. Stop an active response before unloading. Chats, drafts, response preferences, downloaded files, and the saved model selection remain available; choose **Load** to use the model again. Refreshing the browser keeps it unloaded for the current server session; restarting the server retains the usual automatic loading behavior.

In **Settings → Model loading**, set **Unload after idle (minutes)** and save the timeout to free model memory automatically. The countdown starts after loading or after the last model request finishes. Use **0** to disable it. An active response can finish before the countdown begins.

| Response options | Model selection |
| --- | --- |
| ![Grouped response options in the Claude dark theme](docs/images/themes/claude-dark-options.png) | ![Selected model, loaded state, and Thinking support in the Claude dark theme](docs/images/themes/claude-dark-model.png) |

More views: [Claude on mobile](docs/images/themes/claude-dark-mobile.png), [GitHub Copilot on mobile](docs/images/themes/github-copilot-dark-mobile.png), [appearance settings](docs/images/themes/chatgpt-dark-settings.png), and empty chats in [ChatGPT](docs/images/themes/chatgpt-dark-empty.png), [Claude](docs/images/themes/claude-dark-empty.png), and [GitHub Copilot](docs/images/themes/github-copilot-dark-empty.png).

## 💬 Chat behavior

Use the sidebar search to find chat titles or matching messages in the selected folder. Results highlight the matching text. Select a message result to jump to the highlighted message in the conversation. The chat menu can archive a chat or move it to Trash, with **Undo** and **Restore chat** available afterward. Use **Branches** to find related alternatives and jump to their source responses.

**Pin chat** puts the conversation in the Pinned group above recent chats. Use **Bookmark** on a completed answer and open **Bookmarked responses** in the sidebar to jump back to it. Pins and bookmarks are saved with chat backups.

**Export Markdown** downloads the open chat. **Settings → Reading and composing → Chat backups** exports chats, Library items, reading preferences, and appearance as JSON. You can include unsent drafts and the token usage ledger, including usage for deleted chats. Restore merges missing data and reports how many entries it skipped and why. Select the checkboxes to restore drafts, usage, or preferences.

**Settings → Model loading → Model guidance** shows available RAM and disk space and offers CPU starter settings. The RAM comparison uses file size as a rough guide. The model runtime and context use additional memory. See the [GGUF quantization reference](https://huggingface.co/docs/hub/en/gguf#quantization-types) for filename labels such as Q4 and Q8.

**Library** contains reusable response profiles and saved prompts. Start with General, Coding, or Writing, or save the current response settings as your own profile. Profiles apply to the next response in this chat and leave server defaults alone. Prompt templates fill the composer; when a draft exists, choose **Add to draft** or **Replace draft**. Three starter prompts also appear in an empty chat. Custom library items stay in this browser; built-in entries are editable in [`frontendStandalone/presets.json`](frontendStandalone/presets.json).

Use fields such as `{{language}}` and `{{topic}}` in a saved prompt. When you use it, fill each field once to replace every occurrence before adding the prompt to the composer.

In **Library → Prompt sets**, save an ordered group of up to 20 prompts. **Run in new chat** fills any shared fields and sends the set in order using the loaded model and current response options. Change the model or options and run the same set again for a fresh conversation.

Use the expand icon beside the prompt for a larger editor. It edits the same draft, with **Enter** for line breaks and **Ctrl/Cmd+Enter** to send. **Edit prompt** on a completed response creates a new alternative chat using the revised prompt and that turn's original response settings.

Use the paperclip or drop files onto the composer. When your draft includes a local PDF link, **Attach PDF** opens the file picker. Attach UTF-8 text and code files up to 64 KiB each, or PDFs up to 10 MiB. If the whole PDF exceeds the page or text limit, choose a page range. The Playground extracts PDF text locally with page labels and limits each selection to 200 pages and 64 Ki characters of text. Image-only scans need an OCR text layer.

Select a file chip to preview its text, or use its remove button. Files stay with the draft until you send or remove them. Open **Context → Preview draft context** for an estimate of the complete request with the loaded model.

You can browse other chats or compose a new draft while a response runs. A banner returns you to the running response; **Stop** still controls it. One response runs at a time. In **Settings → Reading and composing**, choose text size, spacing, and the compact composer's send shortcut. Appearance can also **Follow system**. Response settings have short explanations and individual Reset buttons.

While a response runs, use **Queue prompt** or your send shortcut to add a follow-up in the same chat. Edit, move, or remove waiting prompts above the composer. They send in order with the model and response settings captured when queued. The queue explains why it paused and shows **Resume queue** when a response stops, fails, or the page refreshes. Pending prompts stay in the current browser tab.

These captures use isolated sample chats and fake inference.

| Saved profiles and prompts | Token usage |
| --- | --- |
| ![Profile library in the Claude theme](docs/images/usability/library.png) | ![Token usage by chat with input, output, and total intensity](docs/images/usability/token-usage.png) |

See the [expanded composer](docs/images/usability/expanded-composer.png) and [chat tools guide](docs/usability.md#library-and-composing).

- **Drafts:** unsent text and response preferences stay with each chat, including an unfinished New chat. Switching chats or refreshing restores them. If browser storage is unavailable, a warning asks you to keep the tab open or copy the text.
- **Recovery:** failed or stopped responses retain partial text. **Retry** reuses the latest attempt's original prompt and settings without duplicating the user message. If the server already completed the answer, Retry recovers it. Earlier attempts remain available after reopening the chat.
- **Alternatives:** **Regenerate in new chat** branches from the selected answer's original prompt and settings, preserving the original conversation. **Continue** adds a visible `Continue.` request after the latest completed answer. These actions preserve a separate composer draft.
- **Compare responses:** load a model and set its response options, then choose **Compare responses** on a completed answer to run the same prompt in an alternative chat. Open the comparison from either answer to see the text, timing, speed, and estimated tokens together.
- **Response details:** reasoning appears when the model returns it. Reasoning and performance sections start collapsed; expand them to inspect timing, speed, token counts, temperature, effective Thinking state, and the model that answered.
- **Context:** with a model loaded and a draft in the composer, open **Context → Preview draft context**. See the messages the model will receive, the estimated input tokens, and how many older messages will be omitted. Generation ends at EOS, the context boundary, an error, or **Stop**.

### Settings scope

| Controls | Applies to |
| --- | --- |
| System instructions, Thinking, temperature, sampling, seed | The next response in this chat; unsent preferences are retained per chat in this browser. |
| **Save as defaults** | Future new chats. Existing chats keep their preferences. |
| **Use saved defaults** | Copies saved response defaults into this chat. |
| Model path, context, GPU layers, threads | The runtime after **Load/Reload**. Pending edits show a Reload state; responses use the loaded settings until it succeeds. |

### Keyboard shortcuts

| Action | Shortcut |
| --- | --- |
| Send | Enter |
| Insert a line break | Shift+Enter |
| Stop a response | Ctrl+Shift+X on Windows/Linux; Cmd+Shift+X on macOS |
| Close a popover or Settings | Escape |

IME composition waits until text is committed before sending. Ctrl+C / Cmd+C keep normal copying behavior. For exact action behavior and manual review scenarios, see the [chat behavior and settings guide](docs/usability.md).

You can change the compact composer to **Ctrl/Cmd+Enter** in Settings; Enter then inserts a line break. The expanded editor always uses Ctrl/Cmd+Enter to send.

## Add-ons

Open **Settings → Add-ons** to enable MarkItDown or SearXNG. Both start off.

**MarkItDown** adds Word (`.docx`), Excel (`.xlsx`), and PowerPoint (`.pptx`) to **Attach files**. Activate the Playground's virtual environment and run the install command.

```powershell
pip install 'markitdown[all]'
```

Use **Check installation** if Settings was already open, then turn on MarkItDown. The Playground runs the equivalent of `markitdown input.docx -o output.md` locally. Select the file chip to preview the generated Markdown before it is sent with your prompt. Office files can be up to 10 MiB, with up to 64 Ki characters of extracted text. PDF and UTF-8 text attachments are available if MarkItDown is missing or disabled. You can also save an Office document as PDF or text and attach the exported file. [MarkItDown documentation](https://github.com/microsoft/markitdown)

**SearXNG** has two setup options in Add-ons:

- **Set up locally → Without Docker.** On Windows, run Playground with 64-bit Intel/AMD Python 3.11 or 3.12. Choose **Install and start**, then **Use for chat**. Playground downloads a pinned SearXNG release and installs it in a separate Python environment under `tools/searxng/.local/native/`. The instance listens on `http://127.0.0.1:8889`. It runs while Playground is open. Choose **Start** after reopening Playground to use it again.
- **Set up locally → With Docker.** Playground checks for a local Docker engine that runs Linux containers. Choose **Install and start** to download and run the official SearXNG image, then **Use for chat**. The instance listens on `http://127.0.0.1:8888` and starts with Docker unless you stop it. Configuration and cache live under `tools/searxng/.local/`. Docker stores the image separately. [Docker Desktop setup](https://docs.docker.com/desktop/)
- **Connect to an existing instance.** Enter its base URL, choose **Test connection**, then **Save URL** and enable SearXNG. The instance needs the `json` search format enabled. [SearXNG Search API](https://docs.searxng.org/dev/search_api.html)

Use **Start**, **Stop**, **Test search**, and **View logs** to manage either local installation. **Local files** shows where Playground keeps its files.

In chat, choose **Tools → Web search** for the next reply. Enter a separate query if you want to send only a short search phrase. With the query field blank, Playground sends your prompt text to SearXNG. Attachments and chat history stay local. Search excerpts are added to the model context at send time, and source links are saved with the response.

## Workspace tools

Select **Tools → Workspace**, enter the full path to a workspace folder, and choose **Use folder**. This enables file listing, literal search, and line-range reads for the current chat until you turn off workspace access or reload. Try asking the model to find a setting and cite its file and line number. Expand the tool cards to see what it used.

Enable **Allow the model to propose edits and project checks** to review diffs and check commands in chat. Each proposal needs approval. **Stop** cancels pending approvals and active checks. **Undo edit** is available when the original local checkpoint exists and the file still matches the applied change. Chat backups include tool results.

## Token usage

Open **Token usage** in the sidebar for totals across all chats, or use **Context → Token usage for this chat**. The heatmap table compares input, output, and total token counts by chat. Select a chat row for its response breakdown, or choose **This chat** for the conversation being viewed.

Usage is stored locally in `data/token_usage.jsonl`, survives restarts, and remains in the overall totals after a chat is deleted. Existing chat metrics are imported when needed. Retries are separate attempts; replaying a saved answer and copying branch history add no new usage. Stopped and failed attempts contribute when counts are available. Counts are tokenizer estimates, and input includes conversation context sent again on each attempt. Older attempts without metrics cannot be reconstructed.

## 💾 Storage

| Data | Location |
| --- | --- |
| Models | Repository root `models/*.gguf` |
| Partial downloads | Repository root `models/.downloads/*.part` |
| Download history | `local_llm_playground/data/downloads.json` |
| JSONL conversations | `local_llm_playground/data/chats/` |
| Saved defaults, model parameters, and add-on settings | `local_llm_playground/data/config.json` |
| Token usage ledger | `local_llm_playground/data/token_usage.jsonl` |
| Drafts, unsent response preferences, appearance, last-opened chat | This browser's local storage |
| Custom profiles, saved prompts, reading and send preferences | This browser's local storage |
| [Agent timelines and event logs](frontend/README.md#find-agent-logs) | `single_model_agent/single_model_agent_data/logs/YYYY-MM-DD/` |
| Playground server logs | `local_llm_playground/logs/YYYY-MM-DD/` |

Configured Qwen models use `/think` or `/no_think`. Configured LFM3-1.7B models start with Thinking on and use their chat template to control it. Reasoning appears in a collapsed section, and copying an answer or exporting Markdown includes the answer text. See [Thinking support](docs/model-capabilities.md#thinking-states).

## 🧰 Troubleshooting

If a model is missing, confirm its filename ends in `.gguf`, place it in the repository's root `models/` folder, and use **Settings → Model loading → Refresh installed models**. You can also download a model with **Get models** or enter a custom GGUF path in Settings. A newly selected model needs **Load** before sending; context, GPU, or thread changes need **Reload**.

When loading fails, the model menu and Settings show the error and a recovery action. Memory errors offer a smaller context, GPU errors offer CPU loading, and file errors offer model downloads. Review the prepared settings, then select **Load model** to retry.

## Verification and screenshot refresh

From the repository root, run the controller and backend checks without a browser or a real model:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s local_llm_playground/tests -p "test_*.py"
node --test local_llm_playground/tests/recovery.test.cjs
```

These use temporary chats, a fake model, and simulated DOM, storage, and network surfaces. They cover recovery, drafts, model states, keyboard behavior, branches, response presentation, settings scope, validation, and pending reloads.

To check the rendered themes and regenerate the gallery with Playwright, follow the [screenshot instructions](docs/themes.md#playwright-verification-and-screenshots). The preview serves the real frontend with in-memory fixtures and leaves your chats, models, and saved defaults untouched. Review the captures after layout changes and use the [manual scenarios](docs/usability.md#verification) for the complete chat journey.

For end-to-end checks of the new chat tools with temporary data and fake inference:

```powershell
.\.venv\Scripts\python.exe local_llm_playground/scripts/check_usability.py --screenshots
.\.venv\Scripts\python.exe local_llm_playground/scripts/check_downloads.py --screenshots
```
