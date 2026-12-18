"""Exercise the live appearance editor with temporary chats, storage and model state."""

import argparse
import json
import os
from pathlib import Path
import re
import tempfile

from check_coding import authorize
from check_live import ROOT, PreviewModel, button, expect, isolated_backend, load_model, serve, sync_playwright

KEY = "playground.frontend2.appearance.v1"
DESKTOP = {"width": 1440, "height": 950}
DRAFT = "A private draft that must stay in the browser."
PROMPT = "Write a short guide to the alpine trail."


class AppearanceModel(PreviewModel):
    """Keep a second reply open while a reader revisits the first one."""

    def create_chat_completion(self, **kwargs):
        self.calls += 1
        if self.calls == 1:
            text = "\n\n".join(
                f"**Marker {index}.** Follow the ridge to the next sign and check the trail map."
                for index in range(1, 18)
            )
            yield {"choices": [{"delta": {"content": text}}]}
            return
        yield {"choices": [{"delta": {"content": "Looking at the route"}}]}
        if not self.reply.wait(timeout=75):
            raise RuntimeError("The appearance check did not release the second reply")
        yield {"choices": [{"delta": {"content": " with you."}}]}


def saved(page):
    return page.evaluate("key => JSON.parse(localStorage.getItem(key))", KEY)


def editor(page, tab=None):
    button(page, "Appearance settings").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    if tab:
        button(dialog, tab).click()
    return dialog


def check_stream(page, model, capture):
    app = page.locator(".workspace.live")
    draft = page.locator("textarea[aria-label=Message]")
    transcript = page.locator(".transcript")
    draft.fill(PROMPT)
    button(page, "Send").click()
    expect(button(page, "Continue")).to_be_enabled()
    draft.fill("What comes next?")
    button(page, "Send").click()
    try:
        expect(transcript).to_contain_text("Looking at the route")
        details = button(transcript, "Response details").first
        details.click()
        expect(details).to_have_attribute("aria-expanded", "true")
        draft.fill(DRAFT)
        draft.evaluate("el => el.setSelectionRange(2, 9)")
        transcript.evaluate("el => { el.scrollTop = 0 }")
        expect(transcript.get_by_text("Marker 1.", exact=True)).to_be_in_viewport()
        dialog = editor(page)
        button(dialog, "Claude").click()
        button(dialog, "Dark").click()
        expect(app).to_have_attribute("data-theme", "claude")
        expect(app).to_have_attribute("data-mode", "dark")
        capture("theme")
        button(dialog, "Layout").click()
        button(dialog, "Workbench").click()
        dialog.get_by_role("combobox", name="Typeface").select_option("serif")
        size = dialog.get_by_role("slider", name="Text size")
        size.press("End")
        expect(size).to_have_value("22")
        expect(app).to_have_attribute("data-preset", "Workbench")
        expect(app).to_have_attribute("data-metrics", "true")
        expect(transcript.locator(".assistant .prose").first).to_have_css("font-size", "22px")
        capture("layout")
        button(dialog, "Apply").click()
        expect(dialog).to_be_hidden()
        expect(button(page, "Appearance settings")).to_be_focused()
        expect(draft).to_have_value(DRAFT)
        assert draft.evaluate("el => [el.selectionStart, el.selectionEnd]") == [2, 9]
        expect(details).to_have_attribute("aria-expanded", "true")
        expect(transcript.get_by_text("Marker 1.", exact=True)).to_be_in_viewport()
        expect(button(page, "Stop reply")).to_be_visible()
        assert saved(page)["fontSize"] == 22
    finally:
        model.reply.set()
    expect(transcript).to_contain_text("Looking at the route with you.")
    expect(button(page, "Continue")).to_be_enabled()
    assert model.calls == 2
    expect(draft).to_have_value(DRAFT)
    print("PASS appearance changes preserve stream, draft, selection, focus, details and reading position", flush=True)


