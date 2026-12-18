"""Targeted keyboard, contrast and reflow checks for the mounted live build.

Uses temporary FastAPI data and the built-in fake model. This samples rendered
states. It cannot verify screen reader speech or establish WCAG conformance.
"""
import os
from pathlib import Path
import tempfile

from check_live import button, expect, isolated_backend, load_model, serve, sync_playwright


def seed(backend, base):
    chat = backend.create_chat(backend.ChatCreate())["id"]
    backend.rename_chat(chat, backend.ChatUpdate(title="Long response with code and a table"))
    backend.append_event(chat, {"type": "user", "content": "Describe the route.", "request_id": "walk"})
    backend.append_event(chat, {
        "type": "assistant", "request_id": "walk", "message_id": "route", "status": "complete",
        "content": (
            "Follow the ridge to the next sign.\n\n" * 30
            + f"[Read the map]({base}/)\n\n"
            + '```python\nroute = "' + "direction " * 40 + '"\n```\n\n'
            + "| A | B | C | D | E | F | G | H |\n"
            + "|---|---|---|---|---|---|---|---|\n"
            + "| 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |"
        ),
    })
    return base + "/frontend/#" + chat


def focused(control):
    expect(control).to_be_focused()
    expect(control).to_be_in_viewport()
    expect(control).to_have_css("outline-style", "solid")
    assert control.evaluate("el => parseFloat(getComputedStyle(el).outlineWidth) >= 2")


def check_keys(page):
    key = page.keyboard.press
    draft = page.get_by_role("textbox", name="Message", exact=True)
    focused(draft)
    page.keyboard.type("/")
    key("ArrowDown")
    expect(page.locator(".slash .highlighted")).to_contain_text("/workspace")
    expect(page.locator('[role=status][aria-atomic=true]')).to_contain_text("Workspace")
    key("Escape")
    expect(page.locator(".slash")).to_be_hidden()
    expect(draft).to_have_value("/")
    key("Control+k")
    dialog = page.get_by_role("dialog", name="Commands")
    field = dialog.get_by_role("searchbox", name="Search commands and chats")
    focused(field)
    key("ArrowDown")
    focused(button(dialog, "Plan"))
    key("ArrowUp")
    focused(field)
    key("Shift+Tab")
    focused(button(dialog, "Close"))
    key("Shift+Tab")
    expect(dialog.locator("button:focus")).to_have_count(1)
    key("Escape")
    expect(dialog).to_be_hidden()
    focused(draft)
    expect(draft).to_have_value("/")
    key("Backspace")
    for name in ("Attach files", "Expand editor", "Add"):
        key("Tab")
        focused(button(page, name))
    key("Enter")
    expect(page.get_by_role("dialog", name="Add", exact=True)).to_be_visible()
    key("Escape")
    focused(button(page, "Add"))
    print("PASS keyboard suggestions, Commands navigation, dialog containment and focus return")


def check_transcript(page):
    conversation = page.get_by_role("region", name="Conversation")
    button(page, "Appearance settings").focus()
    page.keyboard.press("Tab")
    focused(button(page, "Skip to message"))
    page.keyboard.press("Enter")
    focused(page.get_by_role("textbox", name="Message", exact=True))
    button(page, "Appearance settings").focus()
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    focused(conversation)
    assert conversation.evaluate("el => el.scrollHeight > el.clientHeight")
    # On touch viewports scrollTop can reach zero one frame before the Home
    # animation finishes. Edge ignores End if the previous scroll is still active.
    conversation.evaluate("""el => {
        window.homeFinished = el.scrollTop === 0
        el.addEventListener('scrollend', () => { window.homeFinished = el.scrollTop === 0 }, {once: true})
    }""")
    page.keyboard.press("Home")
    page.wait_for_function("window.homeFinished && document.querySelector('.transcript').scrollTop === 0")
    page.keyboard.press("End")
    page.wait_for_function("document.querySelector('.transcript').scrollTop > 0")
    expect(conversation.locator('pre code [data-syntax="string"]')).to_be_attached()
    for name in ("Code", "Table"):
        region = conversation.get_by_role("region", name=name, exact=True)
        assert region.evaluate("el => el.tabIndex === 0 && el.scrollWidth > el.clientWidth"), name
        region.press("ArrowRight")
        focused(region)
        page.wait_for_function("document.activeElement.scrollLeft > 0")
    print("PASS conversation, code and table keyboard scrolling", page.viewport_size)


