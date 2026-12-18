"""Exercise the mounted stage 2 build through FastAPI and a fresh browser profile.

Run with the repository Python environment. The default uses deterministic
inference. Pass --gguf PATH for a single real conversation with a temporary
copy of that local model. Both modes use only disposable backend data.
"""
import argparse
from contextlib import contextmanager
import logging
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import threading
import time
import types
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".playwright-browsers"))
from playwright.sync_api import expect, sync_playwright
import uvicorn


FIRST = "Streaming test"
SEARCH = "Interrupted search"
QUERY = "original search terms"
SEARCH_URL = "http://127.0.0.1:8888"


class PreviewModel:
    """Hold the first preview and reply until the browser has exercised each state."""

    def __init__(self, **settings):
        self.preview = threading.Event()
        self.reply = threading.Event()
        self.calls = 0

    def tokenize(self, value):
        if FIRST.encode() in value and not self.preview.wait(timeout=30):
            raise RuntimeError("Test did not release the preview")
        return list(value)

    def create_chat_completion(self, **kwargs):
        self.calls += 1
        for part in ("<thi", "nk>Hidden trace", "</thi", "nk>", f"Reply {self.calls}"):
            yield {"choices": [{"delta": {"content": part}}]}
        if self.calls == 1:
            yield {"choices": [{"delta": {"content": "<think>Unfinished trace"}}]}
            if not self.reply.wait(timeout=45):
                raise RuntimeError("Test did not release the first reply")
        yield {"choices": [{"delta": {"content": " finished ✓"}}]}

    def close(self):
        self.preview.set()
        self.reply.set()


def import_backend(project):
    # backend.py creates directories, logs and stores at import time. Its ROOT
    # and PROJECT_ROOT must already be isolated before any of that code runs.
    root = project / ROOT.name
    backend = types.ModuleType("fieldwork_live_check")
    backend.__file__ = str(root / "backend.py")
    source = ROOT / "backend.py"
    # Keep model_worker registered. A temporary patch of all sys.modules would
    # discard its import and break pickling the native worker on Windows.
    sys.modules[backend.__name__] = backend
    with patch("logging.basicConfig"), patch("logging.FileHandler", return_value=logging.NullHandler()):
        exec(compile(source.read_bytes(), str(source), "exec"), backend.__dict__)
    assert backend.DATA == root / "data" and backend.CHATS == root / "data/chats"
    assert backend.PROJECT_ROOT == project
    return backend


def isolated_backend(project, gguf):
    root = project / ROOT.name
    for folder in ("frontendStandalone", "frontend/dist"):
        shutil.copytree(ROOT / folder, root / folder)
    if (ROOT / "frontendReact/workspace").is_dir():
        shutil.copytree(ROOT / "frontendReact/workspace", root / "frontendReact/workspace")
    shutil.copyfile(ROOT / "model_capabilities.json", root / "model_capabilities.json")
    models = project / "models"
    models.mkdir()
    model = models / (gguf.name if gguf else "A-preview.gguf")
    if gguf:
        shutil.copyfile(gguf, model)
    else:
        model.touch()
        (models / "Z-spare.gguf").touch()

    backend = import_backend(project)
    if not gguf:
        backend.Llama = PreviewModel
        backend.search_web = Mock(return_value=[])
        backend.write_config({"searxng_enabled": True, "searxng_url": SEARCH_URL})
        chat = backend.create_chat(backend.ChatCreate())
        backend.rename_chat(chat["id"], backend.ChatUpdate(title=SEARCH))
        backend.append_event(chat["id"], {
            "type": "user", "content": "Look it up", "request_id": "web-1", "web_query": QUERY,
        })
        backend.append_event(chat["id"], {
            "type": "assistant", "content": "Earlier partial answer", "status": "interrupted",
            "request_id": "web-1", "message_id": "partial", "interruption_reason": "stopped",
        })
    return backend, model


