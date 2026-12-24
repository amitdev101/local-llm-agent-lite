"""Exercise live coding with real FastAPI tools and disposable files.

Use --gguf PATH for a single read-only question with a local model instead
of the deterministic coding workflow.
"""
import argparse
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

from check_live import ROOT, button, expect, isolated_backend, load_model, serve, sync_playwright


TITLE = "Read parser.py"
BEFORE = "value = 1\n"
AFTER = "value = 2\n"
EXTERNAL = "value = 9\n"
EDIT = ("edit_file", {"path": "parser.py", "operation": "replace", "content": AFTER})
CHECK = ("run_check", {"kind": "build"})


class CodingModel:
    """Emit one selected call, then let the real workspace engine supply its result."""
    def __init__(self, **settings):
        self.action = None
        self.release = threading.Event()
        self.release.set()

    def tokenize(self, value):
        return list(value[::8])

    def create_chat_completion(self, **kwargs):
        if not self.release.wait(timeout=35):
            raise RuntimeError("Browser did not release the paused response")
        action, self.action = self.action, None
        if action:
            name, arguments = action
            assert name in [tool["function"]["name"] for tool in kwargs["tools"]]
            call = json.dumps({"name": name, "arguments": arguments})
            text = f"<tool_call>{call}</tool_call>"
        else:
            text = f"<think>Private trace</think>Completed at temperature {kwargs['temperature']}."
        yield {"choices": [{"delta": {"content": text}}]}

    def close(self):
        self.release.set()


def draft(page):
    return page.locator("textarea[aria-label=Message]")


def send(page, text):
    draft(page).fill(text)
    with page.expect_response("**/generate") as generation:
        draft(page).press("Enter")
    assert generation.value.ok, generation.value.status
    return generation.value.request.post_data_json


def last_action(page, backend):
    messages = backend.chat_view(page.url.split("#")[1])["messages"]
    return messages[-1]["tool_activity"][-1]


def authorize(page, folder, capture=None):
    button(page, "Add").click()
    button(page, "Workspace").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("textbox", name="Workspace folder").fill(str(folder))
    with page.expect_response("**/workspace-tools/folder") as validated:
        button(dialog, "Check folder").click()
    assert validated.value.json()["path"] == str(folder)
    expect(dialog.get_by_role("radio", name="Read only")).to_be_checked()
    if capture:
        capture("workspace")
        page.set_viewport_size({"width": 320, "height": 710})
        expect(dialog.get_by_role("radio", name="Ask before changes")).to_be_in_viewport()
        expect(button(dialog, "Use workspace")).to_be_in_viewport(ratio=1)
        assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        capture("workspace-mobile")
        page.set_viewport_size({"width": 1440, "height": 950})
    button(dialog, "Use workspace").click()
    expect(dialog).to_be_hidden()


def ask_before_changes(page):
    button(page, "Workspace access").click()
    page.get_by_role("radio", name="Ask before changes").check()
    button(page, "Use workspace").click()


def start_plan(page):
    draft(page).fill("/plan")
    draft(page).press("Enter")
    expect(button(page, "Exit plan")).to_be_visible()


