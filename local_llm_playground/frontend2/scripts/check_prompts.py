"""Check browser-local templates, profiles and interrupted prompt sets in a disposable playground."""
import argparse
import os
from pathlib import Path
import tempfile

from check_live import ROOT, SEARCH, button, expect, isolated_backend, load_model, serve, sync_playwright


def library(page, tab="Prompts"):
    button(page, "Add").click()
    button(page.get_by_role("dialog"), "Prompt library").click()
    dialog = page.locator(".sheet.library")
    expect(dialog).to_be_visible()
    if tab != "Prompts":
        button(dialog, tab).click()
    return dialog


def textbox(scope, name):
    return scope.get_by_role("textbox", name=name, exact=True)


def templates(page):
    draft = textbox(page, "Message")
    template = "Explain {{topic}}. Give an example of {{ topic }}."
    draft.fill(template)
    dialog = library(page)
    button(dialog, "New prompt").click()
    expect(textbox(dialog, "Prompt text")).to_have_value(template)
    textbox(dialog, "Name").fill("Explain twice")
    button(dialog, "Save prompt").click()
    expect(button(dialog, "Replace draft")).to_be_disabled()
    textbox(dialog, "topic").fill("R&D $&")
    button(dialog, "Replace draft").click()
    expect(draft).to_have_value("Explain R&D $&. Give an example of R&D $&.")
    page.reload()
    expect(draft).to_have_value("Explain R&D $&. Give an example of R&D $&.")
    dialog = library(page)
    button(dialog, "Explain twice").click()
    expect(textbox(dialog, "topic")).to_have_value("")
    textbox(dialog, "topic").fill("memory")
    button(dialog, "Add to draft").click()
    expected = "Explain R&D $&. Give an example of R&D $&.\n\nExplain memory. Give an example of memory."
    expect(draft).to_have_value(expected)
    dialog = library(page)
    button(dialog, "Explain twice").click()
    button(dialog, "Delete").click()
    button(dialog, "Delete prompt").click()
    expect(button(dialog, "Explain twice")).to_have_count(0)
    button(dialog, "Close").click()
    print("PASS template shared fields, literal substitutions, replace, append, reload and delete")
    return expected


def profile(page):
    dialog = library(page, "Profiles")
    button(dialog, "Save current profile").click()
    textbox(dialog, "Name").fill("Tutor")
    textbox(dialog, "System instructions").fill("Use short sentences.")
    dialog.get_by_role("spinbutton", name="Temperature").fill("0.47")
    dialog.get_by_role("spinbutton", name="Seed").fill("752")
    button(dialog, "Save profile").click()
    expect(button(dialog, "Tutor")).to_be_visible()
    button(dialog, "Close").click()
    page.reload()
    dialog = library(page, "Profiles")
    button(dialog, "Tutor").click()
    button(dialog, "Apply profile").click()
    button(page, "Tune response").click()
    dialog = page.get_by_role("dialog")
    expect(textbox(dialog, "System instructions")).to_have_value("Use short sentences.")
    expect(dialog.get_by_role("spinbutton", name="Temperature")).to_have_value("0.47")
    button(dialog, "Cancel").click()
    print("PASS custom profile persists and applies to the selected chat")


def prompt_set(page, screenshots):
    dialog = library(page, "Prompt sets")
    button(dialog, "New set").click()
    textbox(dialog, "Name").fill("Three lessons")
    textbox(dialog, "Prompt 1").fill("Explain {{topic}}")
    button(dialog, "Add prompt").click()
    textbox(dialog, "Prompt 2").fill("Quiz me on {{topic}}")
    button(dialog, "Add prompt").click()
    textbox(dialog, "Prompt 3").fill("Give a {{topic}} example for {{audience}}")
    button(dialog, "Move prompt 3 up").click()
    button(dialog, "Save prompt set").click()
    run = button(dialog, "Run in new chat")
    expect(run).to_be_disabled()
    textbox(dialog, "topic").fill("maps")
    expect(run).to_be_disabled()
    textbox(dialog, "audience").fill("students")
    expected = ["Explain maps", "Give a maps example for students", "Quiz me on maps"]
    for message in expected:
        expect(dialog).to_contain_text(message)
    expect(run).to_be_enabled()
    for name, width, height in [("desktop", 1440, 950), ("phone", 390, 844)]:
        page.set_viewport_size({"width": width, "height": height})
        expect(dialog).to_be_in_viewport()
        assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), name
        if screenshots:
            page.screenshot(path=ROOT / f"frontend2/test-results/prompts-{name}.png")
    page.set_viewport_size({"width": 1440, "height": 950})
    run.click()
    return expected


def interrupt(page, backend, model, requests, expected):
    transcript = page.locator(".transcript")
    queue = page.locator(".queued span")
    expect(transcript).to_contain_text("Reply 1")
    expect(queue).to_have_text(expected[1:])
    with page.expect_response("**/api/generation/stop") as stopping:
        button(page, "Stop reply").click()
    assert stopping.value.json()["stopping"]
    backend.runtime.llm.reply.set()
    resume = button(page, "Resume queue")
    expect(resume).to_be_enabled()
    page.reload()
    expect(resume).to_be_enabled()
    expect(queue).to_have_text(expected[1:])
    assert len(requests) == 1
    # Changing current response settings cannot change queued work.
    dialog = library(page, "Profiles")
    button(dialog, "Writing").click()
    button(dialog, "Apply profile").click()
    expect(queue).to_have_text(expected[1:])
    assert len(requests) == 1
    resume.click()
    expect(transcript).to_contain_text("Reply 3 finished")
    expect(button(page, "Continue")).to_be_enabled()
    expect(queue).to_have_count(0)
    assert [req["message"] for req in requests] == expected, requests
    assert len({req["request_id"] for req in requests}) == 3
    for req in requests:
        assert req["expected_model_path"] == str(model)
        assert req["system_prompt"] == "Use short sentences."
        assert req["temperature"] == 0.47 and req["seed"] == 752
        assert not req.get("tool_access") and not req.get("web_query")
    backend.search_web.assert_not_called()
    print("PASS Stop and reload leave the set paused. Resume preserves order, model and original settings.")


def run(browser, base, backend, model, screenshots):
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
    source = button(page.get_by_role("navigation", name="Chat history"), SEARCH)
    source.click()
    expect(page.locator(".transcript")).to_contain_text("Earlier partial answer")
    draft = templates(page)
    profile(page)
    assert not requests
    messages = prompt_set(page, screenshots)
    interrupt(page, backend, model, requests, messages)
    source.click()
    expect(textbox(page, "Message")).to_have_value(draft)
    dialog = library(page, "Prompt sets")
    button(dialog, "Three lessons").click()
    expect(textbox(dialog, "topic")).to_have_value("")
    assert not errors, errors
    print("PASS original draft preserved and reusable set saved without field values")
    context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", action="store_true", help="save layout captures under test-results/")
    args = parser.parse_args()
    if not (ROOT / "frontend2/dist/index.html").is_file():
        parser.error("Build frontend2 with pnpm run build first")
    with tempfile.TemporaryDirectory(prefix=".prompts-", dir=ROOT / "tests") as directory:
        backend, model = isolated_backend(Path(directory).resolve(), None)
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, model, args.screenshots)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