@contextmanager
def serve(backend):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(backend.app, log_level="error", access_log=False))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and worker.is_alive() and time.monotonic() < deadline:
                time.sleep(0.05)
            if not server.started:
                raise RuntimeError("Temporary FastAPI server did not start")
            yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            backend.runtime.cancel.set()
            server.should_exit = True
            # Release a stalled test gate or a native worker even on assertion failure.
            backend.runtime.close_model(backend.runtime.llm)
            worker.join(timeout=15)
            if worker.is_alive():
                raise RuntimeError("Temporary FastAPI server did not shut down")


def button(scope, name):
    return scope.get_by_role("button", name=name, exact=True)


def open_models(page):
    picker = page.get_by_role("dialog", name="Local models")
    if not picker.is_visible():
        button(page, "Local models").click()
    expect(picker).to_be_visible()
    return picker


def load_model(page, model):
    picker = open_models(page)
    choices = picker.get_by_role("combobox", name="Model", exact=True)
    expect(choices).to_have_value(str(model))
    expect(choices).to_contain_text(model.name)
    picker.get_by_role("spinbutton", name="Context size").fill("2048")
    picker.get_by_role("spinbutton", name="CPU threads").fill("2")
    with page.expect_response("**/api/model/load", timeout=120_000) as load:
        button(picker, "Load").click()
    assert load.value.ok, load.value.text()
    status = load.value.json()
    assert status["status"] == "ready" and status["model_path"] == str(model), status
    assert status["loaded_settings"]["context_size"] == 2048
    expect(picker).to_be_hidden()
    print(f"PASS discovered and loaded {model.name} through the model picker", flush=True)


def check_real(page, backend):
    prompt = "Reply with just the word Hello."
    page.locator("textarea[aria-label=Message]").fill(prompt)
    with page.expect_response("**/generate", timeout=60_000) as generation:
        button(page, "Send").click()
    assert generation.value.ok, generation.value.text()
    # Response headers arrive before the model even produces a token. Wait for
    # the terminal state in the browser, not the initial HTTP response.
    expect(button(page, "Continue")).to_be_enabled(timeout=180_000)
    chat, = backend.list_chats()
    question, answer = backend.chat_view(chat["id"])["messages"]
    assert question["content"] == prompt
    assert answer["status"] == "complete" and answer["content"].strip(), answer
    assert answer["metrics"]["completion_tokens"] > 0
    assistant = page.locator(".transcript .assistant .prose")
    expect(assistant).to_be_visible()
    expect(button(page, "Stop reply")).to_be_hidden()
    page.reload()
    expect(assistant).to_be_visible()
    expect(page.locator(".transcript")).to_contain_text(prompt)
    print(f"PASS native GGUF response and reload ({answer['metrics']['completion_tokens']} estimated tokens)")


def check_busy_tab(page):
    other = page.context.new_page()
    try:
        other.goto(page.url)
        expect(other.locator(".transcript")).to_contain_text(FIRST)
        button(other, "New chat").click()
        draft = other.locator("textarea[aria-label=Message]")
        draft.fill("Another tab's draft")
        expect(button(other, "Send")).to_be_disabled()
        expect(button(other, "Stop reply")).to_be_hidden()
        draft.press("Enter")
        expect(draft).to_have_value("Another tab's draft")
        draft.fill("")
    finally:
        other.close()