def check_planning(page, backend, folder, capture):
    dialog = page.get_by_role("dialog")
    button(page, "Commands").first.click()
    expect(dialog).to_be_visible()
    capture("commands")
    page.keyboard.press("Escape")
    draft(page).fill("/focus")
    draft(page).press("Enter")
    button(page, "Exit focus").click()
    draft(page).fill("/plan")
    draft(page).press("Escape")
    expect(draft(page)).to_have_value("/plan")
    expect(button(page, "Exit plan")).to_be_hidden()
    draft(page).fill("")
    authorize(page, folder, capture)
    fake = backend.runtime.llm
    fake.action = ("read_file", {"path": "parser.py"})
    read_access = {"path": str(folder), "allow_changes": False}
    assert send(page, TITLE)["tool_access"] == read_access
    expect(button(page, "Continue")).to_be_enabled()
    action = last_action(page, backend)
    assert action["status"] == "OK" and BEFORE.strip() in action["output"]

    ask_before_changes(page)
    start_plan(page)
    with page.expect_response(lambda res: res.url.endswith("/context-preview")
                              and res.request.post_data_json["message"] == "Plan the edit") as preview:
        draft(page).fill("Plan the edit")
    assert preview.value.request.post_data_json["tool_access"] == read_access
    fake.release.clear()
    try:
        assert send(page, "Plan the edit")["tool_access"] == read_access
        expect(button(page, "Stop reply")).to_be_visible()
        start_plan(page)
        draft(page).fill("Queued plan")
        button(page, "Queue prompt").click()
        button(page, "Edit queued prompt").click()
        dialog.get_by_role("textbox", name="Queued prompt").fill("Revised plan")
        button(dialog, "Save changes").click()
        # Only the workspace picker remembers a path. Queued tasks must never inherit it.
        assert page.evaluate("""path => {
            const key = 'playground.frontend2.live.v1.recentWorkspaces'
            const needle = JSON.stringify(path).slice(1,-1)
            return localStorage.getItem(key) === JSON.stringify([path]) &&
                [localStorage,sessionStorage].every(store => Object.entries(store).every(([k,v]) =>
                    (store === localStorage && k === key) || !v.includes(needle)))
        }""", str(folder))
    finally:
        fake.release.set()
    with page.expect_response("**/generate") as queued:
        button(page, "Send with access").click()
    body = queued.value.request.post_data_json
    assert body["message"] == "Revised plan" and body["tool_access"] == read_access
    expect(button(page, "Continue")).to_be_enabled()
    button(page, "New chat").click()
    assert "tool_access" not in send(page, "Separate conversation")
    expect(button(page, "Continue")).to_be_enabled()
    button(page, TITLE).click()
    expect(button(page, "Workspace access")).to_be_visible()
    print("PASS commands, read access, edited queued plans and per-chat isolation", flush=True)


def propose(page, backend, name, action=EDIT):
    backend.runtime.llm.action = action
    assert send(page, name)["tool_access"]["allow_changes"] is True
    expect(button(page, "Approve once")).to_be_enabled()


def undo(page, expected_status):
    button(page, "Undo edit").click()
    with page.expect_response("**/tool-undo/*") as response:
        button(page, "Confirm undo").click()
    assert response.value.status == expected_status


def check_edits(page, backend, file, decisions, capture):
    propose(page, backend, "Change the value")
    capture("review")
    draft(page).fill("Keep my draft.")
    button(page, "Add note on added line 1").click()
    page.get_by_role("textbox", name="Line note").fill("Why this value?")
    button(page, "Add to draft").click()
    assert all(value in draft(page).input_value() for value in ("Keep my draft.", "parser.py", "Why this value?"))
    assert file.read_text() == BEFORE
    with page.expect_response("**/tool-approval/*") as decision:
        button(page, "Approve once").evaluate("el => {el.click(); el.click()}")
    assert decision.value.ok
    expect(button(page, "Undo edit")).to_be_enabled()
    assert len(decisions) == 1 and file.read_text() == AFTER
    undo(page, 200)
    expect(button(page, "Undo edit")).to_be_hidden()
    assert file.read_text() == BEFORE
    button(page, "Back to chat").click()

    propose(page, backend, "Check for a concurrent change")
    file.write_text(EXTERNAL)
    button(page, "Approve once").click()
    expect(button(page, "Continue")).to_be_enabled()
    assert last_action(page, backend)["status"] == "CONFLICT" and file.read_text() == EXTERNAL
    button(page, "Back to chat").click()

    propose(page, backend, "Change it again")
    button(page, "Approve once").click()
    expect(button(page, "Undo edit")).to_be_enabled()
    assert file.read_text() == AFTER
    file.write_text(EXTERNAL)
    undo(page, 409)
    expect(page.locator("body")).to_contain_text("undo refused")
    assert file.read_text() == EXTERNAL
    button(page, "Back to chat").click()
    print("PASS line feedback, single approval, real edit, undo and external change conflicts", flush=True)


