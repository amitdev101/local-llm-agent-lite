"""Inspect post-GC heap and weakly referenced message elements after leaving a long chat."""
import json
import os
from pathlib import Path
import tempfile

from check_live import ROOT, isolated_backend, serve, sync_playwright
from check_performance import CLIENTS, SEED, TURN_COUNT, heap, new_page, seed, title


def inspect(browser, base, name):
    path, _, row, transcript = CLIENTS[name]
    context, page, errors = new_page(browser)
    try:
        cdp = context.new_cdp_session(page)
        page.goto(base + path)
        page.wait_for_function("!!probe.ready")
        page.locator(row).first.wait_for()

        def settled():
            page.wait_for_timeout(500)
            heap(page, cdp)
            return heap(page, cdp)

        def switch(index):
            page.locator(row).filter(has_text=title(index)).click()
            marker = f"{SEED}-{index}-{24 if index else TURN_COUNT-1}"
            page.wait_for_function("([s,m])=>document.querySelector(s).textContent.includes(m)", arg=[transcript,marker])
            return settled()

        samples = {"blank": settled(), "short": switch(1), "long": switch(0)}
        selector = "#messages .message" if name == "original" else ".read [data-message-id]"
        samples["mounted"] = page.evaluate("""selector=>{
          window.oldTurns=Array.from(document.querySelectorAll(selector), node=>new WeakRef(node));
          return oldTurns.length
        }""", selector)
        assert samples["mounted"] >= 40
        samples["returned"] = switch(1)
        samples["retained"] = page.evaluate("oldTurns.filter(x=>x.deref()).length")
        assert not errors, errors
        print(name, samples, flush=True)
        return samples
    finally:
        context.close()


def main():
    with tempfile.TemporaryDirectory(prefix=".memory-", dir=ROOT / "tests") as directory:
        backend, _ = isolated_backend(Path(directory).resolve(), None)
        seed(backend)
        with serve(backend) as base, sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge" if os.name=="nt" else None, headless=True)
            try:
                results = {name:inspect(browser, base, name) for name in CLIENTS}
                results["browser"] = browser.version
            finally:
                browser.close()
        path = ROOT / "frontend2/test-results/memory.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(results, indent=2)+"\n", encoding="utf-8")
        assert results["fieldwork"]["retained"] == 0, "Inactive Fieldwork message elements are still reachable"


if __name__ == "__main__":
    main()