def check_layout(page, capture):
    app = page.locator(".workspace.live")
    before = saved(page)
    page.reload()
    expect(app).to_have_attribute("data-theme", "claude")
    expect(app).to_have_attribute("data-mode", "dark")
    expect(app).to_have_attribute("data-preset", "Workbench")
    expect(page.locator("textarea[aria-label=Message]")).to_have_value(DRAFT)
    dialog = editor(page)
    button(dialog, "Reset").click()
    expect(app).to_have_attribute("data-theme", "default")
    button(dialog, "ChatGPT").click()
    button(dialog, "Layout").click()
    button(dialog, "Reading").click()
    expect(app).to_have_attribute("data-preset", "Reading")
    button(dialog, "Workspace").click()
    dialog.get_by_role("combobox", name="History panel").select_option("collapsed")
    dialog.get_by_role("combobox", name="Review panel").select_option("sheet")
    button(dialog, "Pin Plan").click()
    capture("workspace")
    button(dialog, "Cancel").click()
    expect(app).to_have_attribute("data-theme", "claude")
    expect(app).to_have_attribute("data-preset", "Workbench")
    expect(page.get_by_role("navigation", name="Chat history")).to_be_visible()
    assert saved(page) == before

    dialog = editor(page)
    for width, height in ((320, 740), (1440, 950)):
        page.set_viewport_size({"width": width, "height": height})
        for tab in ("Theme", "Layout", "Workspace", "Transfer"):
            button(dialog, tab).click()
            expect(button(dialog, "Apply")).to_be_in_viewport(ratio=1)
            assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), (tab, width)
            if width == 320:
                capture(f"mobile-{tab.lower()}")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    assert saved(page) == before
    print("PASS reset and cancel restore the applied layout and all four sections fit at 320 and 1440 pixels", flush=True)


def upload(dialog, text):
    dialog.locator("input[type=file]").set_input_files(
        {"name": "appearance.json", "mimeType": "application/json", "buffer": text.encode()}
    )


def check_transfer(page, project, capture):
    folder = project / "private-workspace-path"
    folder.mkdir()
    authorize(page, folder)
    app = page.locator(".workspace.live")
    before = saved(page)
    dialog = editor(page, "Transfer")
    capture("transfer")
    with page.expect_download() as download:
        button(dialog, "Export JSON").click()
    exported = download.value.path().read_text(encoding="utf-8")
    record = json.loads(exported)
    assert record["version"] == 1 and record["theme"] == "claude"
    for private in (DRAFT, PROMPT, folder.name, "A-preview.gguf", "allow_changes", "tool_access", "request_id"):
        assert private not in exported, private
    for invalid in (
        "{bad json",
        json.dumps({**record, "theme": "chatgpt", "customCSS": "body {}"}),
        json.dumps({**record, "custom": {"default": {"light": "#ffffff", "dark": "#000000"}}}),
    ):
        upload(dialog, invalid)
        expect(dialog.get_by_role("alert").first).to_be_visible()
        expect(app).to_have_attribute("data-theme", "claude")
        assert saved(page) == before
        button(dialog, "Cancel").click()
        dialog = editor(page, "Transfer")
    valid = json.dumps({**record, "theme": "github-copilot", "mode": "system"})
    upload(dialog, valid)
    expect(app).to_have_attribute("data-theme", "github-copilot")
    assert saved(page) == before
    button(dialog, "Cancel").click()
    expect(app).to_have_attribute("data-theme", "claude")
    assert saved(page) == before
    dialog = editor(page, "Transfer")
    upload(dialog, valid)
    expect(app).to_have_attribute("data-theme", "github-copilot")
    button(dialog, "Apply").click()
    expect(button(page, "Workspace access")).to_be_visible()
    expect(app).to_have_attribute("data-mode", "light")
    page.emulate_media(color_scheme="dark")
    expect(app).to_have_attribute("data-mode", "dark")
    page.reload()
    expect(app).to_have_attribute("data-theme", "github-copilot")
    expect(button(page, "Workspace access")).to_be_hidden()
    dialog = editor(page)
    button(dialog, "Light").click()
    button(dialog, "Apply").click()
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        expect(app).to_have_attribute("data-mode", "light")
    print("PASS export excludes private data, imports validate before Apply, only System follows OS changes", flush=True)


