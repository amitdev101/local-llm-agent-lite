"""Verify turn paging, jump targets and draft recovery using the benchmark conversation."""
import os
from pathlib import Path
import tempfile

from check_live import ROOT, button, expect, isolated_backend, open_models, serve, sync_playwright
from check_performance import seed, title, SEED, TURN_COUNT


def check_late_responses(page):
    # Delay the first JSON result for each path, after the real server responds.
    # This lets a later request win without sleeping or blocking the server.
    page.evaluate("""() => {
        const original = Response.prototype.json
        window.holds = {}
        for (const path of ['/api/chats/beef-02', '/api/model-downloads']) {
            holds[path] = {calls:0}
        }
        Response.prototype.json = async function(...args) {
            const state = holds[new URL(this.url).pathname]
            const delay = state && ++state.calls === 1
            const result = await original.apply(this, args)
            if (delay) {
                if (result.title) result.title = 'Obsolete chat title'
                await new Promise(resolve => state.release = resolve)
                state.delivered = true
            }
            return result
        }
    }""")
    button(page, title(2)).click()
    page.wait_for_function("!!holds['/api/chats/beef-02'].release")
    button(page, title(1)).click()
    expect(page.locator(".transcript")).to_contain_text(f"{SEED}-1-24")
    button(page, title(2)).click()
    expect(page.locator(".transcript")).to_contain_text(f"{SEED}-2-24")
    draft = page.get_by_role("textbox", name="Message", exact=True)
    draft.fill("Newest visit")
    page.evaluate("holds['/api/chats/beef-02'].release()")
    page.wait_for_function("holds['/api/chats/beef-02'].delivered")
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => done(true)))")
    expect(page.locator("main h1")).to_have_text(title(2))
    expect(draft).to_have_value("Newest visit")

    button(open_models(page), "Get models").click()
    page.wait_for_function("!!holds['/api/model-downloads'].release")
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_be_hidden()
    page.evaluate("holds['/api/model-downloads'].release()")
    page.wait_for_function("holds['/api/model-downloads'].delivered")
    # Download polls normally recur every five seconds. A disposed sheet must
    # not schedule one when its pending response arrives.
    page.clock.fast_forward(6500)
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => done(true)))")
    assert page.evaluate("holds['/api/model-downloads'].calls") == 1
    expect(draft).to_have_value("Newest visit")
    print("PASS late chat data cannot overwrite a new visit and closing Get models stops polling")


def run(browser, url):
    context = browser.new_context(viewport={"width": 1280, "height": 840}, service_workers="block")
    page = context.new_page()
    page.clock.install()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url + "/frontend2/#beef-00")
    turns = page.locator(".read [data-message-id]")
    earlier = page.get_by_role("button", name="Show earlier messages")
    newer = page.get_by_role("button", name="Show newer messages")
    transcript = page.locator(".transcript")
    draft = page.get_by_role("textbox", name="Message", exact=True)
    expect(turns).to_have_count(40)
    expect(turns.last).to_contain_text(f"{SEED}-0-{TURN_COUNT-1}")
    expect(earlier).to_contain_text("960")
    expect(turns.last).to_be_in_viewport()
    draft.fill("Keep that thought")
    transcript.evaluate("el => el.scrollTop=0")
    marker = turns.first.get_attribute("data-message-id")
    before = turns.first.bounding_box()["y"]
    earlier.click()
    expect(turns).to_have_count(80)
    after = page.locator(f'[data-message-id="{marker}"]').bounding_box()["y"]
    assert abs(after-before) < 3, (before,after)
    scroll = transcript.evaluate("el=>el.scrollTop")
    button(page, title(1)).click()
    expect(turns.last).to_contain_text(f"{SEED}-1-24")
    button(page, title(0)).click()
    expect(turns).to_have_count(80)
    expect(draft).to_have_value("Keep that thought")
    page.wait_for_function("y=>Math.abs(document.querySelector('.transcript').scrollTop-y)<3", arg=scroll)
    print("PASS recent turns, stable scroll on prepend and draft with reading position after switching")

    button(page, "Search chats").click()
    dialog = page.get_by_role("dialog")
    key = f"{SEED}-0-127"
    dialog.get_by_role("searchbox").fill(key)
    dialog.locator("mark").first.click()
    expect(page.locator("[data-message-id].located")).to_be_in_viewport()
    expect(page.locator("[data-message-id].located")).to_be_focused()
    expect(page.locator("[data-message-id].located")).to_contain_text(key)
    expect(turns).to_have_count(40)
    target = page.locator("[data-message-id].located").element_handle()
    button(page, "Appearance settings").click()
    button(dialog, "Claude").click()
    button(dialog, "Apply").click()
    expect(page.locator(".workspace")).to_have_attribute("data-theme", "claude")
    assert target.evaluate("el=>el.isConnected && el.getBoundingClientRect().bottom > 0")
    expect(draft).to_have_value("Keep that thought")
    draft.press("End")
    draft.press_sequentially(" while reading")
    expect(draft).to_have_value("Keep that thought while reading")
    print("PASS theme change and draft edits preserve the active history range")
    newer.click()
    expect(turns).to_have_count(80)
    button(page, "Jump to latest").click()
    expect(turns.last).to_contain_text(f"{SEED}-0-{TURN_COUNT-1}")
    expect(turns.last).to_be_in_viewport()
    expect(turns).to_have_count(40)
    button(page, "Manage chat").click()
    with page.expect_download() as download:
        button(dialog, "Export Markdown").click()
    markdown = download.value.path().read_text(encoding="utf-8")
    assert markdown.count("## Assistant\n") == TURN_COUNT and key in markdown
    print("PASS search outside the visible range, loading newer turns, latest and full Markdown export")
    button(dialog, "Close chat library").click()
    check_late_responses(page)
    assert not errors, errors
    context.close()


def main():
    with tempfile.TemporaryDirectory(prefix=".history-", dir=ROOT / "tests") as directory:
        backend, _ = isolated_backend(Path(directory).resolve(), None)
        seed(backend)
        with serve(backend) as base, sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge" if os.name=="nt" else None, headless=True)
            try:
                run(browser, base)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