def check_chat(page, backend, model, requests):
    history = page.get_by_role("navigation", name="Chat history")
    draft = page.locator("textarea[aria-label=Message]")
    transcript = page.locator(".transcript")
    stop = button(page, "Stop reply")
    fake = backend.runtime.llm
    button(page, "New chat").click()
    draft.fill(FIRST)
    # A real context preview owns the backend lock here. A second Enter
    # must not create another chat, queue item or concurrent generation.
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        status = backend.status()
        if status["status"] == "generating" and not status["active_chat_id"]:
            break
        page.wait_for_timeout(50)
    else:
        raise AssertionError("Context preview did not acquire the generation lock")
    expect(stop).to_be_hidden()
    draft.press("Enter")
    draft.press("Enter")
    assert not requests
    fake.preview.set()
    expect(transcript).to_contain_text("Reply 1")
    expect(stop).to_be_visible()
    expect(transcript.locator("details")).to_contain_text("Unfinished trace")
    check_busy_tab(page)
    assert len(requests) == 1 and requests[0]["expected_model_path"] == str(model)
    chat, = [item for item in backend.list_chats() if item["title"] == FIRST]
    assert chat["id"] in page.url
    print("PASS a delayed preview followed by double Enter starts one streaming reply", flush=True)

    queued = ["Queue one", "Queue two", "Queue three"]
    for text in queued:
        draft.fill(text)
        button(page, "Queue prompt").click()
        expect(draft).to_have_value("")
    button(page, "Move up").last.click()
    draft.fill("Original draft")
    button(history, SEARCH).click()
    expect(transcript).to_contain_text("Earlier partial answer")
    expect(transcript).not_to_contain_text("Reply 1")
    expect(stop).to_be_hidden()
    draft.fill("Search draft")
    button(page, "New chat").click()
    expect(draft).to_have_value("")
    draft.fill("New draft")
    button(history, FIRST).click()
    expect(draft).to_have_value("Original draft")
    expect(transcript).to_contain_text("Reply 1")
    with page.expect_response("**/api/generation/stop") as stopping:
        stop.click()
    assert stopping.value.json()["stopping"]
    fake.reply.set()
    expect(button(page, "Retry")).to_be_visible()
    expect(button(page, "Resume queue")).to_be_visible()
    page.reload()
    expect(draft).to_have_value("Original draft")
    expect(button(page, "Resume queue")).to_be_visible()
    expect(transcript.locator("details")).to_contain_text("Unfinished trace")
    button(transcript, "Copy answer").click()
    page.wait_for_function("window.copied === 'Reply 1'")
    assert len(requests) == 1
    assert backend.chat_view(chat["id"])["messages"][-1]["status"] == "interrupted"
    print("PASS switching chats, Stop and reload preserve drafts and pause the queue", flush=True)

    picker = open_models(page)
    choices = picker.get_by_role("combobox", name="Model", exact=True)
    choices.select_option(value=str(model.with_name("Z-spare.gguf")))
    button(picker, "Close").click()
    draft.press("Enter")
    expect(draft).to_have_value("Original draft")
    expect(button(page, "Retry")).to_be_disabled()
    expect(button(page, "Resume queue")).to_be_disabled()
    assert len(requests) == 1
    open_models(page)
    choices.select_option(value=str(model))
    picker.get_by_role("spinbutton", name="GPU layers").fill("1")
    expect(button(picker, "Reload")).to_be_visible()
    button(picker, "Close").click()
    assert backend.runtime.loaded_settings["gpu_layers"] == 0
    button(page, "Retry").click()
    expect(transcript).to_contain_text("Reply 2 finished ✓")
    expect(button(page, "Resume queue")).to_be_enabled()
    expect(draft).to_have_value("Original draft")
    assert requests[0]["request_id"] == requests[1]["request_id"]
    button(page, "Continue").click()
    expect(transcript).to_contain_text("Reply 3 finished ✓")
    expect(button(page, "Resume queue")).to_be_enabled()
    expect(page.locator(".queued")).to_have_count(3)
    assert len(requests) == 3 and requests[-1]["message"] == "Continue."
    print("PASS Continue leaves the stopped queue paused until explicitly resumed", flush=True)

    button(page, "Resume queue").click()
    expect(transcript).to_contain_text("Reply 6 finished ✓", timeout=15_000)
    expect(stop).to_be_hidden()
    expect(draft).to_have_value("Original draft")
    saved = backend.chat_view(chat["id"])["messages"]
    prompts = [row["content"] for row in saved if row["type"] == "user"]
    assert prompts == [FIRST, "Continue.", queued[0], queued[2], queued[1]], prompts
    assert len(requests) == 6 and len({req["request_id"] for req in requests}) == 5
    print("PASS pending model blocks dispatch, Retry reuses its ID and Resume honors queue order", flush=True)

    button(page, "Appearance settings").click()
    button(page, "Claude").click()
    button(page, "Apply").click()
    page.reload()
    expect(page.locator(".workspace")).to_have_attribute("data-theme", "claude")
    expect(draft).to_have_value("Original draft")
    answer = transcript.locator(".assistant").filter(has_text="Reply 2 finished")
    trace = answer.locator("details").filter(has_text="Hidden trace")
    expect(trace).to_be_visible()
    assert not trace.evaluate("el => el.open")
    button(answer, "Copy answer").click()
    page.wait_for_function("window.copied === 'Reply 2 finished ✓'")
    print("PASS appearance persists and copying a saved reply excludes reasoning", flush=True)


