"""Check the built Fieldwork highlighter with disposable chats and a gated local model."""
import json
import os
from pathlib import Path
import re
import tempfile

from check_appearance import DESKTOP, editor, saved, upload
from check_library import download_backup, library
from check_live import ROOT, PreviewModel, button, expect, isolated_backend, load_model, serve, sync_playwright


TITLE = "Saved examples"
PYTHON = 'def greet(name):\n\t# café 🐍\n\n\treturn "<think>example</think>" + name * 2  # ' + "wide " * 30 + "end"
SQL = "SELECT name, 'active' FROM projects WHERE id = 42;"
SHELL = '$count = 12\nWrite-Output "Total: $count"  # count'
HTML = ('<script>window.executed = true</script>\n'
        '<img src="https://example.invalid/track" onerror="window.executed = true">')
EXAMPLES = (("Python", PYTHON), ("SQL", SQL), ("PowerShell", SHELL), ("HTML", HTML))
ANSWER = (f"Inline `return` stays plain.\n\n```Py title\n{PYTHON}\n```\n\n~~~SQL\n{SQL}\n~~~\n\n"
          f"```pwsh\n{SHELL}\n```\n\n```html\n{HTML}\n```")
PLAIN = ("unlabeled", "plain text", "unknown", 'x = "' + "x" * 30_001 + '"', "print('unfinished')")
FENCES = ".transcript .fence"
TOKEN = "pre code span[data-syntax]"


def seed(backend):
    def chat(title, content):
        identifier = backend.create_chat(backend.ChatCreate())["id"]
        backend.rename_chat(identifier, backend.ChatUpdate(title=title))
        backend.append_event(identifier, {"type": "user", "request_id": "ask", "content": "Show some code."})
        backend.append_event(identifier, {
            "type": "assistant", "request_id": "ask", "message_id": "example",
            "status": "complete", "content": content,
        })
        return identifier

    original = chat(TITLE, "<think>Private trace</think>" + ANSWER)
    branch = backend.branch_chat(original, backend.BranchRequest(message_id="example"))
    backend.append_event(branch["id"], {
        "type": "assistant", "request_id": "ask", "message_id": "alternative",
        "status": "complete", "content": f"```sql\n{SQL}\n```",
    })
    labels = ("", "text", "<img/src=x>" + "x" * 120, "python", "py")
    return chat("Plain examples", "\n```\n\n".join(f"```{label}\n{text}" for label, text in zip(labels, PLAIN)))


class CodeModel(PreviewModel):
    def create_chat_completion(self, **kwargs):
        self.calls += 1
        yield {"choices": [{"delta": {"content": f"```sql\n{SQL}"}}]}
        if self.calls == 1 and not self.reply.wait(timeout=30):
            raise RuntimeError("Test did not release the reply")
        for part in ("\n``", "`"):
            yield {"choices": [{"delta": {"content": part}}]}


# Hold a real worker message at the browser boundary. Let the production queue
# handle all scheduling, cancellation, result validation and timeout decisions.
PROBE = """
Object.defineProperty(navigator, 'clipboard', {value: {writeText: async text => { window.copied = text }}})
window.probe = {starts:0, jobs:0, terminations:0, errors:0, hold:sessionStorage.getItem('hold')}
window.Worker = class extends Worker {
    constructor(...args) {
        super(...args)
        probe.starts++
        this.addEventListener('error', () => probe.errors++)
        this.addEventListener('message', event => {
            if (probe.hold !== (event.data === 'ready' ? 'ready' : 'result')) return
            event.stopImmediatePropagation()
            probe.hold = null
            probe.release = () => this.dispatchEvent(new MessageEvent('message', {data:event.data}))
        })
    }
    postMessage(...args) { probe.jobs++; super.postMessage(...args) }
    terminate() { probe.terminations++; super.terminate() }
}
"""


def copy(page, target, expected):
    page.evaluate("window.copied = null")
    target.click()
    page.wait_for_function("window.copied !== null")
    assert page.evaluate("window.copied") == expected


def check_plain(page):
    fences = page.locator(FENCES)
    expect(fences).to_have_count(len(PLAIN))
    for fence, text in zip(fences.all(), PLAIN):
        assert fence.locator("pre code").text_content() == text
        copy(page, button(fence, "Copy code"), text)
    assert len(fences.nth(2).locator(".language span").first.inner_text()) <= 48
    expect(fences.locator("img, span[data-syntax]")).to_have_count(0)
    assert page.evaluate("probe.starts") == 0
    print("PASS missing, plain, unknown, oversized and unclosed fences skip the worker and copy exactly")


