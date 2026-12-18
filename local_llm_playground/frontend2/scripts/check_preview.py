"""Offline UI checks. Run with the repository Python environment after pnpm build."""
from pathlib import Path
import os
import argparse

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT.parent / ".playwright-browsers"))
from playwright.sync_api import sync_playwright, expect

THEMES = [
    ("Default", "default"),
    ("ChatGPT", "chatgpt"),
    ("Claude", "claude"),
    ("GitHub Copilot", "github-copilot"),
]


def check(browser, width, height, screenshots):
    page = browser.new_page(viewport=dict(width=width, height=height), offline=True,
                            reduced_motion="reduce", has_touch=width < 500, color_scheme="light")
    failures = []
    page.on("pageerror", lambda error: failures.append(str(error)))
    page.on("request", lambda req: failures.append(req.url) if req.url.startswith(("http:", "https:")) else None)
    page.set_default_timeout(4500)
    entry = "index.html" if width == 1440 else "preview.html"
    page.goto((ROOT/entry).as_uri())
    expect(page).to_have_url((ROOT/"preview.html").as_uri())
    page.locator("main").wait_for()
    page.evaluate("document.fonts.ready")
    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def capture(screen):
        page.wait_for_timeout(100)
        assert not failures, failures
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.evaluate("""[...document.querySelectorAll('main,.transcript,.dock,.controls,.sheet,nav,.review')]
            .every(el => el.scrollWidth <= el.clientWidth+1)"""), (width,screen)
        if screenshots:
            page.screenshot(path=str(ROOT/f"test-results/{screen}-{width}.png"))

    def scenario(name):
        button("Demo").click()
        button(name).click()

    workspace = page.locator(".workspace")
    textbox = page.get_by_role("textbox", name="Message")
    expect(workspace).to_have_attribute("data-theme", "default")
    capture("chat")
    textbox.focus()
    page.keyboard.press("Control+k")
    page.get_by_role("textbox", name="Search by chat title").fill("streaming")
    results = page.get_by_role("dialog")
    expect(results.get_by_role("button", name="Streaming parser plan")).to_be_visible()
    expect(results.get_by_role("button", name="Alpine color palette")).to_have_count(0)
    page.keyboard.press("Escape")
    expect(textbox).to_be_focused()
    textbox.fill("Keep this draft")
    scenario("Coding · Read-only plan")
    expect(page.get_by_text("Read only", exact=True)).to_be_visible()
    capture("coding")
    button("Review sample change").click()
    capture("review")
    button("Add line note").click()
    page.get_by_placeholder("What should change?").fill("Test the empty stream.")
    button("Add to draft").click()
    button("Approve once").click()
    expect(button("Undo edit")).to_be_visible()
    button("Undo edit").click()
    button("Close review").click()
    expect(textbox).to_have_value("src/parser.py:41 — `yield tail`\nTest the empty stream.")
    scenario("Review · Proposed change")
    button("Decline").click()
    expect(page.get_by_text("Declined. The file is unchanged.")).to_be_visible()
    button("Close review").click()
    scenario("Chat · Paused queue")
    expect(textbox).to_have_value("Keep this draft")
    scenario("Settings · Appearance")
    expect(button("Default")).to_have_attribute("aria-pressed", "true")
    button("Claude").click()
    expect(workspace).to_have_attribute("data-theme", "claude")
    button("Dark").click()
    button("Reading").click()
    capture("settings")
    button("Cancel").click()
    expect(workspace).to_have_attribute("data-theme", "default")
    expect(workspace).to_have_attribute("data-mode", "light")
    expect(textbox).to_have_value("Keep this draft")
    scenario("Settings · Appearance")
    button("Dark").click()
    button("Apply").click()
    capture("dark")
    button("Resume queue").click()
    textbox.press("Enter")
    expect(page.locator(".queued")).to_contain_text("Keep this draft")
    button("Stop reply").click()
    expect(button("Resume queue")).to_be_visible()
    page.reload()
    expect(page.locator(".workspace")).to_have_attribute("data-mode","dark")
    for case, label in [("Coding · Read-only plan","dark-code"), ("Review · Proposed change","dark-review"),
                        ("Settings · Appearance","light-settings")]:
        scenario(case)
        if label == "light-settings":
            button("Light").click()
        capture(label)
        if label == "dark-review":
            button("Close review").click()
    button("Apply").click()
    if width == 1440:
        for case,label in [("Empty conversation","empty"),("Failed response","error"),
                           ("Long conversation · 500 turns","long"),("Model loading","loading")]:
            scenario(case)
            capture(label)
        button("Cancel load").click()
        scenario("Streaming reply")
        expect(button("Stop reply")).to_be_visible()
        button("Stop reply").click()
        expect(button("Retry")).to_be_visible()
    if width in (1440, 360):
        # Advance the fixture clock through toast dismissal and streaming
        # without slowing down the whole suite or depending on machine speed.
        page.clock.install()
        page.reload()
        textbox.fill("Try a softer shade of green.")
        for name, theme in THEMES:
            for mode in ("Light", "Dark"):
                scenario("Settings · Appearance")
                button(name).click()
                expect(button(name)).to_have_attribute("aria-pressed", "true")
                button(mode).click()
                expect(workspace).to_have_attribute("data-mode", mode.lower())
                expect(workspace).to_have_attribute("data-theme", theme)
                button("Apply").click()
                expect(textbox).to_have_value("Try a softer shade of green.")
                expect(page.locator(".queued")).to_contain_text("Turn this palette into CSS variables.")
                page.clock.fast_forward(3000)
                capture(f"{theme}-{mode.lower()}")
        page.reload()
        expect(workspace).to_have_attribute("data-theme", "github-copilot")
        expect(workspace).to_have_attribute("data-mode", "dark")
        button("Resume queue").click()
        page.clock.run_for(400)
        expect(page.locator(".transcript pre")).to_contain_text(":root")
        scenario("Settings · Appearance")
        button("ChatGPT").click()
        button("Apply").click()
        page.clock.run_for(5000)
        expect(workspace).to_have_attribute("data-theme", "chatgpt")
        expect(page.locator(".transcript pre")).to_contain_text("--apricot: #E99770;")
        expect(button("Stop reply")).to_have_count(0)
        # Existing prototype settings survive the upgrade to named themes.
        page.evaluate("""localStorage.setItem('playground.frontend2.prototype.v1',
            JSON.stringify({mode:'system',preset:'Fieldwork',accent:1,fontSize:18}))""")
        page.reload()
        button("Appearance settings").click()
        expect(button("Default")).to_have_attribute("aria-pressed","true")
        expect(button("Balanced")).to_have_attribute("aria-pressed","true")
        expect(button("Ocean")).to_have_attribute("aria-pressed","true")
        button("Claude").click()
        button("Iris").click()
        button("Apply").click()
        page.reload()
        button("Appearance settings").click()
        expect(button("Iris")).to_have_attribute("aria-pressed","true")
        button("Default").click()
        expect(button("Ocean")).to_have_attribute("aria-pressed","true")
        button("Reset").click()
        expect(button("Pine")).to_have_attribute("aria-pressed","true")
        page.keyboard.press("Escape")
        expect(workspace).to_have_attribute("data-theme","claude")
        page.emulate_media(color_scheme="dark")
        expect(workspace).to_have_attribute("data-mode","dark")
    assert not failures, failures
    page.close()
    print(f"PASS offline demo at {width} x {height}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", action="store_true")
    args = parser.parse_args()
    if args.screenshots:
        (ROOT/"test-results").mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, timeout=12000)
        for size in [(360,800),(1440,900),(820,860),(320,640)]:
            check(browser,*size,args.screenshots)
        browser.close()