def check_recovery(page, backend, requests):
    history = page.get_by_role("navigation", name="Chat history")
    draft = page.locator("textarea[aria-label=Message]")
    transcript = page.locator(".transcript")
    button(history, SEARCH).click()
    expect(draft).to_have_value("Search draft")
    dialog = page.get_by_role("dialog")
    button(page, "Retry").click()
    expect(dialog).to_contain_text(QUERY)
    expect(dialog).to_contain_text(SEARCH_URL)
    button(dialog, "Cancel").click()
    expect(dialog).to_be_hidden()
    assert len(requests) == 6
    backend.search_web.assert_not_called()
    button(page, "Retry").click()
    button(dialog, "Add to draft without search").click()
    expect(draft).to_have_value("Search draft\n\nLook it up")
    assert len(requests) == 6
    backend.search_web.assert_not_called()
    draft.fill("Search draft")
    button(page, "Retry").click()
    expect(dialog).to_contain_text(QUERY)
    button(dialog, "Search again").click()
    expect(transcript).to_contain_text("Reply 7 finished ✓")
    backend.search_web.assert_called_once_with(SEARCH_URL, QUERY)
    assert requests[-1]["request_id"] == "web-1"
    expect(draft).to_have_value("Search draft")
    print("PASS interrupted search waits for consent and uses only the saved query", flush=True)

    # Another tab has saved a user message but lost its connection before
    # receiving the first token. Continue must discover the newer turn.
    expect(button(page, "Continue")).to_be_enabled()
    chat, = [item for item in backend.list_chats() if item["title"] == SEARCH]
    backend.append_event(chat["id"], {
        "type": "user", "content": "Unanswered prompt", "request_id": "other-tab", "status": "complete",
    })
    button(page, "Continue").click()
    expect(transcript).to_contain_text("Unanswered prompt")
    expect(button(page, "Resume")).to_be_enabled()
    assert len(requests) == 7
    page.reload()
    button(page, "Resume").click()
    expect(transcript).to_contain_text("Reply 8 finished ✓")
    expect(button(page, "Continue")).to_be_enabled()
    assert requests[-1]["request_id"] == "other-tab" and len(requests) == 8
    messages = backend.chat_view(chat["id"])["messages"]
    assert sum(m["type"] == "user" and m["id"] == "other-tab" for m in messages) == 1
    print("PASS stale Continue refreshes history and Resume reuses the saved prompt", flush=True)


