"""Check the mounted chat library against disposable history without loading a model."""
import json
import os
from pathlib import Path
import tempfile

from check_live import ROOT, SEARCH, button, expect, isolated_backend, serve, sync_playwright


TITLE = "Map notes"
RENAMED = "Field notes"
ANSWER = "Blue [A+B] route"
SECRET = "Private scratch work"
DRAFT = "Unsent route changes"
PREFIX = "playground.frontend2.live.v1."
DESKTOP = {"width": 1440, "height": 950}


def seed(backend):
    chat = backend.create_chat(backend.ChatCreate())["id"]
    backend.rename_chat(chat, backend.ChatUpdate(title=TITLE))
    for i, content in enumerate((f"<think>{SECRET}</think>{ANSWER}", "More directions.\n\n" * 60), 1):
        backend.append_event(chat, {
            "type": "user", "content": f"Map question {i}", "request_id": f"q{i}",
        })
        backend.append_event(chat, {
            "type": "assistant", "request_id": f"q{i}", "message_id": f"map-{i}", "status": "complete",
            "content": content, "time": f"2025-04-0{i}T08:30:00",
            "metrics": {"model": "Orbit.gguf" if i == 1 else "Other.gguf",
                        "prompt_tokens": 10 * i, "completion_tokens": 2 * i},
        })
    branch = backend.branch_chat(chat, backend.BranchRequest(message_id="map-1"))
    return chat, branch["id"]


def library(page, entry="Chat library"):
    button(page, entry).click()
    dialog = page.get_by_role("dialog")
    expect(button(dialog, "Close chat library")).to_be_visible()
    return dialog


def check_phone(page, dialog):
    page.set_viewport_size({"width": 320, "height": 650})
    expect(dialog).to_be_in_viewport()
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), dialog.inner_text()
    page.set_viewport_size(DESKTOP)


def check_search(page, chat):
    dialog = library(page, "Search chats")
    search = dialog.get_by_role("searchbox", name="Search titles and messages")
    search.fill(SEARCH)
    expect(dialog.locator("mark")).to_have_text(SEARCH)
    search.fill("[a+b]")
    expect(dialog.locator("mark")).to_have_text("[A+B]")
    button(dialog, "Filters").click()
    dialog.get_by_label("Updated from").fill("2025-04-03")
    expect(dialog.get_by_text("No matching conversations.")).to_be_visible()
    dialog.get_by_label("Updated through").fill("2025-04-02")
    expect(dialog.get_by_role("alert")).to_contain_text("end date")
    dialog.get_by_label("Updated from").fill("2025-04-02")
    expect(dialog.locator("mark")).to_have_text("[A+B]")
    model = dialog.get_by_label("Model name")
    model.fill("missing")
    expect(dialog.get_by_text("No matching conversations.")).to_be_visible()
    model.fill("ORBIT")
    expect(dialog.locator("mark")).to_have_text("[A+B]")
    check_phone(page, dialog)
    dialog.locator("mark").click()
    expect(page.locator('[data-message-id="map-1"].located')).to_be_in_viewport()
    assert page.url.endswith("#" + chat)
    print("PASS title and literal message search, highlights, inclusive dates, past models and message jump")


def check_bookmarks(page, backend):
    answer = page.locator('[data-message-id="map-1"]')
    for action in ("Bookmark", "Remove bookmark", "Bookmark"):
        button(answer, "Answer actions").click()
        button(page.get_by_role("dialog"), action).click()
        expect(answer.get_by_text("Bookmarked", exact=True)).to_have_count(int(action == "Bookmark"))
    button(page, "New chat").click()
    dialog = library(page)
    expect(dialog).to_contain_text(ANSWER)
    expect(dialog).not_to_contain_text(SECRET)
    dialog.get_by_text(ANSWER, exact=True).click()
    expect(page.locator('[data-message-id="map-1"].located')).to_be_in_viewport()
    dialog = library(page)
    button(dialog, "Remove bookmark").click()
    expect(dialog).to_contain_text("Bookmark a completed answer")
    assert not backend.list_bookmarks()
    button(dialog, "Close chat library").click()
    button(answer, "Answer actions").click()
    button(page.get_by_role("dialog"), "Bookmark").click()
    expect(answer.get_by_text("Bookmarked", exact=True)).to_be_visible()
    print("PASS answer and library bookmark actions, private reasoning excluded from saved snippets")