def check_personalization(page, capture):
    app = page.locator(".workspace.live")
    previous = saved(page)
    page.evaluate("""() => localStorage.setItem('playground.appearance.v1',
        JSON.stringify({theme: 'playground', mode: 'dark'}))""")
    dialog = editor(page, "Transfer")
    button(dialog, "Use original playground theme").click()
    expect(app).to_have_attribute("data-theme", "default")
    expect(app).to_have_attribute("data-mode", "dark")
    assert saved(page) == previous
    button(dialog, "Theme").click()
    button(dialog, "Custom accent").click()
    light = dialog.get_by_role("textbox", name="Light accent", exact=True)
    light.fill("#ffffff")
    expect(button(dialog, "Apply")).to_be_disabled()
    expect(dialog.get_by_role("alert")).to_contain_text("contrast")
    light.fill("#02577c")
    dialog.get_by_role("textbox", name="Dark accent", exact=True).fill("#a1e8fb")
    expect(button(dialog, "Apply")).to_be_enabled()
    capture("accents")
    button(dialog, "Workspace").click()
    button(dialog, "Pin Plan").click()
    button(dialog, "Pin Focus").click()
    expect(button(dialog, "Pin Workspace")).to_be_disabled()
    dialog.get_by_role("combobox", name="History panel").select_option("collapsed")
    button(dialog, "Apply").click()
    page.reload()
    expect(button(page, "Open sidebar")).to_be_visible()
    expect(button(page, "Shortcut · Plan")).to_be_visible()
    assert saved(page)["custom"]["default"] == {"light": "#02577c", "dark": "#a1e8fb"}
    assert app.evaluate("el => el.style.getPropertyValue('--accent').trim()") == "#a1e8fb"
    button(page, "Shortcut · Plan").click()
    expect(button(page, "Exit plan")).to_be_visible()
    button(page, "Exit plan").click()
    button(page, "Shortcut · Focus").click()
    button(page, "Exit focus").click()
    expect(page.locator("textarea[aria-label=Message]")).to_have_value(re.compile(".*private draft", re.S))
    print("PASS custom colors, optional theme migration and pinned shortcuts survive a reload", flush=True)


def check_storage(page):
    app = page.locator(".workspace.live")
    page.evaluate("key => localStorage.setItem(key, '{invalid')", KEY)
    page.reload()
    expect(app).to_have_attribute("data-theme", "default")
    warning = page.get_by_text(re.compile("appearance", re.I)).first
    expect(warning).to_be_visible()
    page.evaluate("key => localStorage.removeItem(key)", KEY)
    page.reload()
    expect(button(page, "Continue")).to_be_enabled()
    page.evaluate("""key => {
        const original = Storage.prototype.setItem
        Storage.prototype.setItem = function(name, value) {
            if (name === key) throw new DOMException("Storage blocked", "SecurityError")
            return original.call(this, name, value)
        }
    }""", KEY)
    dialog = editor(page)
    button(dialog, "ChatGPT").click()
    button(dialog, "Apply").click()
    expect(dialog).to_be_hidden()
    expect(app).to_have_attribute("data-theme", "chatgpt")
    expect(warning).to_be_visible()
    assert saved(page) is None
    draft = page.locator("textarea[aria-label=Message]")
    draft.fill("Still editable")
    expect(draft).to_have_value("Still editable")
    page.reload()
    expect(app).to_have_attribute("data-theme", "default")
    print("PASS corrupt and blocked appearance storage show warnings and leave chat usable", flush=True)


def run(browser, base, backend, model, project, screenshots):
    context = browser.new_context(viewport=DESKTOP, reduced_motion="reduce", color_scheme="light",
                                  service_workers="block", accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(10_000)
    errors = []
    page.on("pageerror", lambda error: errors.append(error.stack or str(error)))

    def capture(name):
        if screenshots:
            page.screenshot(path=ROOT / f"frontend2/test-results/appearance-{name}.png")

    def local_only(route):
        if not route.request.url.startswith(base + "/"):
            errors.append(f"Unexpected external request {route.request.url}")
            return route.abort()
        route.continue_()

    context.route("**/*", local_only)
    try:
        assert page.goto(base + "/frontend2/").ok
        load_model(page, model)
        check_stream(page, backend.runtime.llm, capture)
        check_layout(page, capture)
        check_transfer(page, project, capture)
        check_personalization(page, capture)
        check_storage(page)
        assert not errors, errors
    except Exception:
        capture("failure")
        print("Browser errors:", errors, flush=True)
        print(ascii(page.locator("body").inner_text()[-1250:]), flush=True)
        raise
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix=".appearance-", dir=ROOT / "tests") as directory:
        project = Path(directory).resolve()
        backend, model = isolated_backend(project, None)
        backend.Llama = AppearanceModel
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, model, project, args.screenshots)
            finally:
                browser.close()
    print("All live appearance checks passed.")


if __name__ == "__main__":
    main()