def check_shared_drafts(page):
    history = page.get_by_role("navigation", name="Chat history")
    draft = page.locator("textarea[aria-label=Message]")
    shared = 'Line one: "quoted"\nLine two: C:\\temp\\notes ✓'
    other = page.context.new_page()
    try:
        other.goto(page.url)
        remote = other.locator("textarea[aria-label=Message]")
        expect(remote).to_have_value("Search draft")
        remote.fill(shared)
        expect(button(page, "Use other draft")).to_be_visible()
        expect(draft).to_have_value("Search draft")
        button(page, "Use other draft").click()
        expect(draft).to_have_value(shared)

        button(history, FIRST).click()
        expect(draft).to_have_value("Original draft")
        remote.fill("Changed while the first tab was reading another chat")
        button(history, SEARCH).click()
        expect(button(page, "Keep mine")).to_be_visible()
        expect(draft).to_have_value(shared)
        button(page, "Keep mine").click()
    finally:
        other.close()
    page.reload()
    expect(draft).to_have_value(shared)
    print("PASS active and background draft conflicts preserve exact multiline text across tabs", flush=True)


def check_terminal_refresh_failure(page, requests):
    # Allow the preflight history read, then fail only the post-generation refresh.
    count = len(requests)
    path = "**/api/chats/" + page.url.split("#", 1)[1]

    def history(route):
        if len(requests) == count:
            return route.fallback()
        route.fulfill(status=503, json={"detail": "History refresh unavailable"})

    page.route(path, history)
    try:
        button(page, "Continue").click()
        expect(page.get_by_role("alert")).to_contain_text("History refresh unavailable")
        answer = page.locator(".transcript .assistant").last
        expect(answer).to_contain_text(f"Reply {count + 1} finished ✓")
        expect(answer.locator(".interruption")).to_have_count(0)
        button(answer, "Response details").click()
        expect(answer).to_contain_text("Response tokens")
        assert len(requests) == count + 1
    finally:
        page.unroute(path, history)
    page.reload()
    expect(button(page, "Continue")).to_be_enabled()
    print("PASS a failed history refresh preserves the completed answer and its metrics", flush=True)


def check_queue_recovery(page, requests):
    # Simulate reloading before the browser saw confirmation for the queue head.
    count = len(requests)
    page.evaluate("""id => {
        const submitted = {message: 'Continue.', request_id: id, expected_model_path: 'gone.gguf',
                           options: {}, submitted: true}
        const unsaved = {...submitted, message: 'Not sent', request_id: 'never-seen'}
        sessionStorage.setItem('playground.frontend2.live.v1.queue.' + location.hash.slice(1),
                               JSON.stringify([submitted, unsaved]))
    }""", requests[-1]["request_id"])
    page.reload()
    expect(page.locator(".queued")).to_have_count(1)
    expect(page.locator(".queued")).to_contain_text("Not sent")
    button(page, "Resume queue").click()
    expect(page.get_by_role("alert")).to_contain_text("Load gone.gguf")
    button(page, "Remove queued prompt").click()
    expect(page.locator(".queued")).to_have_count(0)
    assert len(requests) == count
    print("PASS missing models allow reconciliation and removal without resubmitting", flush=True)


def check_reload(page, backend, model):
    draft = page.locator("textarea[aria-label=Message]")
    button(page, "New chat").click()
    expect(draft).to_have_value("New draft")
    assert len(backend.list_chats()) == 2
    picker = open_models(page)
    with page.expect_response("**/api/model/unload") as unload:
        button(picker, "Unload").click()
    assert unload.value.json()["auto_load_suppressed"]
    page.reload(wait_until="networkidle")
    expect(draft).to_have_value("New draft")
    assert backend.status()["status"] == "not_loaded"
    # Simulate a fresh process with the same saved configuration.
    backend.runtime = backend.ModelRuntime()
    with page.expect_response("**/api/model/load") as restored:
        page.reload()
    assert restored.value.json()["model_path"] == str(model)
    expect(draft).to_have_value("New draft")
    print("PASS manual unload suppresses automatic loading and a fresh runtime restores the model", flush=True)

    page.evaluate("""() => { Storage.prototype.setItem = function () {
        throw new DOMException('Storage full', 'QuotaExceededError')
    } }""")
    draft.fill("In-memory draft")
    expect(page.get_by_text("Keep this tab open", exact=False).first).to_be_visible()
    expect(draft).to_have_value("In-memory draft")
    print("PASS new-chat drafts survive reload and blocked storage leaves typing available", flush=True)