def check_replies(page):
    page.evaluate("probe.hold = 'ready'")
    button(page.get_by_role("navigation", name="Chat history"), TITLE).click()
    fences = page.locator(FENCES)
    expect(fences).to_have_count(len(EXAMPLES))
    page.wait_for_function("!!probe.release")
    copy(page, button(fences.first, "Copy code"), PYTHON)
    region = fences.first.get_by_role("region", name="Code", exact=True)
    region.evaluate("""pre => {
        const range = document.createRange()
        range.selectNodeContents(pre.querySelector('code'))
        const selection = getSelection()
        selection.removeAllRanges()
        selection.addRange(range)
        probe.release()
    }""")
    expect(fences.nth(1).locator(TOKEN).first).to_be_attached()
    assert page.evaluate("getSelection().toString()") == PYTHON
    expect(fences.first.locator(TOKEN)).to_have_count(0)
    page.evaluate("getSelection().removeAllRanges()")
    for fence, (label, text) in zip(fences.all(), EXAMPLES):
        fence.scroll_into_view_if_needed()
        expect(fence.locator(".language span").first).to_have_text(label)
        spans = fence.locator(TOKEN)
        expect(spans.first).to_be_attached()
        assert len(set(spans.evaluate_all("nodes => nodes.map(n => n.dataset.syntax)"))) >= 2, label
        assert fence.locator("pre code").text_content() == text, label
        copy(page, button(fence, "Copy code"), text)
    expect(page.locator(".transcript .trace")).to_have_text("Private trace")
    expect(page.locator(".transcript code.inline")).to_have_text("return")
    expect(page.locator(".transcript code.inline span, .transcript img, .transcript script")).to_have_count(0)
    assert not page.evaluate("window.executed")
    copy(page, button(page, "Copy answer"), ANSWER)
    print("PASS selection, exact copy before and after coloring, Unicode, literal tags and hidden reasoning")


def luminance(color):
    rgb = re.fullmatch(r"rgb\((\d+), (\d+), (\d+)\)", color)
    assert rgb, color
    values = [int(n) / 255 for n in rgb.groups()]
    r, g, b = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in values]
    return .2126 * r + .7152 * g + .0722 * b


def check_themes(page):
    fences = page.locator(FENCES)
    spans = fences.locator(TOKEN)
    first = spans.first.element_handle()
    jobs = page.evaluate("probe.jobs")
    palettes = set()
    dialog = editor(page)
    for theme in ("Default", "ChatGPT", "Claude", "GitHub Copilot"):
        button(dialog, theme).click()
        for mode in ("Light", "Dark"):
            button(dialog, mode).click()
            expect(page.locator(".workspace")).to_have_attribute("data-mode", mode.lower())
            background = luminance(fences.first.evaluate("el => getComputedStyle(el).backgroundColor"))
            colors = spans.evaluate_all("nodes => nodes.map(n => getComputedStyle(n).color)")
            assert len(set(colors)) >= 4, (theme, mode, set(colors))
            palettes.add(tuple(colors))
            for color in set(colors):
                ink = luminance(color)
                ratio = (max(ink, background) + .05) / (min(ink, background) + .05)
                assert ratio >= 4.5, (theme, mode, color, ratio)
    assert len(palettes) == 8
    button(dialog, "Custom accent").click()
    dialog.get_by_role("textbox", name="Dark accent", exact=True).fill("#a1e8fb")
    assert spans.evaluate_all("nodes => nodes.map(n => getComputedStyle(n).color)") == colors
    button(dialog, "Apply").click()
    assert first.evaluate("node => node.isConnected")
    assert page.evaluate("[probe.starts, probe.jobs]") == [1, jobs]
    copy(page, button(fences.first, "Copy code"), PYTHON)
    page.emulate_media(forced_colors="active")
    assert spans.evaluate_all("nodes => new Set(nodes.map(n => getComputedStyle(n).color)).size") == 1
    page.emulate_media(forced_colors="none")
    print("PASS all eight palettes meet 4.5:1 on rendered fences, reuse tokens and respect forced colors")


