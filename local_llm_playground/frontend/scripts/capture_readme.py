"""Capture the mounted Fieldwork build with disposable, illustrative chat history.

Run with the repository Python environment and Playwright. No model weights,
downloads, user chats or persistent browser profile are needed.
"""

import argparse
import os
from pathlib import Path
import tempfile

from check_live import ROOT, button, expect, isolated_backend, serve, sync_playwright


IMAGES = ROOT / "frontend" / "docs" / "images"
MODEL = "Qwen3-1.7B-Q8_0.gguf"
CHATS = [
    ("Comparing local models", "How can I compare two GGUF models on my laptop in 20 minutes?",
     """## A 20-minute model comparison

Use the same prompts, context size and temperature for both models.

| Time | Task | What to check |
| --- | --- | --- |
| 5 min | Summarize a page | Does it keep the key facts? |
| 10 min | Fix a small bug | Does the code pass your tests? |
| 5 min | Compare results | Which answers need less editing? |

**Score accuracy first.** Rate each reply from 1 to 5. If the scores tie, choose the model that starts replying sooner."""),
    ("GGUF file sizes", "Show me how to list my GGUF files by size in Python.",
     """Use `pathlib` to find models in nested folders and put the largest files first.

```python
from pathlib import Path

files = Path("models").rglob("*.gguf")
sizes = [(p.stat().st_size, p) for p in files if p.is_file()]

for size, path in sorted(sizes, reverse=True):
    print(f"{size / 2**30:6.2f} GiB  {path}")
```

Run this from the directory containing `models/`. It reads file sizes without loading any weights."""),
    ("Context windows", "What takes up space in a context window?",
     """The context window is the model’s working space for one reply.

Four things share that space.

- **Instructions** from the system prompt.
- **History** from earlier turns.
- **Your message** and any attached text.
- **The reply** as the model writes it.

If the input uses 3,000 of 4,096 tokens, that leaves at most **1,096 tokens** for the reply.

For a long document, start a fresh chat to leave more room for the text."""),
    ("Choosing a context size", "How much context should I give a small local model?",
     """## Start small and measure

Load the same model at three context sizes. Keep the prompt and sampling settings fixed.

| Context | Try it with | Watch for |
| --- | --- | --- |
| 2,048 | A quick question | First token delay |
| 4,096 | A code review | Room for the reply |
| 8,192 | A longer document | Memory use |

Choose the **smallest window** that fits your input and leaves enough space for the answer."""),
    ("Weekend photo walk", "Give me a sunrise photo challenge for a quiet Saturday.",
     """## One street, three photographs

Stay on one block for **30 minutes**. Leave the zoom alone and change where you stand.

1. **The wide shot.** Frame an empty crossing just before the first bus arrives.
2. **The detail.** Look for a tiny reflection in a shop window or a bicycle bell.
3. **The surprise.** Wait for a long shadow to enter the frame.

Put the three shots side by side. Can someone tell what time it was without seeing a clock?"""),
    ("Opening lines", "Write the opening of a story set in a railway station at dawn.",
     """## The first train north

At five past six the station clock began to run backwards. Mira noticed because she had been watching the minute hand for the better part of an hour.

The man at the tea stall slid a second cup across the counter.

> “Give it a minute,” he said. “It always does this when someone changes their mind.”

Across the tracks, a girl in a yellow coat unfolded a map. Mira knew every crease in it."""),
    ("SQLite query review", "Which five chats have the most replies? Show me the SQLite query.",
     """Count assistant messages in each chat, then sort by the count.

```sql
SELECT chat_id, COUNT(*) AS replies
FROM messages
WHERE role = 'assistant'
GROUP BY chat_id
ORDER BY replies DESC, chat_id
LIMIT 5;
```

The second sort key, `chat_id`, keeps tied results in a consistent order."""),
]

# Use one conversation per theme and keep its light and dark views identical.
THEMES = {
    "default": ("Default", "Choosing a context size", "Make a checklist for my first test.", "light"),
    "chatgpt": ("ChatGPT", "Weekend photo walk", "What if it rains?", "dark"),
    "claude": ("Claude", "Opening lines", "Continue from the girl’s point of view.", "light"),
    "github-copilot": ("GitHub Copilot", "SQLite query review", "Which index would speed this up?", "dark"),
}