def check_layout(page, screenshots, name):
    initial = page.viewport_size
    for width in (320, 360, 820, 1440):
        page.set_viewport_size({"width": width, "height": 740 if width < 800 else 900})
        expect(page.locator(".composer")).to_be_in_viewport(ratio=1)
        expect(button(page, "Send")).to_be_in_viewport(ratio=1)
        if name != "ready":
            expect(button(page, "Continue")).to_be_in_viewport(ratio=1)
        assert page.evaluate("""() => {
            const controls = document.querySelector('.composer .controls')
            return document.documentElement.scrollWidth <= innerWidth &&
                   controls.scrollWidth <= controls.clientWidth + 1
        }"""), f"Overflow at {width}px"
        if screenshots:
            page.screenshot(path=ROOT / f"frontend/test-results/live-{name}-{width}.png")
    page.set_viewport_size(initial)
    print(f"PASS {name} composer fits from 320 to 1440 pixels", flush=True)


def run(browser, base, backend, model, real, screenshots):
    context = browser.new_context(viewport={"width": 1440, "height": 950}, reduced_motion="reduce",
                                  service_workers="block")
    page = context.new_page()
    page.set_default_timeout(10_000)
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
        value: {writeText: async text => { window.copied = text }}
    })""")

    def local_only(route):
        req = route.request
        if not req.url.startswith(base + "/"):
            errors.append(f"Unexpected external request {req.url}")
            return route.abort()
        if req.url.endswith("/generate") and req.method == "POST":
            requests.append(req.post_data_json)
        route.continue_()

    context.route("**/*", local_only)
    default = page.request.get(base + "/")
    assert default.ok and default.body() == (ROOT / "frontend/dist/index.html").read_bytes()
    legacy = page.request.get(base + "/classic/")
    assert legacy.ok and legacy.body() == (ROOT / "frontendStandalone/index.html").read_bytes()
    assert page.goto(base + "/frontend/").ok
    expect(page.locator(".workspace")).to_be_visible()
    expect(button(page, "Demo")).to_have_count(0)
    expect(page.get_by_text("Alpine color palette")).to_have_count(0)
    print("PASS Fieldwork is the default, classic remains accessible and live chat has no demo data", flush=True)
    load_model(page, model)
    check_layout(page, screenshots, "ready")
    if real:
        check_real(page, backend)
        check_layout(page, screenshots, "answer")
    else:
        check_chat(page, backend, model, requests)
        check_recovery(page, backend, requests)
        check_shared_drafts(page)
        check_terminal_refresh_failure(page, requests)
        check_layout(page, screenshots, "history")
        check_queue_recovery(page, requests)
        check_reload(page, backend, model)
    assert not errors, errors
    context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", type=Path, metavar="PATH", help="smoke-test one local GGUF using native inference")
    parser.add_argument("--screenshots", action="store_true", help="save layout captures under test-results/")
    args = parser.parse_args()
    if args.gguf and (not args.gguf.is_file() or args.gguf.suffix.lower() != ".gguf"):
        parser.error("--gguf requires an existing local .gguf file")
    if not (ROOT / "frontend/dist/index.html").is_file():
        parser.error("Build frontend with pnpm run build before running this check")
    with tempfile.TemporaryDirectory(prefix=".live-", dir=ROOT / "tests") as directory:
        backend, model = isolated_backend(Path(directory).resolve(), args.gguf)
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, model, bool(args.gguf), args.screenshots)
            finally:
                browser.close()
    print("All live checks passed.")


if __name__ == "__main__":
    main()