def check_comparison(page):
    button(page, "Answer actions").click()
    button(page, "Compare answers").click()
    dialog = page.get_by_role("dialog")
    for name, expected in (("Original", PYTHON), ("Alternative", SQL)):
        fence = dialog.get_by_role("article", name=name, exact=True).locator(".fence").first
        expect(fence.locator(TOKEN).first).to_be_attached()
        copy(page, button(fence, "Copy code"), expected)
    expect(dialog).not_to_contain_text("Private trace")
    button(dialog, "Close").click()
    print("PASS both comparison panes independently highlight and copy their saved answers")


def check_settings(page):
    fences = page.locator(FENCES)
    region = fences.first.locator("pre")
    region.scroll_into_view_if_needed()
    region.evaluate("el => el.scrollLeft = 80")
    for decision in ("Cancel", "Apply"):
        dialog = editor(page, "Layout")
        toggle = dialog.get_by_role("checkbox", name="Syntax highlighting")
        expect(toggle).to_be_checked()
        expect(dialog.locator(TOKEN).first).to_be_attached()
        toggle.uncheck()
        expect(dialog.locator(TOKEN)).to_have_count(0)
        expect(fences.locator(TOKEN)).to_have_count(0)
        button(dialog, decision).click()
        if decision == "Cancel":
            expect(fences.first.locator(TOKEN).first).to_be_attached()
        assert region.evaluate("el => el.scrollLeft") == 80
    page.reload(wait_until="networkidle")
    expect(fences).to_have_count(len(EXAMPLES))
    expect(fences.locator(TOKEN)).to_have_count(0)
    assert page.evaluate("probe.starts") == 0 and saved(page)["syntaxHighlighting"] is False
    copy(page, button(fences.first, "Copy code"), PYTHON)
    dialog = editor(page, "Transfer")
    with page.expect_download() as download:
        button(dialog, "Export JSON").click()
    record = json.loads(download.value.path().read_bytes())
    assert record.pop("syntaxHighlighting") is False
    upload(dialog, json.dumps(record))
    expect(dialog).to_contain_text("Previewing")
    button(dialog, "Apply").click()
    expect(fences.first.locator(TOKEN).first).to_be_attached()
    assert saved(page)["syntaxHighlighting"] is True and saved(page)["theme"] == "github-copilot"
    dialog = library(page)
    button(dialog, "Backups").click()
    data = download_backup(page, dialog)
    assert data["frontend2Appearance"]["syntaxHighlighting"] is True
    data["frontend2Appearance"]["syntaxHighlighting"] = False
    dialog.get_by_label("Choose backup").set_input_files(
        {"name": "appearance.json", "mimeType": "application/json", "buffer": json.dumps(data).encode()}
    )
    dialog.get_by_label("Replace appearance").check()
    button(dialog, "Restore backup").click()
    expect(dialog).to_contain_text("Chats restored")
    button(dialog, "Close chat library").click()
    assert saved(page)["syntaxHighlighting"] is False
    dialog = editor(page, "Layout")
    dialog.get_by_role("checkbox", name="Syntax highlighting").check()
    button(dialog, "Apply").click()
    expect(fences.first.locator(TOKEN).first).to_be_attached()
    print("PASS Cancel, Apply, reload, disabled startup, legacy import, export and backup restore")


def check_reflow(page):
    fence = page.locator(FENCES).first
    for width in (640, 320):
        page.set_viewport_size({"width": width, "height": 740})
        fence.scroll_into_view_if_needed()
        expect(fence.locator(TOKEN).first).to_be_attached()
        assert page.evaluate("""() => ['html', '.workspace', '.transcript', '.read', '.fence'].every(s => {
            const el = document.querySelector(s)
            return el.scrollWidth <= el.clientWidth + 1
        })"""), width
        expect(button(fence, "Copy code")).to_be_in_viewport(ratio=1)
    region = fence.get_by_role("region", name="Code", exact=True)
    assert region.evaluate("el => el.tabIndex === 0 && el.scrollWidth > el.clientWidth")
    region.evaluate("el => el.scrollLeft = 0")
    region.press("ArrowRight")
    expect(region).to_be_focused()
    page.wait_for_function("document.activeElement.scrollLeft > 0")
    copy(page, button(fence, "Copy code"), PYTHON)
    page.set_viewport_size(DESKTOP)
    print("PASS 640px and 320px reflow and keyboard scrolling of a highlighted long line")


