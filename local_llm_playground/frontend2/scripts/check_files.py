"""Check attachment privacy through queue edits, reload and search consent in a disposable playground."""
import os
from pathlib import Path
import tempfile
from unittest.mock import Mock, call

from check_live import (
    ROOT, SEARCH_URL, PreviewModel, button, expect, isolated_backend, load_model, serve, sync_playwright,
)


HISTORY = "Private conversation 7bea"
PLAIN = "Osaka rainfall in May"
CUSTOM = "Kyoto rainfall in June"
REVISED = "Kyoto rainfall in July"
FIRST_FILE = "Private observation bf43"
SECOND_FILE = "Private observation c972"


class RecordingModel(PreviewModel):
    def __init__(self, **settings):
        super().__init__(**settings)
        self.prompts = []

    def create_chat_completion(self, **kwargs):
        # Inspect just this turn, without matching attachments in earlier turns.
        self.prompts.append(kwargs["messages"][-1]["content"])
        return super().create_chat_completion(**kwargs)


def attach(page, name, marker):
    with page.expect_file_chooser() as chooser:
        button(page, "Attach files").click()
    chooser.value.set_files({"name": name, "mimeType": "text/plain", "buffer": marker.encode()})
    expect(button(page, "Preview " + name)).to_be_visible()


def queue_search(page, prompt, query, name, marker):
    draft = page.get_by_role("textbox", name="Message", exact=True)
    draft.fill(prompt)
    attach(page, name, marker)
    dialog = page.get_by_role("dialog")
    button(page, "Add").click()
    button(dialog, "Web search").click()
    field = dialog.get_by_role("textbox", name="Search query", exact=True)
    expect(field).to_have_value("")
    if query:
        field.fill(query)
    button(dialog, "Use search").click()
    expect(draft).to_have_value(prompt)
    button(page, "Queue prompt").click()
    expect(draft).to_have_value("")
    expect(button(page, "Preview " + name)).to_be_hidden()


def edit(page, prompt, query, new_prompt, new_query=None):
    row = page.locator(".queued").filter(has_text=prompt)
    button(row, "Edit queued prompt").click()
    dialog = page.get_by_role("dialog")
    text = dialog.get_by_role("textbox", name="Queued prompt", exact=True)
    search = dialog.get_by_role("textbox", name="Queued search query", exact=True)
    expect(text).to_have_value(prompt)
    expect(search).to_have_value(query)
    text.fill(new_prompt)
    expect(search).to_have_value(query)
    if new_query:
        search.fill(new_query)
    button(dialog, "Save changes").click()
    expect(dialog).to_be_hidden()


def consent(page, query):
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text(SEARCH_URL)
    expect(dialog.get_by_text(query, exact=True)).to_be_visible()
    for private in (HISTORY, FIRST_FILE, SECOND_FILE):
        expect(dialog).not_to_contain_text(private)
    return dialog