def check_management(page, chat, branch):
    button(page, "Pin chat").click()
    expect(button(page, "Unpin chat")).to_be_visible()
    dialog = library(page, "Manage chat")
    dialog.get_by_label("Chat title").fill(RENAMED)
    button(dialog, "Rename").click()
    expect(dialog).to_contain_text("Chat renamed.")
    with page.expect_download() as download:
        button(dialog, "Export Markdown").click()
    markdown = download.value.path().read_text(encoding="utf-8")
    assert markdown.startswith("# " + RENAMED) and ANSWER in markdown and SECRET not in markdown
    dialog.get_by_text(TITLE + " · Alternative", exact=True).click()
    expect(page.locator(".transcript")).to_contain_text("Map question 1")
    assert page.url.endswith("#" + branch)
    dialog = library(page, "Manage chat")
    dialog.get_by_text("Source response", exact=True).click()
    expect(page.locator('[data-message-id="map-1"].located')).to_be_in_viewport()
    assert page.url.endswith("#" + chat)
    dialog = library(page)
    button(dialog, "Usage").click()
    chats = dialog.get_by_role("table", name="Tokens by chat")
    expect(chats.get_by_role("cell")).to_have_text(["30", "6", "36"])
    button(chats, RENAMED).click()
    attempts = dialog.get_by_role("table", name="Tokens by response")
    expect(attempts.get_by_role("cell")).to_have_text(["20", "4", "24", "10", "2", "12"])
    check_phone(page, dialog)
    button(dialog, "All chats").click()
    button(dialog, "This chat").click()
    expect(attempts).to_be_visible()
    button(dialog, "Close chat library").click()
    print("PASS pin, rename, Markdown, branch round trip, usage totals and response breakdown")


def download_backup(page, dialog):
    with page.expect_download() as download:
        button(dialog, "Download backup").click()
    return json.loads(download.value.path().read_bytes())


def check_download(page, chat):
    page.get_by_label("Message", exact=True).fill(DRAFT)
    prompt = {"id": "map", "name": "Route", "content": "Browser-only template"}
    page.evaluate("([key, value]) => localStorage.setItem(key, JSON.stringify(value))",
                  [PREFIX + "library", {"prompts": [prompt], "profiles": [], "sets": []}])
    dialog = library(page)
    button(dialog, "Backups").click()
    check_phone(page, dialog)
    plain = download_backup(page, dialog)
    assert "drafts" not in plain and "usage" not in plain and plain["library"]["prompts"] == [prompt]
    dialog.get_by_label("Include unsent draft text").check()
    dialog.get_by_label("Include token usage").check()
    data = download_backup(page, dialog)
    assert data["drafts"] == [{"chat_id": chat, "text": DRAFT, "planning": False}]
    assert len(data["usage"]) == 2 and len(data["chats"]) == 3
    button(dialog, "Close chat library").click()
    print("PASS default backup excludes usage and drafts, optional data round-trips in JSON")
    return data


def check_folders(page, backend, chat):
    dialog = library(page, "Manage chat")
    button(dialog, "Archive chat").click()
    button(dialog, "Undo").click()
    expect(dialog).to_contain_text("Restored · " + RENAMED)
    dialog.get_by_text(RENAMED, exact=True).click()
    expect(page.get_by_label("Message", exact=True)).to_have_value(DRAFT)
    dialog = library(page, "Manage chat")
    button(dialog, "Archive chat").click()
    button(dialog, "Bookmarks").click()
    expect(dialog.get_by_role("button").filter(has_text=ANSWER)).to_be_disabled()
    button(dialog, "Archived").click()
    dialog.get_by_role("searchbox").fill("Blue")
    expect(dialog.locator("mark")).to_have_text("Blue")
    button(dialog, "Move to Trash").click()
    button(dialog, "Trash").click()
    button(dialog, "Delete").click()
    button(dialog, "Cancel").click()
    assert backend.chat_view(chat)["visibility"] == "trashed"
    button(dialog, "Delete").click()
    expect(button(dialog, "Delete permanently")).to_be_visible()
    # Simulate a concurrent restore while the user reads the confirmation.
    backend.set_chat_visibility(chat, backend.ChatVisibility(visibility="active"))
    button(dialog, "Delete permanently").click()
    expect(dialog.get_by_role("alert")).to_contain_text("Chat changed")
    assert backend.chat_view(chat)["visibility"] == "active"
    button(dialog, "Search").click()
    dialog.get_by_text(RENAMED, exact=True).click()
    dialog = library(page, "Manage chat")
    button(dialog, "Move to Trash").click()
    button(dialog, "Trash").click()
    button(dialog, "Delete").click()
    button(dialog, "Delete permanently").click()
    expect(dialog).to_contain_text("Trash is empty.")
    assert not backend.chat_path(chat).exists()
    assert backend.token_usage()["totals"]["responses"] == 2
    assert page.evaluate("key => localStorage.getItem(key)", PREFIX + "draft." + chat) is None
    print("PASS archive, undo, folder search, cancellation, stale confirmation and permanent deletion")
    return dialog


