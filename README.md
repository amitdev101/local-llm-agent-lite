# 🤖 MyLLM

**Version 0.2.0**

A fast, private coding agent optimized for running Qwen Coder GGUF models locally
on Windows.

## 🌐 Fieldwork browser quickstart

From the repository root, run this with **64-bit Python 3.12**.

```powershell
python local_llm_playground/main.py
```

Fieldwork opens automatically at [127.0.0.1:8000](http://127.0.0.1:8000/). Its interface, fonts and JavaScript dependencies ship with the repository. You can skip Node.js, npm and the CLI installation below. If Python packages are missing, the first launch needs internet access to set up `local_llm_playground/.venv`. Later launches reuse it.

1. Put a compatible `.gguf` file in `models/` or open **Local models → Get models** to download one.
2. Choose the model and click **Load**. Start with **0 GPU layers** for CPU inference.
3. Type a question and press **Enter**. Open **Settings** to switch between Default, ChatGPT, Claude and GitHub Copilot.

[Compare all four themes](#fieldwork-themes) · [View mobile previews](#mobile-previews)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="local_llm_playground/frontend/docs/images/fieldwork-code.png">
  <img src="local_llm_playground/frontend/docs/images/fieldwork-chat.png" alt="Fieldwork desktop chat with model selection, pinned conversations and a follow-up composer">
</picture>

Stream replies, queue follow-ups, attach documents, compare responses and search saved chats. **Tune response** adjusts instructions and sampling. **Context** shows how much of the model’s context window is in use.

See the [playground guide](local_llm_playground/README.md) for setup details or the [Fieldwork guide](local_llm_playground/frontend/README.md) for shortcuts, tools and customization. The [classic interface](http://127.0.0.1:8000/classic/) shares your models and saved chats. Run with `--classic` to open it directly.

## Fieldwork themes

Open **Settings → Theme** to try a different look. Choose **Light**, **Dark** or **System** and select **Apply**. Your local model and conversation stay the same. Select any screenshot to see it full size.

| Theme | Light | Dark |
| :--- | :---: | :---: |
| **Default** | [![Default in light mode with a table comparing context sizes](local_llm_playground/frontend/docs/images/themes/default-light.png)](local_llm_playground/frontend/docs/images/themes/default-light.png) | [![Default in dark mode with a table comparing context sizes](local_llm_playground/frontend/docs/images/themes/default-dark.png)](local_llm_playground/frontend/docs/images/themes/default-dark.png) |
| **ChatGPT** | [![ChatGPT in light mode with a three-shot photo challenge](local_llm_playground/frontend/docs/images/themes/chatgpt-light.png)](local_llm_playground/frontend/docs/images/themes/chatgpt-light.png) | [![ChatGPT in dark mode with a three-shot photo challenge](local_llm_playground/frontend/docs/images/themes/chatgpt-dark.png)](local_llm_playground/frontend/docs/images/themes/chatgpt-dark.png) |
| **Claude** | [![Claude in light mode with a short story set at a railway station](local_llm_playground/frontend/docs/images/themes/claude-light.png)](local_llm_playground/frontend/docs/images/themes/claude-light.png) | [![Claude in dark mode with a short story set at a railway station](local_llm_playground/frontend/docs/images/themes/claude-dark.png)](local_llm_playground/frontend/docs/images/themes/claude-dark.png) |
| **GitHub Copilot** | [![GitHub Copilot in light mode with a SQLite query in a code block](local_llm_playground/frontend/docs/images/themes/github-copilot-light.png)](local_llm_playground/frontend/docs/images/themes/github-copilot-light.png) | [![GitHub Copilot in dark mode with a SQLite query in a code block](local_llm_playground/frontend/docs/images/themes/github-copilot-dark.png)](local_llm_playground/frontend/docs/images/themes/github-copilot-dark.png) |

### Mobile previews

<table>
  <tr>
    <th width="25%">Default</th>
    <th width="25%">ChatGPT</th>
    <th width="25%">Claude</th>
    <th width="25%">GitHub Copilot</th>
  </tr>
  <tr>
    <td><a href="local_llm_playground/frontend/docs/images/fieldwork-mobile.png"><img src="local_llm_playground/frontend/docs/images/fieldwork-mobile.png" alt="Default mobile chat in light mode explaining context windows"></a></td>
    <td><a href="local_llm_playground/frontend/docs/images/themes/chatgpt-mobile.png"><img src="local_llm_playground/frontend/docs/images/themes/chatgpt-mobile.png" alt="ChatGPT mobile chat in dark mode explaining context windows"></a></td>
    <td><a href="local_llm_playground/frontend/docs/images/themes/claude-mobile.png"><img src="local_llm_playground/frontend/docs/images/themes/claude-mobile.png" alt="Claude mobile chat in light mode explaining context windows"></a></td>
    <td><a href="local_llm_playground/frontend/docs/images/themes/github-copilot-mobile.png"><img src="local_llm_playground/frontend/docs/images/themes/github-copilot-mobile.png" alt="GitHub Copilot mobile chat in dark mode explaining context windows"></a></td>
  </tr>
</table>

*Screenshots use sample conversations and illustrative metrics.*

## 🎯 Built for

- 💻 Developers who want a private coding assistant on their own PC
- 🧪 Model testers comparing GGUF behavior, prompts, thinking, and sampling
- 🪶 Users with modest hardware who need a lightweight local setup
- 🔐 Teams and learners who do not want source code sent to a cloud model

- 🔒 Local and private
- ⚡ Optimized for small Qwen Coder models
- 🧰 Built-in file, search, edit, and verification tools
- 🧠 Optional verified project memory
- 📁 Restricted to the selected workspace
- ↩️ Reversible file operations during the current run

## 🚀 Install

These steps set up the **terminal tools**. The browser playground handles its own setup.

Use 64-bit Python 3.12:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On Windows x64, if pip tries to compile `llama-cpp-python`, you can try the
CPU wheel index listed at the top of [requirements.txt](requirements.txt).
This command prefers a prebuilt package when one is available for your Python version.

```powershell
python -m pip install --prefer-binary --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu -r requirements.txt
```

If you use uv, run these commands from the repository root.

```powershell
uv venv --python 3.12
uv pip install -r requirements.txt
```

## ⚡ Quickstart

1. 📦 Place a Qwen Coder `.gguf` model in the `models` folder.
2. ▶️ Start MyLLM:

   ```powershell
   python myllm.py
   ```

3. 🤖 Choose **Model Selection** and select the detected model.
4. 📁 Choose **Project Selection** and select your workspace.
5. 💬 Choose **Chat / Coding Agent** and enter a task.

The model remains loaded while the chat screen is open, making follow-up prompts
faster. Prompt caching can make repeated prefixes and follow-up turns faster too.

## 💬 Local chat only

- 🧼 Chat directly without agent prompts or tools
- 🌊 Stream responses in the terminal
- 🤖 Select a detected model or provide a GGUF path

```powershell
python myllm_local_chat_only.py
python myllm_local_chat_only.py "D:\path\to\model.gguf"
```

- ♻️ `/reset` starts a fresh conversation
- 🚪 `/exit` closes the chat
- 📝 JSONL logs are stored in `model_chat_logs/<date>/`

## 🌐 Local LLM Playground

Run the standalone browser interface for direct model testing—no CLI conversation is required:

```powershell
python local_llm_playground/main.py
```

- 🔎 Discovers GGUF files from `models/`
- ⚡ Automatically loads the last valid model
- 🌐 Opens the browser at `http://127.0.0.1:8000`
- ♻️ Replaces only an older playground instance on port `8000`
- 🛡️ Refuses to stop unrelated applications using that port

### Classic interface

Fieldwork opens by default. To follow the controls and screenshot below, open the [classic playground](http://127.0.0.1:8000/classic/) or launch with `--classic`.

Choose **ChatGPT**, **Claude**, or **GitHub Copilot** layouts in light or dark mode, with Local LLM Playground branding. Each theme has its own JSON/CSS configuration for names, wording, logos, colors, and placement.

![Local LLM Playground in the Claude dark theme](local_llm_playground/docs/images/themes/claude-dark.png)

*Playwright capture with sample conversation data. The displayed metrics are illustrative.*

The interface provides:

- 🤖 Explicit model selection and loading, with visible Thinking support
- ⬇️ Download public GGUF models from Settings, with progress, pause/resume, and explicit loading
- 🌊 Streaming with Stop, Copy, Retry, Regenerate in a new chat, and Continue
- 💭 Collapsed reasoning when returned, plus expandable response details
- 💬 Searchable JSONL history and per-chat drafts restored after refresh
- ⚙️ Grouped response options, per-chat preferences, and explicit saved defaults
- 📚 Saved profiles and prompt templates, starter prompts, an expanded editor, and Edit prompt branches
- 📊 Stored token-usage heatmaps across chats and individual responses
- 📖 Browse other chats during generation; choose reading size, spacing, and send shortcuts
- ⏭️ Queue follow-up prompts during a response and remove any that are still waiting
- 🗂️ Archive or restore chats, undo moves to Trash, navigate branches, and search message text
- 💾 Export chats as Markdown and restore JSON backups of chats and Library items
- 🧰 Cancel model loading, unload models, and check RAM, disk space, and CPU starter settings
- ✏️ Edit saved prompts and profiles or customize a starter item in the Library
- 📊 Context usage, first-token latency, speed, and token metrics
- 📱 Responsive layouts, keyboard shortcuts, and an always-visible composer
- ♾️ No fixed output-token limit; generation stops at EOS, context boundary, interruption, or error
- 🧰 Optional workspace tools for listing, searching, and reading files. Approve edits and project checks in chat, and undo completed edits.
- ⚙️ Remember the last successful context size, GPU layers, and thread count for each model
- 📎 Attach text, code, and PDFs with previews and page selection for large PDFs
- ⌨️ The prompt box starts at one line, grows with your draft, and scrolls at its height limit

See the [Playground README and six-theme gallery](local_llm_playground/README.md), [theme customization guide](local_llm_playground/docs/themes.md), and [chat behavior guide](local_llm_playground/docs/usability.md).

Use **Settings → Model loading → Get models** to browse public Hugging Face repositories. See the [model download guide and screenshot](local_llm_playground/docs/model-downloads.md).

While a response runs, type a follow-up and select **Queue prompt**. Waiting prompts
appear above the composer and send in order. Select **Remove** to skip a prompt
that is still waiting. A stopped or failed response, or a page refresh, pauses
the queue until you select **Resume queue**.

## 💡 Example prompts

```text
Inspect this project and explain its entry point. Do not change any files.
```

```text
Create hello.py, verify that it exists, and validate its Python syntax.
```

```text
Find the cause of this error, fix it, and run the available project checks.
```

```text
Search for repeated error handling, explain the duplication, and suggest a simpler design.
```

## ⌨️ Commands

- `/help` — show available commands
- `/back` — return to the main menu
- `Ctrl+C` — interrupt MyLLM

## 🏎️ Recommended low-end settings

- 🧠 **Context:** model selection now applies practical defaults: `4096` for
  FunctionGemma, `8192` for Qwen3 1.7B, `16384` for Qwen3 4B, and `32768` for
  Qwen3.5 9B.
- 🎮 **GPU layers:** `0` with the standard CPU build
- 🔁 **Maximum steps:** `12` for everyday tasks
- 🛑 **No-progress steps:** `3`–`6`
- 🎯 **Temperature:** `0.0` normally; repeated identical failures temporarily raise it up to `0.45`
- 🔍 **Debug:** `0` for quiet output; `1` for the raw model stream
- ⚡ **Prompt cache:** enabled; try `512 MB` on a memory-limited computer
- 📤 **Output limit:** `0` lets the model stop naturally without a fixed token cap
- 📦 **Model:** a 3B–4B `Q4_K_M` GGUF is a practical starting point

Model size and context length have the greatest effect on RAM usage and response
speed. Model profiles are defaults applied on selection; users can change the
values afterward in Settings.

## ✨ Features

- 🧠 Remembers the active project, file, goal, language, and technology across follow-ups
- ⚡ Uses an optional RAM prompt cache to accelerate repeated prompt prefixes
- 🎯 Uses explicit file paths first instead of scanning unrelated projects
- 🧭 Preserves requested languages and frameworks
- 🔎 Detects Node, React, Next.js, Vite, Python, Maven, Gradle, Rust, and Go projects
- 🗺️ Finds the relevant nested project root before running project commands
- ✅ Discovers available test, build, lint, and type-check commands
- 🔄 Re-detects project checks after new project files are created
- 📚 Creates one or many files through a single consistent tool
- 🧾 Requires complete file paths and strict fields in multi-file creation
- ♻️ Treats already-correct file and directory creation as a successful no-op
- 📝 Supports full-file replacement and exact or whitespace-tolerant focused patches
- 📦 Stores large generated content under explicit reusable payload IDs to keep prompts compact
- 🗂️ Tracks created, modified, inspected, and active files
- 🚧 Tracks blockers and unavailable project capabilities
- 🧪 Detects small unfinished stubs and directs the model to implement them
- 🧰 Validates tool names and arguments before execution
- 🔧 Checks whether commands such as `javac` are available without running them
- 📤 Allows unlimited model output by default while retaining an optional limit
- ⚙️ Applies centralized, model-specific context and sampling defaults when a
  model is selected
- 📝 Writes optional timestamped logs for each MyLLM run
- 🧩 Keeps menus, configuration, logging, tools, and agent logic internally separated
- 🔄 Stops repeated actions with a no-progress circuit breaker
- 🌡️ Raises temperature only for repeated identical failures and resets it after progress
- ✂️ Trims old observations while preserving working state
- 🗃️ Saves the complete chat or agent history to a timestamped text file before
  compacting it
- 🕒 Requires a real build, test, type-check, lint, or Python validation after mutations
- 🚧 Records unavailable verification so the agent can report the blocker instead of looping
- ↩️ Can undo file creation, modification, and deletion during the current run
- 🧾 Saves project facts only when backed by successful tool evidence
- 🚫 Rejects fake binary files created through text tools
- 🧱 Blocks file access outside the selected workspace

## 💾 Local data

- ⚙️ Settings: `.myllm/config.json`
- 🧠 Verified project memory: `.myllm/memory`
- 📦 Temporary large-content payloads: `.myllm/payloads`
- 🗃️ Pre-compaction history snapshots: `.myllm/history/<date>/`
- 📝 Timestamped run logs: `myllm_logs/<date>/`
- 💬 Direct model conversation logs: `model_chat_logs/<date>/`
- 🌐 Playground conversations: `local_llm_playground/data/chats/*.jsonl`
- ⚙️ Playground settings: `local_llm_playground/data/config.json`
- 📝 [Browser and terminal Agent logs](local_llm_playground/frontend/README.md#find-agent-logs) are in `single_model_agent/single_model_agent_data/logs/YYYY-MM-DD/`
- 📝 Playground server logs are in `local_llm_playground/logs/YYYY-MM-DD/`
- 🤖 Models: `models/*.gguf`

## 🛡️ Safety

- 📁 Tools are restricted to the selected workspace
- 🚪 Paths outside the workspace are blocked
- 🗑️ File deletion inside the workspace does not yet ask for approval
- ↩️ File changes can be undone only during the current run
- 💾 Use version control for important projects
- 👀 Clearly say **do not change files** when requesting a read-only review

## ⚠️ Current limitations

- 🎯 A successful check can validate the latest revision without proving it covered every changed file
- 📚 An unexpected I/O error during multi-file creation may leave a partial batch
- 🔁 Equivalent relative and absolute paths may evade duplicate detection
- 🧩 Mixed-language task constraints may need manual clarification
- 🧪 Stub detection may be too strict for intentionally small source files
- ⏹️ There is no dedicated Stop button
- 💾 A large RAM prompt cache may reduce available memory on low-end computers

## 🕵️ Journey — clues newest first

- **0.2.0 · Fieldwork Becomes the Default Playground**

  - 🚀 **One-command setup.** Run `python local_llm_playground/main.py` to open
    Fieldwork. The browser app ships prebuilt, and the launcher installs missing
    Python dependencies in a private environment. No Node.js setup is required.
  - 🎨 **Four themes.** Choose Default, ChatGPT, Claude or GitHub Copilot in
    light, dark or system mode. Customize accents, typography and reading width.
    [Compare desktop and mobile screenshots](#fieldwork-themes).
  - 🧠 **LFM3 model selection.** Find Liquid AI’s LFM3 1.7B in **Local models → Get models**.
    The playground recognizes [these GGUF filenames](local_llm_playground/model_capabilities.json)
    for Thinking controls. Loading the model requires a compatible `llama-cpp-python` build.
  - 🔀 **Side-by-side answers.** Run the same prompt with another local model
    or different settings and compare both responses without losing the original.
  - 🔖 **Find and reuse your work.** Filter chat history by date or model,
    bookmark replies and save reusable prompt sets.
  - 💬 **Pick up where you left off.** Fieldwork shares saved chats and models
    with the classic playground. Use `--classic` to open the original interface.

- **0.1.10 · The Playground Became Easier to Use** — New in 0.1.10:

  - 🎨 **Three customizable themes:** ChatGPT, Claude, and GitHub Copilot layouts,
    each with light, dark, and Follow system appearance.
  - 💭 **Thinking at a glance:** an always-visible control changes color when On
    and shows model compatibility, alongside grouped response options.
  - ⬇️ **Get models from Settings:** browse public Hugging Face repositories and
    download complete single-file GGUFs with progress, pause/resume, cancellation,
    and verification. Choose **Load model** explicitly when the file is ready.
  - 📊 **Stored token usage:** heatmaps across all chats and individual responses,
    with input, output, and total counts that survive restarts and chat deletion.
  - 📚 **Reusable prompts and settings:** saved response profiles, prompt templates,
    starter prompts, and an expanded composer.
  - 💬 **Keep your place:** restored per-chat drafts, edited prompt branches,
    browsing other chats during generation, and reading and send preferences.
  - ⏭️ **Prompt queue.** Send follow-ups in order and remove waiting prompts.
  - 🗂️ **Chat organization and backups.** Archive chats, undo moves to Trash,
    jump to related branches, search messages, and export or restore conversations.
  - 🧰 **Model controls.** Cancel a load, unload a model to free memory, and use
    RAM and disk guidance to choose CPU starter settings.
  - ✏️ **Library editing.** Update saved prompts and profiles in place or save
    a customized copy of a starter item.

  See the [Playground README and screenshots](local_llm_playground/README.md) and
  [model download guide](local_llm_playground/docs/model-downloads.md).

- **0.1.9 · The Playground Opened** — Direct local-model testing gained a responsive
  browser chat, automatic GGUF discovery and loading, JSONL conversation history,
  editable generation settings, streaming metrics, cancellation, and safe port cleanup.
- **0.1.8 · The Tools Became Predictable** — Creation became safely idempotent,
  patches learned deterministic whitespace matching, batch paths became explicit,
  executable discovery gained its own tool, and weak verification stopped trapping
  the agent in repeated checks.
- **0.1.7 · The Trail Became Less Predictable** — A small amount of controlled
  variation helped the coder escape rigid recovery loops without making its tool
  protocol reckless.
- **0.1.6 · The Case Was Filed** — The agent separated its inner machinery,
  began keeping timestamped notes, remembered repeated prompt paths, and stopped
  imposing an output ceiling unless the user requested one.
- **0.1.5 · The Agent Remembered the Case** — Follow-ups retained their target,
  large payloads stopped crowding the prompt, multi-file creation accelerated the
  work, and every new edit reopened verification.
- **0.1.4 · The Agent Found Its Map** — Project detection, hard task constraints,
  working-state tracking, verified memory, undo, and a no-progress escape route
  turned a simple loop into a project-aware investigator.
- **`66ac99e` · The Notebook Appeared** — The once-empty guide finally revealed
  how to summon the agent.
- **`d0bfa35` · The Monolith Split in Two** — Simplicity won: reasoning stayed
  with the agent while focused tools moved behind a cleaner boundary.
- **`7a48927` · The Hidden Room Moved Home** — Configuration and memory began
  following the script instead of the terminal's current directory.
- **`61da581` · The First Voice** — A single script loaded a local model and began
  acting inside a chosen project.
- **`4b40790` · The Ingredients Arrived** — The local runtime dependencies entered
  the scene.
- **`7694b20` · The Empty Room** — One tiny README, one initial commit, and no clue
  yet what the project would become.

## 🏷️ Versioning

- The current development series is `0.2.x`.
- Compatible updates increment the patch number, for example `0.2.0` → `0.2.1`.
- Breaking configuration or storage changes may increment the minor version