# Normalize computed sRGB and color-mix() values through the browser. Sample
# solid surfaces only and fail if a sample unexpectedly becomes translucent.
CONTRAST = """() => {
    const ctx = document.createElement('canvas').getContext('2d', {willReadFrequently:true})
    function luminance(color) {
        ctx.clearRect(0,0,1,1)
        ctx.fillStyle = color
        ctx.fillRect(0,0,1,1)
        const pixel = ctx.getImageData(0,0,1,1).data
        if (pixel[3] !== 255) throw Error('Expected opaque surface: ' + color)
        const [r,g,b] = Array.from(pixel, n => {
            const x = n/255
            return x <= .04045 ? x/12.92 : ((x+.055)/1.055)**2.4
        })
        return .2126*r + .7152*g + .0722*b
    }
    const style = (selector, pseudo) => getComputedStyle(document.querySelector(selector), pseudo)
    const samples = {}
    function sample(text, surface, property='color', pseudo) {
        const a = luminance(style(text, pseudo)[property])
        const b = luminance(style(surface).backgroundColor)
        samples[text+' '+property] = (Math.max(a,b)+.05)/(Math.min(a,b)+.05)
    }
    sample('.assistant .prose','.workspace')
    sample('.markdown a','.workspace')
    sample('.foot','.workspace')
    sample('.history h2','nav')
    sample('.language','.fence')
    sample('.draftEditor textarea','.composer','color','::placeholder')
    sample('.controls .model','.composer')
    sample('.controls .send','.controls .send')
    sample('.apply','.apply')
    sample('.composer','.workspace','borderTopColor')
    return samples
}"""


def check_contrast(page):
    draft = page.get_by_role("textbox", name="Message", exact=True)
    draft.fill("Draft")
    expect(button(page, "Send")).to_be_enabled()
    button(page, "Appearance settings").click()
    dialog = page.get_by_role("dialog", name="Appearance")
    for theme in ("Default", "ChatGPT", "Claude", "GitHub Copilot"):
        button(dialog, theme).click()
        for mode in ("Light", "Dark"):
            button(dialog, mode).click()
            expect(page.locator(".workspace")).to_have_attribute("data-mode", mode.lower())
            samples = page.evaluate(CONTRAST)
            edge = samples.pop(".composer borderTopColor")
            assert edge >= 3, (theme, mode, "composer edge", edge)
            assert min(samples.values()) >= 4.5, (theme, mode, samples)
            print(f"PASS {theme} {mode} minimum sampled contrast {min(samples.values()):.2f}, field edge {edge:.2f}")
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()


def check_reflow(page):
    assert page.evaluate("""() => {
        const selectors = ['html','.workspace','.bar','.transcript','.read','.composer','.controls']
        return selectors.every(selector => {
            const el = document.querySelector(selector)
            return el.scrollWidth <= el.clientWidth + 1
        })
    }"""), page.viewport_size
    for target in page.locator(".controls button").all():
        expect(target).to_be_in_viewport(ratio=1)
        box = target.bounding_box()
        assert box["width"] >= 44 and box["height"] >= 44, (target.get_attribute("aria-label"), box)


def check_mobile(page, backend):
    draft = page.get_by_role("textbox", name="Message", exact=True)
    expect(draft).not_to_be_focused()
    check_transcript(page)
    check_reflow(page)
    button(page, "Manage chat").press("Enter")
    dialog = page.get_by_role("dialog", name="Chat library")
    expect(button(dialog, "Pin chat")).to_be_visible()
    page.keyboard.press("Escape")
    focused(button(page, "Manage chat"))
    draft.fill("Another route")
    draft.press("Enter")
    try:
        expect(button(page, "Stop reply")).to_be_visible()
        expect(page.locator('[role=status]').filter(has_text="Response started")).to_be_attached()
        expect(page.locator(".bar .spin")).to_have_css("animation-name", "none")
        expect(button(page, "Stop reply")).to_have_css("transition-duration", "0s")
        for width, height in ((320, 640), (360, 740), (640, 360)):
            page.set_viewport_size({"width": width, "height": height})
            check_reflow(page)
    finally:
        backend.runtime.llm.reply.set()
    expect(button(page, "Continue")).to_be_enabled()
    expect(page.locator('[role=status]').filter(has_text="Response complete")).to_be_attached()
    page.set_viewport_size({"width": 320, "height": 640})
    page.emulate_media(forced_colors="active")
    expect(page.locator(".controls .usage i")).to_have_css("border-top-style", "solid")
    draft.press("Tab")
    focused(button(page, "Attach files"))
    page.keyboard.press("Shift+Tab")
    focused(draft)
    check_reflow(page)
    print("PASS touch reflow, reduced motion, response status and forced colors")


def run(browser, base, backend, model):
    url = seed(backend, base)
    errors = []

    def local_only(route):
        if route.request.url.startswith(base + "/"):
            return route.continue_()
        errors.append("Unexpected request " + route.request.url)
        route.abort()

    for mobile in (False, True):
        size = {"width": 320, "height": 640} if mobile else {"width": 1440, "height": 900}
        context = browser.new_context(viewport=size, is_mobile=mobile, has_touch=mobile,
                                      reduced_motion="reduce", service_workers="block")
        context.route("**/*", local_only)
        try:
            page = context.new_page()
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.set_default_timeout(10_000)
            assert page.goto(url).ok
            expect(page.locator(".markdown table")).to_be_visible()
            if mobile:
                check_mobile(page, backend)
            else:
                check_keys(page)
                check_transcript(page)
                load_model(page, model)
                check_contrast(page)
        finally:
            context.close()
        assert not errors, errors


def main():
    with tempfile.TemporaryDirectory(prefix="frontend-a11y-") as directory:
        backend, model = isolated_backend(Path(directory).resolve(), None)
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, model)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