def check_switch(page):
    page.evaluate("sessionStorage.setItem('hold', 'result')")
    page.reload()
    page.wait_for_function("!!probe.release")
    history = page.get_by_role("navigation", name="Chat history")
    button(history, TITLE + " · Alternative").click()
    fences = page.locator(FENCES)
    expect(fences).to_have_count(1)
    page.evaluate("probe.release()")
    expect(fences.locator(TOKEN).first).to_be_attached()
    assert fences.locator("pre code").text_content() == SQL
    assert page.evaluate("probe.terminations") == 0
    button(history, TITLE).click()
    expect(fences).to_have_count(len(EXAMPLES))
    expect(fences.first.locator(TOKEN).first).to_be_attached()
    assert fences.first.locator("pre code").text_content() == PYTHON
    print("PASS an old worker result arriving after a chat switch leaves the new chat intact")


def check_failures(page):
    # Keep the first result pending until the production one-second deadline.
    fences = page.locator(FENCES)
    worker = "**/highlight.worker-*.js"
    for fault in ("timeout", "blocked"):
        if fault == "blocked":
            page.evaluate("sessionStorage.removeItem('hold')")
            page.context.route(worker, lambda route: route.abort())
        page.reload()
        expect(fences).to_have_count(len(EXAMPLES))
        page.wait_for_function("probe.terminations > 0")
        if fault == "blocked":
            page.context.unroute(worker)
            assert page.evaluate("probe.errors") == 1
        else:
            assert page.evaluate("!!probe.release && probe.jobs === 1")
        draft = page.get_by_role("textbox", name="Message", exact=True)
        draft.fill("Still editable")
        expect(draft).to_have_value("Still editable")
        draft.fill("")
        copy(page, button(fences.first, "Copy code"), PYTHON)
        assert fences.first.locator("pre code").text_content() == PYTHON
        expect(fences.locator(TOKEN)).to_have_count(0)
        assert page.evaluate("probe.starts") == 1
    print("PASS blocked and stalled workers leave plain code, copy and typing usable")


def check_stream(page, backend, model):
    button(page, "New chat").click()
    load_model(page, model)
    page.get_by_role("textbox", name="Message", exact=True).fill("Stream a query")
    button(page, "Send").click()
    fences = page.locator(FENCES)
    try:
        expect(page.locator(".transcript .assistant .prose")).to_contain_text(SQL)
        expect(fences).to_have_count(0)
        with page.expect_response("**/api/generation/stop") as stop:
            button(page, "Stop reply").click()
        assert stop.value.json()["stopping"]
    finally:
        backend.runtime.llm.reply.set()
    expect(button(page, "Retry")).to_be_enabled()
    expect(fences.locator(TOKEN)).to_have_count(0)
    copy(page, button(fences, "Copy code"), SQL)
    button(page, "Retry").click()
    expect(button(page, "Continue")).to_be_enabled()
    expect(fences.last.locator(TOKEN).first).to_be_attached()
    page.reload()
    expect(fences.last.locator(TOKEN).first).to_be_attached()
    copy(page, button(fences.last, "Copy code"), SQL)
    assert backend.runtime.llm.calls == 2
    print("PASS streaming, Stop, Retry with split closing delimiter and reload")


def run(browser, base, backend, model, plain):
    context = browser.new_context(viewport=DESKTOP, reduced_motion="reduce", color_scheme="light",
                                  service_workers="block")
    errors, requests = [], []

    def local_only(route):
        url = route.request.url
        if not url.startswith(base + "/"):
            errors.append("Unexpected external request " + url)
            return route.abort()
        if "/api/chats/" in url or url.endswith("/generate"):
            requests.append(url)
        route.continue_()

    context.route("**/*", local_only)
    page = context.new_page()
    page.set_default_timeout(10_000)
    page.add_init_script(PROBE)
    page.on("pageerror", lambda error: errors.append(error.stack or str(error)))
    try:
        assert page.goto(base + "/frontend/#" + plain).ok
        check_plain(page)
        check_replies(page)
        requests.clear()
        check_themes(page)
        assert not requests, requests
        check_comparison(page)
        check_settings(page)
        check_reflow(page)
        check_switch(page)
        check_failures(page)
        check_stream(page, backend, model)
        assert not errors, errors
    except Exception:
        print("Browser errors:", errors, flush=True)
        raise
    finally:
        context.close()


def main():
    with tempfile.TemporaryDirectory(prefix=".highlight-", dir=ROOT / "tests") as directory:
        backend, model = isolated_backend(Path(directory).resolve(), None)
        backend.Llama = CodeModel
        plain = seed(backend)
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, model, plain)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
