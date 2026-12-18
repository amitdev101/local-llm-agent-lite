"""Test the built frontend2 model library with a temporary backend and a simulated Hub."""
import os
from pathlib import Path
import shutil
import sys
import tempfile

import httpx

from check_live import ROOT, button, expect, isolated_backend, open_models, serve, sync_playwright

sys.path.insert(0, str(ROOT / "scripts"))
from check_downloads import Hub
from model_downloads import ModelDownloads


def open_library(page):
    button(open_models(page), "Get models").click()
    library = page.locator(".sheet.library")
    expect(library).to_be_visible()
    return library


def run(browser, base, backend, model, hub):
    context = browser.new_context(reduced_motion="reduce", service_workers="block")
    page = context.new_page()
    page.set_default_timeout(12_000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def local_only(route):
        url = route.request.url
        if not url.startswith(base + "/") or url.endswith("/api/model/load"):
            errors.append(f"Unexpected request {url}")
            return route.abort()
        route.continue_()

    context.route("**/*", local_only)
    assert page.goto(base + "/frontend2/").ok
    library = open_library(page)
    button(library, "Hardware").click()
    button(library, "Use CPU starter").wait_for()
    library.get_by_label("Idle minutes").fill("12")
    button(library, "Save timer").click()
    expect(library.get_by_text("Idle timer saved.")).to_be_visible()
    assert backend.read_config()["idle_unload_minutes"] == 12
    starter = backend.model_guidance()["cpu_starter"]
    button(library, "Use CPU starter").click()
    picker = page.get_by_role("dialog", name="Local models")
    for label, key in (("Context size", "context_size"), ("GPU layers", "gpu_layers"), ("CPU threads", "threads")):
        expect(picker.get_by_role("spinbutton", name=label)).to_have_value(str(starter[key]))

    library = open_library(page)
    suggestion = library.get_by_role("button", name="Qwen3 1.7B")
    expect(suggestion).to_be_visible()
    assert not hub.requests
    print("PASS local catalog, hardware, idle timer and CPU starter without Hub activity")

    suggestion.click()
    save_as = library.get_by_label("Save as downloaded.gguf")
    expect(save_as).to_have_value("downloaded.gguf")
    save_as.fill("preview-custom.gguf")
    page.set_viewport_size({"width": 320, "height": 650})
    assert library.evaluate("node => node.scrollWidth <= node.clientWidth + 1")
    button(library, "Download").click()
    page.wait_for_function("document.querySelector('.library progress')?.value === 65536")
    with page.expect_response("**/api/model-downloads/*"):
        button(library, "Pause").click()
    hub.gate.set()
    expect(button(library, "Resume")).to_be_visible()
    destination = model.with_name("preview-custom.gguf")
    assert not destination.exists()
    page.set_viewport_size({"width": 1280, "height": 850})
    page.reload()
    library = open_library(page)
    button(library, "Downloads").click()
    resume = button(library, "Resume")
    resume.focus()
    with page.expect_response("**/api/model-downloads"):
        pass  # One poll must preserve the keyboard focus.
    expect(resume).to_be_focused()
    resume.click()
    button(library, "Select model").click()
    assert destination.read_bytes() == hub.data
    assert any(r.headers.get("range") == "bytes=65536-" for r in hub.requests)
    assert any(f"/resolve/{hub.revision}/" in r.url.path for r in hub.requests)
    expect(picker.get_by_role("combobox", name="Model", exact=True)).to_have_value(str(destination))
    assert not backend.runtime.model_path
    print("PASS mobile download, pinned revision, pause, reopen, byte-range resume and selection without loading")

    hub.hold = True
    hub.gate.clear()
    library = open_library(page)
    library.get_by_label("Hugging Face repository").fill("example/test")
    button(library, "Browse files").click()
    expect(save_as).to_have_value("downloaded.gguf")
    button(library, "Download").click()
    page.wait_for_function("document.querySelector('.library progress')?.value === 65536")
    button(library, "Cancel").click()
    with page.expect_response("**/api/model-downloads/*"):
        button(library, "Delete partial file").click()
    hub.gate.set()
    expect(library.get_by_text("Cancelled", exact=True)).to_be_visible()
    assert not model.with_name("downloaded.gguf").exists()
    assert not list((model.parent / ".downloads").glob("*.part"))
    assert not errors, errors
    context.close()
    print("PASS manual repository, cancellation and partial file cleanup")


def main():
    with tempfile.TemporaryDirectory(prefix=".models-", dir=ROOT / "tests") as directory:
        backend, model = isolated_backend(Path(directory).resolve(), None)
        shutil.copyfile(ROOT / "model_catalog.json", backend.ROOT / "model_catalog.json")
        hub = Hub()
        backend.downloads = ModelDownloads(model.parent, backend.DATA / "downloads.json", httpx.MockTransport(hub))
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
            try:
                run(browser, base, backend, model, hub)
            finally:
                hub.gate.set()
                if backend.downloads.worker:
                    backend.downloads.worker.join(timeout=10)
                browser.close()


if __name__ == "__main__":
    main()
