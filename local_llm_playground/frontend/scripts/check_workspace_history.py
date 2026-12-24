"""Exercise the built workspace picker against disposable local projects."""
import argparse
import os
from pathlib import Path
import tempfile

from check_live import ROOT, button, expect, isolated_backend, load_model, serve, sync_playwright


def exercise(page, base, project, model, screenshots):
    def capture(name):
        if screenshots:
            output = ROOT / "frontend/test-results"
            output.mkdir(exist_ok=True)
            page.screenshot(path=output / f"workspace-{name}.png")

    page.set_default_timeout(8500)
    assert page.goto(base + "/frontend/").ok
    load_model(page, model)
    dialog = page.get_by_role("dialog")
    field = dialog.get_by_role("textbox", name="Workspace folder")
    recent = dialog.get_by_role("group", name="Recent workspaces")
    use = button(dialog, "Use workspace")
    default = project / "workspaceLLM"
    first, second = project / "Paper plane", project / "Test project"
    first.mkdir()
    second.mkdir()

    def open_picker():
        button(page, "Add").click()
        button(page, "Workspace").click()
        expect(field).to_be_visible()

    def select(path):
        field.fill(str(path))
        button(dialog, "Check folder").click()
        expect(field).to_have_value(str(path))
        expect(use).to_be_enabled()
        use.click()
        expect(dialog).to_be_hidden()

    url = base + "/api/workspace-tools/preferred"
    assert page.request.post(url, data={}, headers={"Origin": "https://example.org"}).status == 403
    assert not default.exists()
    open_picker()
    expect(field).to_have_value(str(default))
    assert default.is_dir()
    expect(dialog.get_by_role("radio", name="Read only")).to_be_checked()
    assert not button(page, "Workspace access").is_visible()
    use.click()
    marker = default / "keep.txt"
    marker.write_text("preserve me", encoding="utf-8")
    button(page, "Workspace access").click()
    select(first)
    button(page, "Workspace access").click()
    select(second)
    button(page, "Workspace access").click()
    dialog.get_by_role("radio", name="Ask before changes").check()
    use.click()
    print("PASS first use selects workspaceLLM and confirmed folders are remembered")

    page.reload()
    expect(button(page, "Workspace access")).to_be_hidden()
    open_picker()
    expect(field).to_have_value(str(second))
    expect(dialog.get_by_role("radio", name="Read only")).to_be_checked()
    field.click()
    choices = recent.locator("button[title]")
    expect(choices).to_have_count(3)
    for i, path in enumerate((second, first, default)):
        expect(choices.nth(i)).to_have_attribute("title", str(path))
    capture("history")
    field.press("ArrowDown")
    expect(choices.first).to_be_focused()
    page.keyboard.press("Escape")
    expect(recent).to_be_hidden()
    expect(field).to_be_focused()
    page.set_viewport_size({"width": 320, "height": 740})
    button(page, "Recent workspaces").click()
    expect(recent).to_be_visible()
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    capture("history-mobile")
    choices.nth(1).click()
    expect(field).to_have_value(str(first))
    use.click()
    page.reload()
    open_picker()
    expect(field).to_have_value(str(first))
    expect(use).to_be_enabled()
    print("PASS paths are deduplicated, ordered and preselected without restoring permissions")

    page.reload()
    first.rmdir()
    open_picker()
    expect(field).to_have_value(str(default))
    expect(dialog.get_by_text("That folder is unavailable.", exact=False)).to_be_visible()
    assert not first.exists() and marker.read_text(encoding="utf-8") == "preserve me"
    use.click()
    expect(button(page, "Workspace access")).to_have_attribute("title", str(default))
    print("PASS missing selection reuses workspaceLLM and preserves existing contents")

    page.reload()
    pending = []
    page.evaluate("localStorage.removeItem('playground.frontend2.live.v1.recentWorkspaces')")
    page.route("**/api/workspace-tools/preferred", lambda route: pending.append(route))
    with page.expect_request("**/api/workspace-tools/preferred"):
        open_picker()
    field.focus()
    with page.expect_response("**/api/workspace-tools/preferred"):
        pending.pop().continue_()
    expect(field).to_have_value(str(default))
    expect(use).to_be_enabled()
    page.keyboard.insert_text(str(second))
    expect(field).to_have_value(str(second))
    print("PASS a paste replaces the default even when it arrives just after focus")
    page.reload()
    with page.expect_request("**/api/workspace-tools/preferred"):
        open_picker()
    field.fill(str(second))
    assert len(pending) == 1
    with page.expect_response("**/api/workspace-tools/preferred"):
        pending[0].continue_()
    expect(button(dialog, "Check folder")).to_be_enabled()
    expect(field).to_have_value(str(second))
    select(second)
    print("PASS late default lookup cannot replace a manually entered folder")

    page.unroute("**/api/workspace-tools/preferred")
    button(page, "Workspace access").click()
    expect(use).to_be_enabled()
    button(dialog, "Recent workspaces").click()
    button(dialog, "Clear workspace history").click()
    expect(button(dialog, "Recent workspaces")).to_be_hidden()
    page.reload()
    open_picker()
    expect(field).to_have_value(str(default))
    assert second.is_dir()
    print("PASS clearing history forgets saved paths and leaves the folders intact")

    page.reload()
    default.rename(project / "Original workspace")
    default.write_text("existing file", encoding="utf-8")
    open_picker()
    expect(dialog.get_by_role("alert")).to_contain_text("Cannot open workspaceLLM")
    expect(use).to_be_hidden()
    assert default.read_text(encoding="utf-8") == "existing file"
    select(second)
    print("PASS a file in place of workspaceLLM is preserved and manual selection still works")

    page.reload()
    default.rename(project / "Original file")
    second.rmdir()
    open_picker()
    expect(field).to_have_value(str(default))
    expect(use).to_be_enabled()
    assert default.is_dir() and not second.exists()
    print("PASS missing last and default folders recreate only workspaceLLM")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT / "tests", prefix=".workspace-history-") as tmp:
        project = Path(tmp).resolve()
        backend, model = isolated_backend(project, None)
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                exercise(browser.new_page(viewport={"width": 1280, "height": 850}), base, project, model, args.screenshots)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
