# Fieldwork adoption review

**Stage 6 · Measured 17 December 2026 · Reviewed 18 December 2026**

**Decision.** Fieldwork is now the approved default. The launcher opens [`/frontend2/`](http://127.0.0.1:8000/frontend2/), and [`/`](http://127.0.0.1:8000/) serves the same app. The original playground remains available at [`/classic/`](http://127.0.0.1:8000/classic/) and through `--classic`.

The Stage 6 comparison below used one Windows machine while Fieldwork was still opt-in. The timings and build hash describe that build. Fieldwork met the startup and input targets, displayed the latest part of a long chat sooner and used more JavaScript heap. Paged history, custom themes and manual accessibility testing remain areas for follow-up.

## Performance

| Measurement | Original playground | Fieldwork | Fieldwork target |
| --- | ---: | ---: | ---: |
| Startup JavaScript, gzip | 147.5 KiB | 123.3 KiB | ≤ 200 KiB |
| Median time to editable composer, 10 cold contexts | 288.8 ms | 274.3 ms | ≤ 1,000 ms |
| 95th percentile keydown to draft update, 100 keys, frame estimate | 62.2 ms | 20.4 ms | ≤ 100 ms |
| Median short-chat switch, 20 switches | 133.2 ms | 73.1 ms | Observe |
| Open a 500-turn chat through detection of the last turn, one run | 11,120.8 ms | 84.3 ms | Observe |
| Long tasks during opening, sending, typing and finishing | 5 | 0 | Observe |
| Stream readers for one generation after 20 switches | 1 | 1 | 1 |

**Why the opening times differ.** Both clients received 500 prompt and response pairs. The original mounted all 1,000 messages. Fieldwork mounted the latest 40 and offers earlier or newer pages. A diagnostic of the preceding Fieldwork build took 1,837 ms to open that chat, including one 1,619 ms main-thread task. The timer stops two animation frames after the transcript contains the last turn’s marker. That marker appears in both the prompt and answer. A separate history check verifies that the latest answer is in view.

Loading every page would do more work. Browser Find scans the displayed range. **Search chats** searches saved history and can open results outside the displayed range. The server returns up to three message matches per chat and 60 results overall. Context preparation, comparisons and Markdown export continue to use the underlying conversation.

The [history check](./scripts/check_history.py) covered adding a page without shifting the reader, switching away and back with a draft, a search jump to an older answer, changing theme, typing, jumping to the latest answer and exporting all 500 answers.

### Memory and long tasks

| After garbage collection | Original playground | Fieldwork |
| --- | ---: | ---: |
| JS heap at 0, 10 and 20 switches | 3.50 → 3.78 → 3.83 MiB | 6.67 → 7.09 → 7.18 MiB |
| Event listeners at the same checkpoints | 916 → 976 → 1,036 | 51 → 51 → 51 |
| DOM nodes at the same checkpoints | 4,974 → 5,220 → 5,470 | 3,541 → 3,568 → 3,568 |
| Long tasks during initialization and short-chat switching | 21 | 2 |

Fieldwork used **3.35 MiB more JS heap** after 20 switches. The difference was already present with a short chat open. In a [separate retention check](./scripts/check_memory.py), its heap went from 3.72 MiB on an empty chat to 6.67 MiB on a short chat, 7.08 MiB on the long chat and 6.80 MiB after returning to the short one. Neither client retained any of the old message elements tracked with weak references. Heap figures exclude native DOM memory and model allocations. These checks cannot rule out every leak.

The session now clears inactive transcripts and tool history, invalidates stale fetches and keeps the active generation alive when switching away. Drafts, queue state, authorized folders and reading positions remain per chat. When a live response ends, pending work is reconciled before release. Future memory work should profile the cost of the mounted answer components and per-chat state over longer sessions.

The [late-response checks](./scripts/check_history.py) delayed the first chat read until after switching away and returning. The newer chat title and draft survived. A second check closed Get models with a request in flight, released the response and advanced the browser clock beyond the polling interval. Polling stayed stopped. These checks cover two specific callbacks. The benchmark itself measures reader counts and memory trends.

### Reproduction

Use the [live checks](./README.md#live-checks) with no other tests or builds running during measurement. The [raw data](./measurements/2026-12-17.json) includes script hashes, startup and typing samples, task durations, DOM counters and the separate pre-paging diagnostic. The diagnostic used one cold start and is excluded from the comparison table.

- Windows 11 build 26300, Intel Family 6 Model 140, 8 logical processors, 15.7 GiB RAM. Headless Edge 159.0.4402.55 at 1440 × 900. Production files served by FastAPI over loopback.
- [Benchmark](./scripts/check_performance.py) seed 617, fresh storage and cache for each startup in one browser process, alternating client order. Each starts on a blank draft. Timing includes navigation and waits for a displayed, editable composer. The original client renders a static textarea, so its timer also waits for the input handler. Both clients then passed a test fill. Script sizes sum separately gzipped startup responses, excluding HTML, CSS and fonts.
- Each client visits ten 25-turn chats twice. The long-chat run uses identical saved messages and 450 synthetic chunks paced at 30 per second. A turn is one user message and one answer. All 100 measured keys landed during the stream. Input timing uses a task posted from an animation frame after keydown as a proxy for presentation. Actual display latency and model inference speed were outside this test.
- Long tasks come from the browser’s Long Tasks API. The initialization and switching count includes warm-up. Timings for opening and switching include automated navigation, local API work and two animation frames. Individual timings can vary with machine load.

## Accessibility and behavior

The [keyboard and display checks](./scripts/check_accessibility.py) exercised the composer skip button, slash suggestions, Commands, dialog focus containment and restoration, keyboard scrolling for the transcript, code and tables, reduced motion, forced colors and touch reflow at 320, 360 and 640 CSS pixels. At narrow widths, Manage chat includes Pin and Unpin. The smallest sampled text contrast across four themes in light and dark modes was 4.94 to 1. The smallest sampled composer boundary contrast was 3.85 to 1. These are selected browser checks. Full accessibility conformance, screen reader speech, physical mobile keyboards and OS-level zoom still need manual review.

The live, coding, appearance, model, prompt, file and library suites passed on the measured production build. A temporary copy of Qwen3-1.7B-Q8_0 generated a reply and the test reopened it after refresh. Model transfers, optional document converters and SearXNG used test doubles. The classic client still offers custom CSS and syntax highlighting. Fieldwork can [import the original theme and color mode](./README.md#bring-over-an-existing-theme) and supports copying formatted code blocks.

## Build and fallback

The [clean rebuild](./scripts/check_build.py) used Node 24.24.0 and pnpm 11.25.0, a frozen lockfile, the offline package cache, and a clean copy of the source plus the shared prompt presets. All four distribution files matched byte for byte. Type checking completed with zero errors or warnings. The measured JavaScript bundle is `index-a8-YPuLc.js` with SHA-256 `ff13f8ed8866c55a60fe4d176891bdf321539eadcd85e1a7eaa6423562175c09`.

To switch back, open the [original playground](http://127.0.0.1:8000/classic/) on the same server or run `python local_llm_playground/main.py --classic` from the repository root on the next launch. Both clients share submitted chats and model settings. Unsent drafts, queued prompts and appearance stay with their client. Finish any running response and preserve unsent work before switching clients or restarting the server.

The [current launcher](../playground_startup.py) uses the included `dist/` files. If the entry page or a required asset is missing, it tries a frozen install and rebuild with pnpm or npx. If recovery fails, the launcher opens the classic client at `/`. See the [development guide](./README.md#development) to restore Fieldwork. The legacy `--frontend2` flag follows the default startup path.

At Stage 6 the [rollback check](./scripts/check_rollback.py) verified both launcher choices with a complete build, a missing index and an absent distribution. In each fallback case the original assets and the same saved conversation remained available. The check simulated launcher decisions in process and used disposable files.
