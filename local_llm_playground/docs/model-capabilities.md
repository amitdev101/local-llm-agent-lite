# Model selection and Thinking support

Choose a model in the composer or Settings, then press **Load**. Selecting a filename prepares the choice; loading starts only when you press a Load button. The model menu shows the selected model's full path, its loading state, and the currently loaded model when these differ. **Send** becomes available when the selected model is loaded and the runtime is ready.

A custom GGUF path in Settings takes priority over the detected-model list. The composer menu displays that path and offers **Choose a detected model** to return to the list.

Failed loads retain an error message in both model menus and Settings. If the previous model remains loaded, selecting it again lets you continue. If loading fails after unloading the runtime, the interface clears the old loaded name. Model loading and generation share a backend lock, and generation requests identify the expected model so a change from another browser tab cannot silently send the prompt to a different model.

If the runtime is busy after a connection interruption or an action in another tab, its status is refreshed until it is ready. This refresh leaves drafts and conversation content intact. A failed status refresh shows a connection error and makes model selection available again.

Response metrics include the model that produced the answer. Recovering an already completed answer keeps that answer's original model and metrics.

Context, GPU layers, and thread edits show a pending Reload state. The header, context meter, and requests keep using the runtime's loaded settings until Reload succeeds. Loading remembers model parameters independently of response defaults; see [settings scope](usability.md#settings-scope).

## Thinking states

Thinking stays visible in every theme and appearance mode:

| Configured support | Composer state | Behavior |
| --- | --- | --- |
| `supported` | On or Off | Both Thinking controls are enabled and synchronized. The request uses `/think` or `/no_think`. |
| `lfm3` | On by default | LFM3 uses `enable_thinking` in its GGUF chat template. Playground displays any reasoning trace separately from the answer. |
| `unsupported` | Unavailable | The controls are disabled. The app adds no Thinking directive. |
| `unknown` | Unknown | The controls are disabled while support is unverified. The app adds no Thinking directive. |
| No model selected | Unavailable | The help text asks the user to select a model. |

Playground saves Qwen and LFM3 Thinking preferences separately. Older Qwen settings do not override LFM3's default. LFM3's off setting is a request to the model, and Liquid AI notes that it may still reason on some tasks. [LFM3-1.7B model card](https://huggingface.co/LiquidAI/LFM3-1.7B)

## Configuration

Edit [`../model_capabilities.json`](../model_capabilities.json). It maps exact GGUF filenames to the values above. Filename matching ignores case, and entries also apply to a custom path with that same filename.

```json
{
  "Qwen3-1.7B-Q8_0.gguf": "supported",
  "Qwen3-4B-Q4_K_M.gguf": "supported",
  "LFM3-1.7B-Q4_K_M.gguf": "lfm3",
  "my-plain-model.gguf": "unsupported",
  "my-unverified-model.gguf": "unknown"
}
```

Use `supported` for a model that accepts `/think` and `/no_think`. Use `lfm3` for LFM3 GGUF files with Liquid AI's `enable_thinking` chat template. [Qwen3 1.7B model card](https://huggingface.co/Qwen/Qwen3-1.7B) · [LFM3 chat template](https://huggingface.co/LiquidAI/LFM3-1.7B/blob/main/chat_template.jinja)

Refresh the browser after editing the file. Missing entries, invalid values, or an unreadable/malformed file produce `unknown`. The server checks the loaded model's configuration again for generation and records the effective state in response metrics. Saved preferences retain the user's requested mode.

## Manual review

- Select a different model: verify that loading does not start and Send asks you to load it.
- Load it: verify that Loaded appears, the ready dot appears, and Send becomes available.
- Select an unconfigured model: verify that Thinking shows Unknown while remaining visible.
- Return to a configured model: verify that the previous On/Off preference returns.
- Try an invalid custom path: verify that the draft and error details remain available.
- Check light and dark appearances, keyboard navigation, and a narrow viewport.