def check_files(page, backend, requests):
    fake = backend.runtime.llm
    transcript = page.locator(".transcript")
    resume = button(page, "Resume queue")
    queue = page.locator(".queued")
    button(page, "New chat").click()
    draft = page.get_by_role("textbox", name="Message", exact=True)
    draft.fill(HISTORY)
    attach(page, "remove.txt", FIRST_FILE)
    button(page, "Preview remove.txt").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text(FIRST_FILE)
    button(dialog, "Close").click()
    button(page, "Remove remove.txt").click()
    expect(button(page, "Preview remove.txt")).to_be_hidden()
    button(page, "Send").click()
    expect(transcript).to_contain_text("Reply 1")
    assert requests[0]["message"] == HISTORY and not requests[0].get("web_query")
    print("PASS preview and removal keep the first message free of attachment text")

    queue_search(page, PLAIN, "", "osaka.txt", FIRST_FILE)
    queue_search(page, "Check the second report", CUSTOM, "kyoto.txt", SECOND_FILE)
    expect(queue).to_have_count(2)
    with page.expect_response("**/api/generation/stop") as stopping:
        button(page, "Stop reply").click()
    assert stopping.value.json()["stopping"]
    fake.reply.set()
    expect(resume).to_be_enabled()
    edit(page, PLAIN, PLAIN, "Explain the first report")
    edit(page, "Check the second report", CUSTOM, "Explain the second report", REVISED)
    page.reload()
    expect(resume).to_be_enabled()
    expect(queue).to_have_count(2)
    resume.click()
    button(consent(page, PLAIN), "Cancel").click()
    expect(resume).to_be_enabled()
    expect(queue).to_have_count(2)
    assert len(requests) == 1
    backend.search_web.assert_not_called()
    print("PASS Stop, edits, refresh and cancellation leave both searches paused")

    resume.click()
    button(consent(page, PLAIN), "Search and send").click()
    expect(transcript).to_contain_text("Reply 2 finished")
    second_dialog = consent(page, REVISED)
    backend.search_web.assert_called_once_with(SEARCH_URL, PLAIN)
    assert len(requests) == 2
    button(second_dialog, "Search and send").click()
    expect(transcript).to_contain_text("Reply 3 finished")
    expect(button(page, "Continue")).to_be_enabled()
    expect(queue).to_have_count(0)
    assert backend.search_web.call_args_list == [call(SEARCH_URL, PLAIN), call(SEARCH_URL, REVISED)]
    assert [req.get("web_query") for req in requests] == [None, PLAIN, REVISED]
    _, first, second = fake.prompts
    assert first.startswith("Explain the first report") and FIRST_FILE in first and SECOND_FILE not in first
    assert second.startswith("Explain the second report") and SECOND_FILE in second and FIRST_FILE not in second
    print("PASS only confirmed queries reach search and each edited prompt reaches the model with its own file")


