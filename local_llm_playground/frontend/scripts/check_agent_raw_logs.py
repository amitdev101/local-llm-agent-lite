"""Exercise live, ephemeral Agent raw logs through a disposable Edge session.

Build frontend/dist first. This test starts a real local server and never uses a
real model or an existing workspace. It requires Playwright and Microsoft Edge.
"""
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading

from check_agent import DESKTOP, modes
from check_coding import authorize, draft
from check_live import ROOT, button, expect, isolated_backend, load_model, serve, sync_playwright


QUESTION = "Read loader.py and report the exact error code it raises, citing the evidence."


class RawModel:
    """Produce a rejected guess, then read the source and give a verified answer."""
    guess = ""
    code = ""

    def __init__(self, **kwargs):
        self.calls = 0
        self.release = threading.Event()

    def tokenize(self, data):
        return range((len(data) + 3) // 4)

    def create_chat_completion(self, messages, **kwargs):
        self.calls += 1
        if self.calls == 1:
            # This fragment must reach the dialog while inference is still blocked.
            yield {"choices": [{"delta": {"content": "FINAL: " + self.guess}}]}
            if not self.release.wait(30):
                raise TimeoutError("The browser did not release the streaming model")
            yield {"choices": [{"delta": {"content": " is my guess."}}]}
        elif self.calls == 2:
            yield {"choices": [{"delta": {"content": "ACTION: read_file\npath: loader.py\nstart_line: 1\nend_line: 3"}}]}
        else:
            assert self.code in json.dumps(messages), "The verified value must come from the read"
            yield {"choices": [{"delta": {"content": f"FINAL: The loader raises {self.code} [E1]"}}]}

    def close(self):
        self.release.set()


def run(browser, base, backend, model, folder, guess, code):
    context = browser.new_context(viewport=DESKTOP, reduced_motion="reduce", service_workers="block")
    page = context.new_page()
    page.add_init_script("Object.defineProperty(navigator, 'clipboard', {value: {writeText: async text => { window.copied = text }}})")
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def local_only(route):
        if not route.request.url.startswith(base + "/"):
            errors.append("Unexpected external request: " + route.request.url)
            route.abort()
        else:
            route.continue_()

    context.route("**/*", local_only)
    worker = None
    try:
        assert page.goto(base + "/frontend/").ok
        load_model(page, model)
        worker = backend.runtime.llm
        authorize(page, folder)
        modes(page).select_option("agent")
        button(page, "Raw logs").click()
        dialog = page.get_by_role("dialog", name="Raw logs", exact=True)
        expect(dialog).to_be_visible()
        button(dialog, "Close").click()
        draft(page).fill(QUESTION)
        with page.expect_response("**/agent/runs") as response:
            draft(page).press("Enter")
        assert response.value.ok
        assert response.value.request.post_data_json.get("raw_logs") is True
        expect(button(page, "Stop reply")).to_be_visible()
        button(page, "Raw logs").click()
        expect(dialog).to_be_visible()
        expect(dialog).to_contain_text(guess)
        assert not worker.release.is_set() and worker.calls == 1
        # The tag-shaped marker is text, not an element created by HTML parsing.
        assert dialog.locator("#raw-log-injection").count() == 0
        assert guess in dialog.inner_text()
        button(dialog, "Close").click()
        expect(dialog).to_be_hidden()
        expect(button(page, "Stop reply")).to_be_visible()
        assert not worker.release.is_set()
        worker.release.set()
        expect(button(page, "Stop reply")).to_be_hidden(timeout=30000)
        events = [json.loads(line) for line in response.value.body().splitlines() if line]
        assert events[-1]["type"] == "done", events[-1]
        assert any(event["type"] == "agent_log" for event in events), events
        assert worker.calls >= 2
        transcript = page.locator(".transcript")
        expect(transcript.locator(".assistant .prose").last).to_contain_text(code)
        assert guess not in transcript.inner_text()
        button(page, "Raw logs").click()
        expect(dialog).to_contain_text(guess)
        expect(dialog).to_contain_text("read_file")
        expect(dialog).to_contain_text(code)
        expect(dialog).to_contain_text("verification")
        assert dialog.locator("#raw-log-injection").count() == 0
        button(dialog, "Close").click()
        # Start a second independently streamed run, with a distinct rejected
        # marker, so selecting and clearing the older run is observable.
        second_guess = "UNVERIFIED_SECOND_" + secrets.token_hex(6)
        worker.guess = second_guess
        worker.calls = 0
        worker.release.clear()
        draft(page).fill(QUESTION)
        with page.expect_response("**/agent/runs") as second_response:
            draft(page).press("Enter")
        assert second_response.value.ok
        assert second_response.value.request.post_data_json.get("raw_logs") is True
        expect(button(page, "Stop reply")).to_be_visible()
        button(page, "Raw logs").click()
        expect(dialog).to_contain_text(second_guess)
        assert not worker.release.is_set() and worker.calls == 1
        worker.release.set()
        expect(button(page, "Stop reply")).to_be_hidden(timeout=30000)
        second_events = [json.loads(line) for line in second_response.value.body().splitlines() if line]
        assert second_events[-1]["type"] == "done", second_events[-1]
        assert any(event["type"] == "agent_log" for event in second_events)
        expect(dialog).to_contain_text(code)
        picker = dialog.get_by_role("combobox", name="Select run")
        expect(picker.locator("option")).to_have_count(2)
        newest_id = picker.locator("option").nth(0).get_attribute("value")
        older_id = picker.locator("option").nth(1).get_attribute("value")
        assert newest_id and older_id and newest_id != older_id
        picker.select_option(older_id)
        expect(dialog).to_contain_text(guess)
        assert second_guess not in dialog.inner_text()
        button(dialog, "Copy logs").click()
        expect(button(dialog, "Copied")).to_be_visible()
        copied = page.evaluate("window.copied")
        assert guess in copied and "read_file" in copied and code in copied
        assert second_guess not in copied
        button(dialog, "Clear").click()
        expect(dialog).to_contain_text(second_guess)
        assert guess not in dialog.inner_text()
        expect(dialog.get_by_role("combobox", name="Select run")).to_have_count(0)
        if os.environ.get("RAW_LOG_SCREENSHOTS"):
            page.screenshot(path=ROOT / "frontend/test-results/raw-logs.png")
        page.set_viewport_size({"width": 320, "height": 740})
        expect(dialog).to_be_in_viewport()
        entries = dialog.get_by_role("region", name="Raw log entries")
        entries.evaluate("el => el.scrollTop = 0")
        button(dialog, "Follow latest").click()
        expect(dialog.get_by_text("Answer saved.", exact=True)).to_be_in_viewport()
        expect(button(dialog, "Follow latest")).to_be_hidden()
        if os.environ.get("RAW_LOG_SCREENSHOTS"):
            page.screenshot(path=ROOT / "frontend/test-results/raw-logs-mobile.png")
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
        button(dialog, "Close").click()
        chat_id = page.url.split("#")[-1]
        saved = json.dumps(backend.chat_view(chat_id)) + json.dumps(backend.read_events(chat_id))
        saved += page.evaluate("JSON.stringify([localStorage, sessionStorage])")
        marker = guess.split(">")[-1]
        assert marker not in saved
        assert second_guess not in saved and second_guess not in transcript.inner_text()
        logs = list(backend.AGENT_LOGS.rglob("*")) if backend.AGENT_LOGS.exists() else []
        log_files = [path for path in logs if path.is_file()]
        assert log_files, "Expected disposable daily agent logs"
        assert all(marker.encode() not in path.read_bytes() for path in log_files)
        assert all(second_guess.encode() not in path.read_bytes() for path in log_files)
        page.reload()
        expect(transcript.locator(".assistant .prose").last).to_contain_text(code)
        assert guess not in transcript.inner_text()
        modes(page).select_option("agent")
        button(page, "Raw logs").click()
        expect(dialog).to_be_visible()
        assert guess not in dialog.inner_text()
        assert second_guess not in dialog.inner_text()
        assert code not in dialog.inner_text()
        assert not errors, errors
        print("PASS live raw logs, verified answer isolation, reload and 320px layout", flush=True)
    finally:
        if worker:
            worker.release.set()
        context.close()


def main():
    with tempfile.TemporaryDirectory(dir=ROOT / "tests", prefix=".agent-raw-ui-") as tmp:
        project = Path(tmp).resolve()
        backend, model = isolated_backend(project, None)
        token = secrets.token_hex(6)
        guess = f'<img id="raw-log-injection" src=x>UNVERIFIED_{token}'
        code = "MISSING_" + secrets.token_hex(6)
        RawModel.guess, RawModel.code = guess, code
        backend.Llama = RawModel
        folder = project / "sample"
        folder.mkdir()
        source = f'def load(path):\n    if not path.is_file():\n        raise ValueError("{code}")\n'
        (folder / "loader.py").write_text(source, encoding="utf-8")
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, model, folder, guess, code)
            finally:
                browser.close()
        assert (folder / "loader.py").read_text(encoding="utf-8") == source


if __name__ == "__main__":
    main()