def check_decisions(page, backend, file, capture):
    import workspace_tools

    page.set_viewport_size({"width": 360, "height": 740})
    propose(page, backend, "Check the build", CHECK)
    expect(page.get_by_role("dialog")).to_contain_text("python.compile")
    capture("mobile-check")
    decline = button(page, "Decline")
    for _ in range(30):
        if decline.evaluate("el => document.activeElement === el"):
            break
        page.keyboard.press("Tab")
    expect(decline).to_be_focused()
    with page.expect_response("**/tool-approval/*") as decision:
        page.keyboard.press("Enter")
    assert decision.value.json() == {"approved": False}
    page.keyboard.press("Escape")
    expect(button(page, "Continue")).to_be_enabled()
    assert last_action(page, backend)["status"] == "DENIED"
    page.set_viewport_size({"width": 1440, "height": 950})
    propose(page, backend, "Decline this edit")
    button(page, "Decline").click()
    expect(button(page, "Continue")).to_be_enabled()
    assert last_action(page, backend)["status"] == "DENIED" and file.read_text() == EXTERNAL
    button(page, "Back to chat").click()

    propose(page, backend, "Let this edit expire")
    # Expire the server decision first, then advance just the tool wait loop's clock.
    with backend.approvals.lock:
        pending, = backend.approvals.pending.values()
        pending["deadline"] = 0
    with page.expect_response("**/tool-approval/*") as stale:
        button(page, "Approve once").click()
    assert stale.value.status == 409
    expect(page.get_by_role("button", name="Approve once", disabled=False)).to_have_count(0)
    with patch.object(workspace_tools, "time", SimpleNamespace(monotonic=lambda: time.monotonic() + 150)):
        expect(button(page, "Continue")).to_be_enabled()
    assert last_action(page, backend)["status"] == "TIMED_OUT" and file.read_text() == EXTERNAL
    button(page, "Back to chat").click()
    print("PASS keyboard-only mobile denial, declined edit and expired approval", flush=True)


def check_branch(page, backend, capture):
    dialog = page.get_by_role("dialog")
    source = page.url.split("#")[1]
    button(page, "Answer actions").last.click()
    button(page, "Run alternative").click()
    dialog.get_by_role("spinbutton", name="Temperature").fill("0.77")
    with page.expect_response("**/branch") as branch, page.expect_response("**/generate") as answer:
        button(dialog, "Run alternative").click()
    body = branch.value.request.post_data_json
    assert "message" not in body and body["response_settings"]["temperature"] == 0.77
    assert "tool_access" not in answer.value.request.post_data_json
    pair = dialog.locator(".pair .answer-card")
    expect(pair).to_have_count(2)
    expect(dialog).not_to_contain_text("Private trace")
    expect(dialog).to_contain_text("0.77")
    capture("compare")
    page.set_viewport_size({"width": 360, "height": 740})
    dialog.get_by_role("tab", name="Alternative", exact=True).click()
    expect(dialog).to_contain_text("0.77")
    page.set_viewport_size({"width": 1440, "height": 950})

    # A second alternative must branch from the original. Lose its generation
    # before the server sees it, reload and resume the saved branch prompt.
    button(dialog, "Run alternative").click()
    page.route("**/generate", lambda route: route.fulfill(status=503, json={"detail": "Offline"}), times=1)
    with page.expect_response("**/branch") as second:
        button(dialog, "Run alternative").click()
    saved = second.value.json()
    assert saved["branch_of"] == {"chat_id": source, "message_id": body["message_id"]}
    expect(button(page, "Resume")).to_be_enabled()
    page.reload()
    with page.expect_response("**/generate") as resumed:
        button(page, "Resume").click()
    expect(button(page, "Continue")).to_be_enabled()
    assert "tool_access" not in resumed.value.request.post_data_json
    rows = backend.chat_view(saved["id"])["messages"]
    assert len(rows) == len(saved["messages"]) + 1 and rows[-1]["request_id"] == rows[-2]["id"]
    assert len(backend.compare_responses(saved["id"], rows[-1]["id"])["alternatives"]) == 2
    button(page, "Answer actions").last.click()
    button(page, "Edit prompt").click()
    dialog.get_by_role("textbox", name="Edited prompt").fill("Ask a different question")
    with page.expect_response("**/branch") as edit:
        button(dialog, "Send edited prompt").click()
    expect(button(page, "Continue")).to_be_enabled()
    edited = backend.chat_view(edit.value.json()["id"])["messages"]
    assert edited[-2]["id"] != rows[-2]["id"] and edited[-2]["content"] == "Ask a different question"
    assert len(backend.compare_responses(source, body["message_id"])["alternatives"]) == 2
    button(page, "Answer actions").last.click()
    expect(button(dialog, "Compare answers")).to_be_disabled()
    button(dialog, "Regenerate").click()
    with page.expect_response("**/branch") as regeneration, page.expect_response("**/generate") as response:
        button(dialog, "Regenerate").click()
    assert regeneration.value.request.post_data_json == {"message_id": edited[-1]["id"]}
    assert response.value.request.post_data_json["request_id"] == edited[-2]["id"]
    assert "tool_access" not in response.value.request.post_data_json
    expect(pair).to_have_count(2)
    button(dialog, "Close").click()
    print("PASS comparison, grant-free alternatives, recovery and edited prompt identity", flush=True)


