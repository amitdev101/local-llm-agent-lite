"""Capture the mounted Fieldwork build with disposable, illustrative chat history.

Run with the repository Python environment and Playwright. No model weights,
downloads, user chats or persistent browser profile are needed.
"""

import os
from pathlib import Path
import tempfile

from check_live import ROOT, button, expect, isolated_backend, serve, sync_playwright


IMAGES = ROOT / "frontend2" / "docs" / "images"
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
]


def seed(backend, placeholder):
    # Hide the interrupted conversation that check_live creates for recovery tests.
    for chat in backend.list_chats():
        backend.set_chat_visibility(chat["id"], backend.ChatVisibility(visibility="archived"))
    model = placeholder.with_name(MODEL)
    model.touch()
    backend.load_model(backend.LoadRequest(model_path=str(model), context_size=8192))

    pinned = ["Prompt notebook", "Python reference"]
    titles = [chat[0] for chat in CHATS] + ["Weekend photo walk", "SQLite query review", "Release notes"] + pinned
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


def capture(browser, base, index, name, *, mode="light", draft="", mobile=False):
    page = browser.new_page(
        viewport={"width": 414, "height": 896} if mobile else {"width": 1152, "height": 832},
        color_scheme=mode, is_mobile=mobile, has_touch=mobile,
        device_scale_factor=2 if mobile else 1.5,
    )
    try:
        page.goto(f"{base}/frontend2/#abc-{index}")
        expect(page.locator(".workspace")).to_have_attribute("data-mode", mode)
        expect(button(page, "Continue")).to_be_enabled()
        if draft:
            page.get_by_role("textbox", name="Message", exact=True).fill(draft)
            expect(button(page, "Context usage")).to_contain_text("%")
        page.locator("main h1").click()
        page.evaluate("document.fonts.ready")
        expect(page.locator(".transcript .bubble")).to_be_in_viewport(ratio=1)
        expect(button(page, "Continue")).to_be_in_viewport(ratio=1)
        path = IMAGES / f"{name}.png"
        page.screenshot(path=path, animations="disabled")
        print(path)
    finally:
        page.close()


def main():
    with tempfile.TemporaryDirectory(prefix=".readme-", dir=ROOT / "tests") as directory:
        backend, placeholder = isolated_backend(Path(directory).resolve(), None)
        seed(backend, placeholder)
        with serve(backend) as base, sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                capture(browser, base, 0, "fieldwork-chat", draft="Turn this into a scorecard I can reuse.")
                capture(browser, base, 1, "fieldwork-code", mode="dark")
                capture(browser, base, 2, "fieldwork-mobile", mobile=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