def seed(backend, placeholder):
    # Hide the interrupted conversation that check_live creates for recovery tests.
    for chat in backend.list_chats():
        backend.set_chat_visibility(chat["id"], backend.ChatVisibility(visibility="archived"))
    model = placeholder.with_name(MODEL)
    model.touch()
    backend.load_model(backend.LoadRequest(model_path=str(model), context_size=8192))

    pinned = ["Prompt notebook", "Python reference"]
    titles = [chat[0] for chat in CHATS] + pinned
    for index, title in enumerate(titles):
        chat_id = f"abc-{index}"
        events = [{"type": "created", "title": title}]
        if title in pinned:
            events.append({"type": "pin", "value": True})
        elif index < len(CHATS):
            _, question, answer = CHATS[index]
            events.extend([
                {"type": "user", "content": question, "request_id": "question"},
                {"type": "assistant", "content": answer, "request_id": "question",
                 "message_id": "answer", "status": "complete", "metrics": {"model": MODEL}},
            ])
        for event in events:
            backend.append_event(chat_id, {"time": f"2026-01-10T10:{59 - index}:00", **event})


def capture(browser, base, index, name, *, mode="light", draft="", mobile=False, theme="default"):
    page = browser.new_page(
        viewport={"width": 414, "height": 896} if mobile else {"width": 1152, "height": 832},
        color_scheme=mode, is_mobile=mobile, has_touch=mobile,
        device_scale_factor=2 if mobile else 1.5,
    )
    try:
        page.goto(f"{base}/frontend/#abc-{index}")
        workspace = page.locator(".workspace")
        expect(button(page, "Continue")).to_be_enabled()
        if theme != "default":
            button(page, "Appearance settings").click()
            dialog = page.get_by_role("dialog")
            button(dialog, THEMES[theme][0]).click()
            button(dialog, "Apply").click()
            expect(dialog).to_be_hidden()
            # Confirm the setting persists and dismiss the transient save notice.
            page.reload()
            expect(button(page, "Continue")).to_be_enabled()
        expect(workspace).to_have_attribute("data-theme", theme)
        expect(workspace).to_have_attribute("data-mode", mode)
        if draft:
            page.get_by_role("textbox", name="Message", exact=True).fill(draft)
            expect(button(page, "Context usage")).to_contain_text("%")
        page.locator("main h1").click()
        page.mouse.move(0, 0)
        page.evaluate("document.fonts.ready")
        expect(page.locator(".toast")).to_be_empty()
        expect(page.locator("main h1")).to_have_text(CHATS[index][0])
        if "```" in CHATS[index][2]:
            expect(page.locator(".fence pre code [data-syntax]").first).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(page.locator(".transcript .bubble")).to_be_in_viewport(ratio=1)
        expect(button(page, "Continue")).to_be_in_viewport(ratio=1)
        path = IMAGES / f"{name}.png"
        page.screenshot(path=path, animations="disabled")
        print(f"PASS {theme} {mode} {path.name}", flush=True)
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subset = parser.add_mutually_exclusive_group()
    subset.add_argument("--themes-only", action="store_true", help="refresh just the theme gallery")
    subset.add_argument("--code-only", action="store_true", help="refresh the Python and SQL examples")
    args = parser.parse_args()
    IMAGES.mkdir(parents=True, exist_ok=True)
    (IMAGES / "themes").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".readme-", dir=ROOT / "tests") as directory:
        backend, placeholder = isolated_backend(Path(directory).resolve(), None)
        seed(backend, placeholder)
        with serve(backend) as base, sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                if not args.themes_only and not args.code_only:
                    capture(browser, base, 0, "fieldwork-chat", draft="Turn this into a scorecard I can reuse.")
                    capture(browser, base, 2, "fieldwork-mobile", mobile=True)
                if not args.themes_only:
                    capture(browser, base, 1, "fieldwork-code", mode="dark")
                for key, (_, title, draft, mobile_mode) in THEMES.items():
                    index = next(i for i, chat in enumerate(CHATS) if chat[0] == title)
                    if args.code_only and "```" not in CHATS[index][2]:
                        continue
                    for mode in ("light", "dark"):
                        capture(browser, base, index, f"themes/{key}-{mode}", theme=key, mode=mode, draft=draft)
                    if not args.code_only and key != "default":  # Default already has a mobile example.
                        capture(browser, base, 2, f"themes/{key}-mobile", theme=key, mobile=True, mode=mobile_mode)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