def check_restore(page, dialog, data, chat):
    button(dialog, "Backups").click()
    chooser = dialog.get_by_label("Choose backup")
    restore = button(dialog, "Restore backup")
    chooser.set_input_files({"name": "invalid.json", "mimeType": "application/json", "buffer": b"{"})
    expect(dialog.get_by_role("alert")).to_contain_text("Invalid backup JSON")
    expect(restore).to_have_count(0)
    data["frontend2Appearance"]["theme"] = "claude"
    data["library"]["prompts"][0]["content"] = "Do not overwrite"
    data["library"]["prompts"].append({"id": "second", "name": "New route", "content": "Take a bus"})
    file = {"name": "restore.json", "mimeType": "application/json", "buffer": json.dumps(data).encode()}
    chooser.set_input_files(file)
    expect(dialog).to_contain_text("3 chats · 2 library items")
    with page.expect_response("**/api/chat-backup/restore") as first:
        restore.click()
    assert first.value.request.post_data_json == {"version": 1, "chats": data["chats"]}
    expect(dialog).to_contain_text("Chats restored 1 · Already present 2")
    expect(dialog).to_contain_text("Library items added 1 · Matching names or IDs skipped 1")
    assert page.evaluate("key => localStorage.getItem(key)", PREFIX + "draft." + chat) is None
    expect(page.locator(".workspace")).not_to_have_attribute("data-theme", "claude")
    prompts = page.evaluate("key => JSON.parse(localStorage.getItem(key)).prompts", PREFIX + "library")
    assert [p["content"] for p in prompts] == ["Browser-only template", "Take a bus"]
    chooser.set_input_files(file)
    dialog.get_by_label("Restore draft text").check()
    dialog.get_by_label("Restore usage").check()
    dialog.get_by_label("Replace appearance").check()
    with page.expect_response("**/api/chat-backup/restore") as second:
        restore.click()
    assert second.value.request.post_data_json == {"version": 1, "chats": data["chats"], "usage": data["usage"]}
    expect(dialog).to_contain_text("Usage added 0 · Skipped 2")
    expect(dialog).to_contain_text("Drafts added 1")
    button(dialog, "Close chat library").click()
    page.reload()
    expect(page.locator(".workspace")).to_have_attribute("data-theme", "claude")
    button(page.get_by_role("navigation", name="Chat history"), RENAMED).click()
    expect(page.get_by_label("Message", exact=True)).to_have_value(DRAFT)
    expect(button(page, "Unpin chat")).to_be_visible()
    expect(page.locator('[data-message-id="map-1"]')).to_contain_text("Bookmarked")
    print("PASS malformed backup, merge and duplicate counts, browser-only data, explicit restore options and reload")


def run(browser, base, backend, chat, branch):
    context = browser.new_context(viewport=DESKTOP, reduced_motion="reduce", service_workers="block")
    errors = []

    def local_only(route):
        url = route.request.url
        if not url.startswith(base + "/") or url.endswith(("/api/model/load", "/generate")):
            errors.append(f"Unexpected request {url}")
            return route.abort()
        route.continue_()

    context.route("**/*", local_only)
    page = context.new_page()
    page.set_default_timeout(10_000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    assert page.goto(base + "/frontend2/").ok
    check_search(page, chat)
    check_bookmarks(page, backend)
    check_management(page, chat, branch)
    backup = check_download(page, chat)
    dialog = check_folders(page, backend, chat)
    check_restore(page, dialog, backup, chat)
    assert not errors, errors
    backend.search_web.assert_not_called()
    context.close()


def main():
    with tempfile.TemporaryDirectory(prefix=".library-", dir=ROOT / "tests") as directory:
        backend, _ = isolated_backend(Path(directory).resolve(), None)
        chat, branch = seed(backend)
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, chat, branch)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