def check_disconnect(page, backend, file):
    button(page, TITLE).click()
    expect(button(page, "Continue")).to_be_enabled()
    authorize(page, file.parent)
    ask_before_changes(page)
    propose(page, backend, "Disconnect before approval")
    page.reload()
    expect(button(page, "Retry")).to_be_enabled(timeout=15_000)
    expect(button(page, "Approve once")).to_be_hidden()
    action = last_action(page, backend)
    assert action["status"] == "CANCELLED" and file.read_text() == EXTERNAL
    with page.expect_response("**/generate") as retry:
        button(page, "Retry").click()
    expect(button(page, "Continue")).to_be_enabled()
    assert "tool_access" not in retry.value.request.post_data_json
    assert file.read_text() == EXTERNAL
    print("PASS disconnect cancels the pending action and Retry inherits no access", flush=True)


def check_plan_retry(page, backend, file):
    request = "Plan how to change the parser"
    start_plan(page)
    draft(page).fill(request)
    page.reload()
    expect(draft(page)).to_have_value(request)
    expect(button(page, "Exit plan")).to_be_visible()
    authorize(page, file.parent)
    ask_before_changes(page)
    fake = backend.runtime.llm
    fake.release.clear()
    try:
        initial = send(page, request)
        assert initial["tool_access"] == {"path": str(file.parent), "allow_changes": False}
        with page.expect_response("**/generation/stop") as stopped:
            button(page, "Stop reply").click()
        assert stopped.value.json()["stopping"]
    finally:
        fake.release.set()
    expect(button(page, "Retry")).to_be_enabled()
    assert not backend.chat_view(page.url.split("#")[1])["messages"][-1].get("tool_activity")
    draft(page).fill("A different draft")
    page.reload()
    expect(button(page, "Retry")).to_be_enabled()
    expect(button(page, "Workspace access")).to_be_hidden()
    expect(button(page, "Retry with read access")).to_be_hidden()
    other = file.parent.with_name("other")
    other.mkdir()
    (other / "parser.py").write_text(BEFORE)
    authorize(page, other)
    ask_before_changes(page)
    button(page, "Retry with read access").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Plan · Read only")
    expect(dialog).to_contain_text(str(other))
    fake.action = ("read_file", {"path": "parser.py"})
    with page.expect_response("**/generate") as response:
        button(dialog, "Send with access").click()
    retry = response.value.request.post_data_json
    assert retry["request_id"] == initial["request_id"] and retry["message"] == request
    assert retry["tool_access"] == {"path": str(other), "allow_changes": False}
    expect(button(page, "Continue")).to_be_enabled()
    expect(draft(page)).to_have_value("A different draft")
    assert BEFORE.strip() in last_action(page, backend)["output"]
    print("PASS interrupted plan stays read-only after reload, draft replacement and folder change", flush=True)


