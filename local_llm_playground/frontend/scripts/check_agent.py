"""Verify read-only Agent through the built Fieldwork UI and a disposable backend.

Pass --gguf PATH for a real read and follow-up Chat test with a PILOT_REPORT
JSON line. The default scripted model also exercises scoped cancellation and
older-server compatibility.
"""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import time
from unittest.mock import patch

import psutil

from check_coding import ask_before_changes, authorize, draft
from check_live import ROOT, button, expect, isolated_backend, load_model, serve, sync_playwright


QUESTION = ("Read loader.py using read_file. Which exact error code does the loader raise? "
            "Include the evidence reference in your FINAL response.")
FOLLOW_UP = "Say hello in one sentence."
DESKTOP = {"width": 1440, "height": 950}


class ProjectModel:
    """Read the random value exclusively from a successful tool observation."""

    def __init__(self, **kwargs):
        self.release = threading.Event()
        self.release.set()
        self.calls = 0

    def tokenize(self, data):
        return range((len(data) + 3) // 4)

    def create_chat_completion(self, messages, **kwargs):
        self.calls += 1
        if not self.release.wait(20):
            raise TimeoutError("Stop test did not release the first token")
        if messages[-1]["content"] == FOLLOW_UP:
            text = "Hello from the same worker."
        elif "<OBSERVATION" in messages[-1]["content"]:
            observation = messages[-1]["content"]
            code = re.search(r"MISSING_[a-f0-9]+", observation)
            assert code and "[E1]" in observation
            text = f"FINAL: The loader raises {code.group()} [E1]"
        else:
            assert "tools" not in kwargs and messages[-1]["content"] == QUESTION
            text = "ACTION: read_file\npath: loader.py\nstart_line: 1\nend_line: 3"
        for chunk in [text[:3], text[3:]]:
            yield {"choices": [{"delta": {"content": chunk}}]}

    def close(self):
        self.release.set()


def modes(page):
    return page.get_by_role("combobox", name="Mode", exact=True)


def check_layout(page, width):
    page.set_viewport_size({"width": width, "height": 740})
    expect(modes(page)).to_be_in_viewport(ratio=1)
    expect(button(page, "Send")).to_be_in_viewport(ratio=1)
    assert page.evaluate("""() => ['html','.composer','.composer .controls'].every(selector => {
        const el = document.querySelector(selector)
        return el.scrollWidth <= el.clientWidth + 1
    })"""), f"Composer overflow at {width}px"


def check_stop(page, backend, worker, calls):
    worker.release.clear()
    try:
        draft(page).fill(QUESTION)
        with page.expect_response("**/agent/runs") as run:
            draft(page).press("Enter")
            draft(page).press("Enter")
        assert run.value.ok, run.value.status
        expect(button(page, "Stop reply")).to_be_enabled()
        origin = page.evaluate("location.origin")
        body = run.value.request.post_data_json
        assert page.request.post(run.value.url, data=body, headers={"Origin": "https://example.org"}).status == 403
        assert page.request.post(run.value.url, data=body, headers={"Origin": origin}).status == 409
        assert page.request.post(origin + "/api/generation/stop", data={}).status == 409
        wrong_stop = run.value.url + "/" + backend.runtime.agent_run_id + "/stop"
        assert page.request.post(wrong_stop, data={"control_token": "wrong"}, headers={"Origin": origin}).status == 404
        with page.expect_response("**/agent/runs/*/stop") as stop:
            button(page, "Stop reply").click()
        assert stop.value.ok and stop.value.json()["stopping"]
    finally:
        worker.release.set()
    expect(button(page, "Stop reply")).to_be_hidden()
    chat = backend.chat_view(page.url.split("#")[-1])
    assert chat["messages"][-1]["status"] == "interrupted"
    assert chat["messages"][-1]["interruption_reason"] == "stopped"
    expect(page.get_by_text("Response stopped", exact=True)).to_be_visible()
    assert len([url for url in calls if url.endswith("/agent/runs")]) == 1
    assert not any(url.endswith(("/generation/stop", "/generate")) for url in calls)
    assert not backend.runtime.generation_lock.locked()
    assert backend.runtime.llm is worker
    print("PASS blocked cross-origin, duplicate and unscoped requests, then stopped before the first token")


def record_inference(worker, report):
    """Observe inference options without keeping prompts, tool output or tokens."""
    generate = worker.create_chat_completion
    report["agent_inference"] = []

    def observed(**options):
        report["agent_inference"].append({
            key: options.get(key) for key in ("temperature", "max_tokens", "template_thinking")
        })
        return generate(**options)

    return patch.object(worker, "create_chat_completion", observed)


def check_read(page, backend, worker, marker, capture, calls, report=None):
    modes(page).select_option("agent")
    draft(page).fill(QUESTION)
    started = time.monotonic()
    with page.expect_response("**/agent/runs") as run:
        draft(page).press("Enter")
    assert run.value.ok, run.value.status
    body = run.value.request.post_data_json
    assert set(body) == {"request_id", "task", "grant", "expected_model_path", "model_instance_id", "raw_logs"}
    assert body["raw_logs"] is True
    assert body["task"] == QUESTION
    reply = page.locator(".transcript .assistant .prose").last
    expect(button(page, "Stop reply")).to_be_hidden(timeout=150_000)
    if report is not None:
        report["agent_seconds"] = round(time.monotonic() - started, 3)
        events = [json.loads(line) for line in run.value.body().splitlines() if line]
        report["steps"] = sum(event["type"] == "agent_step" for event in events)
        report["tools"] = [{"name": event["name"], "status": event["status"]}
                           for event in events if event["type"] == "tool_activity" and event["status"] != "running"]
        report["terminal"] = events[-1]["type"]
        if events[-1]["type"] == "error":
            report["error_code"] = events[-1]["code"]
        assert report["terminal"] == "done", report["terminal"]
        report["phase"] = "evidence"
    expect(reply).to_contain_text(marker)
    assert "ACTION:" not in reply.inner_text()
    chat_id = page.url.split("#")[-1]
    messages = backend.chat_view(chat_id)["messages"]
    question, answer = messages[-2:]
    assert question["mode"] == answer["mode"] == "agent"
    assert question["run_id"] == answer["run_id"]
    assert question["request_id"] == answer["request_id"] == body["request_id"]
    assert answer["status"] == "complete" and marker in answer["content"]
    ref = next(r for r in answer["references"] if r["path"] == "loader.py")
    assert ref["start_line"] <= 3 <= ref["end_line"]
    assert any(item["id"] == ref["action_id"] and item["name"] == "read_file" and item["status"] == "OK"
               for item in answer["tool_activity"])
    stored = json.dumps(backend.read_events(chat_id))
    assert "control_token" not in stored and body["grant"] not in stored and "def load(" not in stored
    saved = page.evaluate("JSON.stringify([localStorage, sessionStorage])")
    assert body["grant"] not in saved and "control_token" not in saved
    assert not any(url.endswith("/generate") for url in calls)
    assert backend.runtime.llm is worker
    button(page, "Raw logs").click()
    logs = page.get_by_role("dialog", name="Raw logs", exact=True)
    expect(logs.locator('[data-kind="output"]').first).to_be_visible()
    expect(logs).to_contain_text("read_file")
    expect(logs).to_contain_text("Answer saved.")
    assert body["grant"] not in logs.inner_text()
    capture("raw-logs")
    button(logs, "Close").click()
    print("PASS raw model output, file tool and final status in Raw logs")
    source = page.locator(".transcript").get_by_role("button", name=re.compile(r"loader\.py")).last
    expect(source).to_be_visible()
    capture("answer")
    for width in (1440, 320):
        check_layout(page, width)
        source.click()
        activity = page.get_by_role("region", name="Tool activity")
        expect(activity.locator("pre").filter(has_text=marker)).to_be_visible()
        capture(f"source-{width}")
        button(activity, "Back to chat").click()
    page.set_viewport_size(DESKTOP)
    if report is not None:
        report["phase"] = "reload"
    page.reload()
    expect(reply).to_contain_text(marker)
    expect(page.locator(".transcript")).to_contain_text("loader.py")
    expect(button(page, "Workspace access")).to_be_hidden()
    assert "def load(" not in page.locator("body").inner_text()
    assert not backend.runtime.generation_lock.locked()
    print("PASS real controller, verified source and excerpt, 320px reflow, history and grant isolation")


def check_reconciliation(page, backend, folder, marker, worker):
    # Drop only the terminal record of a successfully committed run. The UI
    # must read the outcome by request ID without rerunning the task.
    modes(page).select_option("agent")
    button(page, "Add").click()
    button(page, "Workspace").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("textbox", name="Workspace folder").fill(str(folder))
    button(dialog, "Check folder").click()
    expect(dialog.get_by_role("checkbox", name="Review file edits")).not_to_be_checked()
    expect(dialog.get_by_role("checkbox", name="Review project checks")).not_to_be_checked()
    button(dialog, "Use workspace").click()
    expect(dialog).to_be_hidden()
    count = worker.calls
    requests = []

    def truncate(route):
        requests.append(route.request.post_data_json["request_id"])
        response = route.fetch()
        assert response.ok
        events = response.body().splitlines(keepends=True)
        assert json.loads(events[-1])["type"] == "done"
        route.fulfill(status=200, content_type="application/x-ndjson", body=b"".join(events[:-1]))

    page.route("**/agent/runs", truncate)
    try:
        draft(page).fill(QUESTION)
        with page.expect_response("**/agent/requests/*") as lookup:
            draft(page).press("Enter")
        assert lookup.value.json()["status"] == "complete"
        expect(button(page, "Stop reply")).to_be_hidden()
        expect(page.locator(".transcript .assistant .prose").last).to_contain_text(marker)
        expect(page.get_by_text("Recovered the saved Agent answer", exact=False)).to_be_visible()
        expect(page.locator(".banner.error")).to_have_count(0)
        assert worker.calls == count + 2 and len(requests) == 1
        records = backend.read_events(page.url.split("#")[-1])
        assert [e["type"] for e in records if e.get("request_id") == requests[0]] == ["user", "assistant"]
    finally:
        page.unroute("**/agent/runs", truncate)
    print("PASS lost terminal reconciles the existing response without duplicate execution")


def check_chat(page, backend, worker, report=None):
    modes(page).select_option("chat")
    draft(page).fill(FOLLOW_UP)
    started = time.monotonic()
    with page.expect_response("**/generate", timeout=30_000) as response:
        draft(page).press("Enter")
    assert response.value.ok and "tool_access" not in response.value.request.post_data_json
    expect(button(page, "Continue")).to_be_enabled(timeout=150_000)
    assert backend.runtime.llm is worker
    answer = backend.chat_view(page.url.split("#")[-1])["messages"][-1]
    assert answer["status"] == "complete" and answer["content"].strip()
    assert answer.get("mode") != "agent"
    if report is not None:
        report["chat_seconds"] = round(time.monotonic() - started, 3)
        report["chat_thinking"] = answer["metrics"]["thinking"]
    print("PASS ordinary chat reuses the same loaded model without a workspace grant")


def run(browser, base, backend, model, folder, marker, real, screenshots, report=None):
    context = browser.new_context(viewport=DESKTOP, reduced_motion="reduce", service_workers="block")
    page = context.new_page()
    page.set_default_timeout(12_000)
    errors, calls = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def local_only(route):
        url = route.request.url
        if not url.startswith(base + "/"):
            errors.append("Unexpected external request " + url)
            return route.abort()
        if route.request.method == "POST":
            calls.append(url)
        route.continue_()

    def capture(name):
        if screenshots:
            page.screenshot(path=ROOT / f"frontend/test-results/agent-{name}.png")

    context.route("**/*", local_only)
    try:
        assert page.goto(base + "/frontend/").ok
        if report is not None:
            report["phase"] = "model_load"
        started = time.monotonic()
        load_model(page, model)
        if report is not None:
            report["load_seconds"] = round(time.monotonic() - started, 3)
            report["loaded_settings"] = {key: backend.runtime.loaded_settings[key]
                                         for key in ("context_size", "gpu_layers", "threads")}
            report["phase"] = "workspace"
        worker = backend.runtime.llm
        expect(modes(page)).to_have_value("chat")
        authorize(page, folder)
        ask_before_changes(page)
        modes(page).select_option("agent")
        capture("composer")
        if not real:
            check_stop(page, backend, worker, calls)
        if report is not None:
            report["phase"] = "agent"
            with record_inference(worker, report):
                check_read(page, backend, worker, marker, capture, calls, report)
            report["phase"] = "chat"
        else:
            check_read(page, backend, worker, marker, capture, calls)
        check_chat(page, backend, worker, report)
        if report is not None:
            report["phase"] = "verification"
        assert not any("/tool-approval/" in url or "/tool-undo/" in url for url in calls)
        if not real:
            check_reconciliation(page, backend, folder, marker, worker)

            def legacy(route):
                response = route.fetch()
                snapshot = response.json()
                snapshot.pop("agent", None)
                route.fulfill(response=response, json=snapshot)

            page.route("**/api/status", legacy)
            with page.expect_response("**/api/status"):
                page.reload()
            expect(draft(page)).to_be_visible()
            expect(modes(page).locator('option[value="agent"]')).to_have_count(0)
            print("PASS an older server does not expose unsupported Agent mode")
        assert not errors, errors
    except Exception:
        capture("failure")
        print("Browser errors:", errors, flush=True)
        print(page.locator("body").inner_text()[-900:], flush=True)
        raise
    finally:
        if report is not None and backend.runtime.llm is not None:
            try:
                info = psutil.Process(backend.runtime.llm.process.pid).memory_info()
                report["worker_peak_working_set_bytes"] = getattr(info, "peak_wset", None)
            except (psutil.Error, AttributeError):
                report["worker_peak_working_set_bytes"] = None
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", type=Path, help="run the read-only question with this GGUF")
    parser.add_argument("--screenshots", action="store_true")
    args = parser.parse_args()
    if args.gguf and (not args.gguf.is_file() or args.gguf.suffix.lower() != ".gguf"):
        parser.error("Choose a local .gguf file")
    report = {"model": args.gguf.name, "status": "failed", "phase": "setup"} if args.gguf else None
    try:
        execute(args, report)
        if report is not None:
            report.update(status="passed", phase="complete")
    finally:
        if report is not None:
            print("PILOT_REPORT " + json.dumps(report), flush=True)


def execute(args, report):
    with tempfile.TemporaryDirectory(dir=ROOT / "tests", prefix=".agent-ui-") as tmp:
        project = Path(tmp).resolve()
        backend, model = isolated_backend(project, args.gguf)
        if not args.gguf:
            backend.Llama = ProjectModel
        folder = project / "sample"
        folder.mkdir()
        marker = "MISSING_" + secrets.token_hex(3)
        code = f'def load(path):\n    if not path.is_file():\n        raise ValueError("{marker}")\n'
        (folder / "loader.py").write_text(code, encoding="utf-8")
        (folder / "example.py").write_text('example = "DECOY"\n', encoding="utf-8")
        before = {file.name: file.read_bytes() for file in folder.iterdir()}
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, model, folder, marker, bool(args.gguf), args.screenshots, report)
            finally:
                browser.close()
        assert {file.name: file.read_bytes() for file in folder.iterdir()} == before


if __name__ == "__main__":
    main()