def check_documents(page, backend, requests):
    dialog = page.get_by_role("dialog")
    draft = page.get_by_role("textbox", name="Message", exact=True)
    button(page, "New chat").click()
    backend.search_web.reset_mock()
    backend.search_web.return_value = [{"url": "https://example.org/path", "title": "Local fixture", "snippet": "Note"}]
    backend.markitdown_available = Mock(return_value=True)
    backend.office_text = Mock(return_value="Office text")
    backend.pdf_attachment_text = Mock(side_effect=[{"page_count": 235}, {"contents": "[Page 4]\nLocal PDF"}])
    backend.native_searxng = Mock()
    backend.native_searxng.status.return_value = {"container": "stopped", "url": SEARCH_URL, "folder": "sandbox"}
    button(page, "Add").click()
    button(dialog, "Add-ons").click()
    expect(dialog.get_by_label("SearXNG URL")).to_have_value(SEARCH_URL)
    dialog.get_by_label("MarkItDown", exact=True).check()
    dialog.get_by_text("Local SearXNG setup", exact=True).click()
    dialog.get_by_label("Native", exact=True).check()
    backend.native_searxng.status.assert_not_called()
    button(dialog, "Check status").click()
    expect(dialog.get_by_text("Stopped", exact=True)).to_be_visible()
    backend.native_searxng.manage.assert_not_called()
    backend.search_web.assert_not_called()
    button(dialog, "Test connection").click()
    expect(dialog).to_contain_text("Connected. Search returned results.")
    backend.search_web.assert_called_once_with(SEARCH_URL, "SearXNG")
    button(dialog, "Save add-ons").click()
    expect(dialog).to_be_hidden()
    assert backend.read_config()["markitdown_enabled"]
    button(page, "Tune response").click()
    dialog.get_by_label("Temperature").fill("0.35")
    dialog.get_by_label("Save response settings as defaults for new chats").check()
    button(dialog, "Apply").click()
    expect(dialog).to_be_hidden()
    assert backend.read_config()["temperature"] == 0.35
    print("PASS add-on setup and test require clicks, settings persist on the temporary server")

    draft.fill("Check the attachments")
    with page.expect_file_chooser() as chooser:
        button(page, "Attach files").click()
    chooser.value.set_files([
        {"name": "notes.docx", "mimeType": "application/octet-stream", "buffer": b"test office"},
        {"name": "long.pdf", "mimeType": "application/pdf", "buffer": b"test PDF"},
    ])
    dialog.get_by_label("First page").fill("4")
    dialog.get_by_label("Last page").fill("4")
    button(dialog, "Extract pages").click()
    expect(button(page, "Preview long.pdf (pages 4–4)")).to_be_visible()
    assert backend.pdf_attachment_text.call_args.args[1:] == (4, 4)
    assert backend.office_text.call_args.args[1] == ".docx"
    assert not page.evaluate("JSON.stringify(localStorage).includes('Local PDF')")
    page.reload()
    expect(button(page, "Preview notes.docx")).to_be_visible()
    button(page, "Context usage").click()
    dialog.get_by_text("Preview draft context", exact=True).click()
    expect(dialog).to_contain_text("Local PDF")
    expect(dialog).to_contain_text("Office text")
    button(dialog, "Close").click()
    other = page.context.new_page()
    other.goto(page.url)
    expect(other.get_by_text("Reattach or remove missing files before sending.")).to_be_visible()
    expect(button(other, "Send")).to_be_disabled()
    other.close()
    button(page, "Remove notes.docx").click()
    button(page, "Remove long.pdf (pages 4–4)").click()
    print("PASS Office and PDF extraction contracts, page choice, context preview, tab recovery and missing files")

    button(page, "Add").click()
    button(dialog, "Web search").click()
    dialog.get_by_label("Search query").fill("Library hours")
    button(dialog, "Use search").click()
    button(page, "Expand editor").click()
    editor = dialog.get_by_label("Expanded message")
    editor.fill("Hours")
    editor.press("Enter")
    editor.press_sequentially("on Sunday")
    editor.press("Control+Enter")
    consent(page, "Library hours")
    # Simulate settings edited in a different client during confirmation.
    backend.write_config({"searxng_url": "http://127.0.0.1:8889"})
    button(dialog, "Search and send").click()
    expect(page.get_by_role("alert")).to_contain_text("destination changed")
    assert len(requests) == 3 and backend.search_web.call_count == 1
    expect(draft).to_have_value("Hours\non Sunday")
    backend.write_config({"searxng_url": SEARCH_URL})
    button(page, "Send").click()
    button(consent(page, "Library hours"), "Search and send").click()
    expect(button(page, "Continue")).to_be_enabled()
    assert requests[-1]["message"] == "Hours\non Sunday" and requests[-1]["temperature"] == 0.35
    backend.search_web.assert_called_with(SEARCH_URL, "Library hours")
    page.reload()
    button(page, "Activity").click()
    page.locator(".events summary").first.click()
    expect(page.get_by_role("link", name="Local fixture")).to_have_attribute("href", "https://example.org/path")
    print("PASS expanded editor, changed search destination rejection, saved source link and explicit confirmation")


def run(browser, base, backend, model):
    context = browser.new_context(viewport={"width": 1440, "height": 950}, reduced_motion="reduce",
                                  service_workers="block")
    page = context.new_page()
    page.set_default_timeout(10_000)
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def local_only(route):
        req = route.request
        if not req.url.startswith(base + "/"):
            errors.append(f"Unexpected external request {req.url}")
            return route.abort()
        if req.url.endswith("/generate") and req.method == "POST":
            requests.append(req.post_data_json)
        route.continue_()

    context.route("**/*", local_only)
    assert page.goto(base + "/frontend2/").ok
    load_model(page, model)
    check_files(page, backend, requests)
    check_documents(page, backend, requests)
    assert not errors, errors
    context.close()


def main():
    if not (ROOT / "frontend2/dist/index.html").is_file():
        raise SystemExit("Build frontend2 with pnpm run build first")
    with tempfile.TemporaryDirectory(prefix=".files-", dir=ROOT / "tests") as directory:
        backend, model = isolated_backend(Path(directory).resolve(), None)
        backend.Llama = RecordingModel
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, model)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