def check_real_read(page, backend, file, capture):
    marker = "mint-431"
    contents = f'value = "{marker}"\n'
    file.write_text(contents)
    authorize(page, file.parent)
    body = send(page, "Use the read_file tool to read parser.py. What is the exact value of value? "
                      "Reply with the value and file name only.")
    assert body["tool_access"] == {"path": str(file.parent), "allow_changes": False}
    expect(button(page, "Continue").or_(button(page, "Retry"))).to_be_enabled(timeout=180_000)
    chat, = backend.list_chats()
    question, answer = backend.chat_view(chat["id"])["messages"]
    assert question["content"] == body["message"]
    calls = answer.get("tool_activity", [])
    print("Native workspace calls:", [(a["name"], a["status"]) for a in calls] or "none", flush=True)
    assert answer["status"] == "complete" and answer["content"].strip(), answer.get("error")
    assert file.read_text() == contents
    read_ok = any(a["name"] == "read_file" and a["status"] == "OK" and marker in a.get("output", "")
                  for a in calls)
    visible = page.locator(".transcript .assistant .prose").all_text_contents()
    capture("native-read")
    print(f"PASS native read-only response saved. Successful read_file={read_ok}, "
          f"expected value in answer={any(marker in part for part in visible)}", flush=True)


def run(browser, base, backend, model, file, screenshots, real):
    context = browser.new_context(viewport={"width": 1440, "height": 950}, reduced_motion="reduce",
                                  service_workers="block")
    page = context.new_page()
    page.set_default_timeout(10_000)
    errors, decisions = [], []
    page.on("pageerror", lambda error: errors.append(error.stack or str(error)))

    def capture(name):
        if screenshots:
            page.screenshot(path=ROOT / f"frontend/test-results/coding-{name}.png")

    def local_only(route):
        url = route.request.url
        if not url.startswith(base + "/"):
            errors.append(f"Unexpected external request {url}")
            return route.abort()
        if "/tool-approval/" in url:
            decisions.append(url)
        route.continue_()

    context.route("**/*", local_only)
    try:
        assert page.goto(base + "/frontend/").ok
        load_model(page, model)
        if real:
            check_real_read(page, backend, file, capture)
        else:
            check_planning(page, backend, file.parent, capture)
            check_edits(page, backend, file, decisions, capture)
            check_decisions(page, backend, file, capture)
            check_branch(page, backend, capture)
            check_disconnect(page, backend, file)
            check_plan_retry(page, backend, file)
        assert not errors, errors
    except Exception:
        capture("failure")
        print("Browser errors:", errors, flush=True)
        print(page.locator("body").inner_text()[-1500:], flush=True)
        raise
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", action="store_true")
    parser.add_argument("--gguf", type=Path, metavar="PATH", help="try one real read-only workspace question")
    args = parser.parse_args()
    if args.gguf and (not args.gguf.is_file() or args.gguf.suffix.lower() != ".gguf"):
        parser.error("--gguf requires a local .gguf file")
    with tempfile.TemporaryDirectory(prefix=".coding-", dir=ROOT / "tests") as directory:
        project = Path(directory).resolve()
        file = project / "sample" / "parser.py"
        file.parent.mkdir()
        file.write_text(BEFORE)
        backend, model = isolated_backend(project, args.gguf)
        if not args.gguf:
            backend.Llama = CodingModel
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, model, file, args.screenshots, bool(args.gguf))
            finally:
                browser.close()
    print("All live coding checks passed.")


if __name__ == "__main__":
    main()
