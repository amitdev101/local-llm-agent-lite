"""Compare both mounted clients on one disposable loopback server with scripted inference."""
import argparse
from hashlib import sha256
import gzip
import json
from math import ceil
import os
from pathlib import Path
import platform
import statistics
import tempfile
import time
from urllib.parse import urlsplit

import psutil

from check_live import ROOT, isolated_backend, serve, sync_playwright

CLIENTS = {
    "original": ("/classic/", "#prompt", "#chatList .chat-item", "#messages"),
    "fieldwork": ("/frontend2/", "textarea[aria-label=Message]", ".history .item", ".transcript"),
}
SEED = 617
TURN_COUNT = 500
KEYS = 100
RATE = 30
CHUNKS = 450
FRAMES = "() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))"

# Use the same frame boundary in both clients. A task posted from rAF runs after
# rendering callbacks. This is a presentation proxy, not physical display latency.
PROBE = r"""
const original = location.pathname === '/classic/';
localStorage.setItem('playground.activeChat.v1','new');
const selector = original ? '#prompt' : 'textarea[aria-label=Message]';
const p = window.probe = {keys:[], tasks:[], requests:0, readers:0, phase:'cold'};
const afterFrame = fn => requestAnimationFrame(() => {
  const channel = new MessageChannel();
  channel.port1.onmessage = () => {fn();channel.port1.close();channel.port2.close()};
  channel.port2.postMessage(1);
});
new PerformanceObserver(rows => {
  for (const task of rows.getEntries()) p.tasks.push([Math.round(task.startTime),task.duration]);
}).observe({type:'longtask',buffered:true});
function check(){
  const field = document.querySelector(selector);
  if (!field || (original && !field.oninput) || field.disabled || field.readOnly ||
      !field.getClientRects().length) return requestAnimationFrame(check);
  afterFrame(() => {p.ready=performance.now()});
}
requestAnimationFrame(check);
window.addEventListener('keydown', event => {
  if (p.phase!=='typing' || event.key!=='x' || !event.target.matches(selector)) return;
  const start=event.timeStamp, field=event.target, before=field.value.length;
  afterFrame(()=>p.keys.push(field.value.length>before ? performance.now()-start : -1));
},true);
const streamBodies = new WeakSet();
const fetchPage=window.fetch;
window.fetch=async function(...args){
  const response=await fetchPage.apply(this,args);
  if (response.url.endsWith('/generate')) {
    p.requests++;
    streamBodies.add(response.body);
  }
  return response;
};
const reader = ReadableStream.prototype.getReader;
ReadableStream.prototype.getReader=function(...args) {
  if (streamBodies.has(this)) p.readers++;
  return reader.apply(this,args);
};
"""


class PacedModel:
    def __init__(self, **_):
        self.count = 0

    def tokenize(self, data):
        return range((len(data) + 3) // 4)

    def create_chat_completion(self, **_):
        self.count = 0
        start = time.perf_counter()
        for i in range(CHUNKS):
            time.sleep(max(0, start + i / RATE - time.perf_counter()))
            self.count += 1
            word = "begin-sample " if not i else "end-sample" if i == CHUNKS - 1 else "word "
            yield {"choices": [{"delta": {"content": word}}]}

    def close(self):
        pass


def title(index):
    return f"Bench {index:02}"


def seed(backend):
    # Ten identically sized chats for switching plus one long transcript.
    settings = backend.ResponseSettings().model_dump()
    for index in range(11):
        rows = [{"type": "created", "title": title(index)}, {"type": "settings", "values": settings}]
        for n in range(TURN_COUNT if index == 0 else 25):
            key = f"{SEED}-{index}-{n}"
            rows.extend([
                {"type": "user", "content": f"Explain the result of example {key}.", "request_id": key},
                {"type": "assistant", "status": "complete", "message_id": "answer-" + key, "request_id": key,
                 "content": f"Example **{key}** reads a file in small chunks. Use " + chr(96) + "read()" + chr(96)
                            + " to fetch each block. Check for an empty block before processing the next one.",
                 "metrics": {"model": "A-preview.gguf", "prompt_tokens": 152, "completion_tokens": 43}},
            ])
        data = "".join(json.dumps({"time": "2026-01-10T10:00:00", **row}) + "\n" for row in rows)
        backend.chat_path(f"beef-{index:02}").write_text(data, encoding="utf-8")


def new_page(browser):
    context = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
    page = context.new_page()
    page.set_default_timeout(120_000)
    page.add_init_script(PROBE)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    return context, page, errors


def stats(samples):
    return {"median": round(statistics.median(samples), 1),
            "p95": round(sorted(samples)[ceil(len(samples)*.95)-1], 1),
            "max": round(max(samples), 1)}


def cold(browser, base, name, record_assets):
    context, page, errors = new_page(browser)
    try:
        path, selector, chat, _ = CLIENTS[name]
        scripts = {}
        def collect(response):
            if response.request.resource_type == "script":
                scripts[response.url] = response

        if record_assets:
            page.on("response", collect)
        assert page.goto(base+path, wait_until="commit").ok
        page.wait_for_function("!!window.probe?.ready")
        elapsed = round(page.evaluate("probe.ready"), 1)
        page.locator(selector).fill("test")
        page.locator(chat).first.wait_for()
        assert page.locator(selector).input_value() == "test"
        assert not errors, errors
        assets = {}
        for url, response in list(scripts.items()):
            assert url.startswith(base+"/") and response.ok
            data = response.body()
            assets[urlsplit(url).path] = {"sha256": sha256(data).hexdigest(), "gzip": len(gzip.compress(data, mtime=0))}
        return elapsed, assets
    finally:
        context.close()


def heap(page, cdp):
    page.evaluate(FRAMES)
    cdp.send("HeapProfiler.collectGarbage")
    counts = cdp.send("Memory.getDOMCounters")
    return {"heap_mib": round(cdp.send("Runtime.getHeapUsage")["usedSize"]/2**20, 2), **counts}


def profile(browser, base, backend, name):
    context, page, errors = new_page(browser)
    try:
        cdp = context.new_cdp_session(page)
        path, selector, chat, transcript = CLIENTS[name]
        assert page.goto(base+path).ok
        page.wait_for_function("!!probe.ready")
        page.locator(chat).first.wait_for()
        draft = page.locator(selector)
        def switch(index):
            # Click the actual sidebar row and wait for this chat's latest answer.
            row = page.locator(chat).filter(has_text=title(index))
            row.wait_for()
            t = row.evaluate("node=>{const start=performance.now();node.click();return start}")
            marker = f"{SEED}-{index}-{TURN_COUNT-1 if not index else 24}"
            page.wait_for_function("([selector,marker])=>document.querySelector(selector).textContent.includes(marker)",
                                   arg=[transcript, marker])
            page.evaluate(FRAMES)
            return round(page.evaluate("performance.now()")-t, 1)

        switch(10)
        page.wait_for_timeout(250)
        counts = [heap(page, cdp)]
        times = []
        for i in range(20):
            times.append(switch(i % 10 + 1))
            if (i+1) % 10 == 0:
                page.wait_for_timeout(250)
                counts.append(heap(page, cdp))
        print(name, "heap/listeners", counts, flush=True)
        start = page.evaluate("performance.now()")
        opening = switch(0)
        print(name, "500 turns opened in", opening, "ms", flush=True)
        await_send = page.evaluate("performance.now()")
        draft.fill("Start the sample stream")
        draft.press("Enter")
        page.wait_for_function("sel => document.querySelector(sel).textContent.includes('begin-sample')", arg=transcript)
        page.evaluate("probe.phase='typing'")
        draft.focus()
        begin = backend.runtime.llm.count
        page.keyboard.type("x"*KEYS, delay=12)
        page.wait_for_function("probe.keys.length===100")
        end = backend.runtime.llm.count
        typed = page.evaluate("performance.now()")
        assert 0 < begin < end < CHUNKS, f"Input overlapped only part of the stream: {begin}..{end}"
        assert draft.input_value() == "x"*KEYS
        page.wait_for_function("sel => document.querySelector(sel).textContent.includes('end-sample')", arg=transcript)
        page.wait_for_timeout(750)
        page.evaluate(FRAMES)
        probe = page.evaluate("window.probe")
        assert len(probe["keys"]) == KEYS and min(probe["keys"]) >= 0
        assert probe["requests"] == 1 and probe["readers"] == 1, probe
        assert not errors, errors
        def tasks(a, b=float("inf")):
            return [v for t,v in probe["tasks"] if a <= t < b]
        result = {"switch_ms": stats(times), "memory": counts, "open_ms": opening,
                  "long_tasks_ms": {"switching": tasks(0,start), "open": tasks(start,await_send),
                                    "send_and_type": tasks(await_send,typed), "finish": tasks(typed)},
                  "input_ms": stats(probe["keys"]), "input_samples": [round(x,1) for x in probe["keys"]],
                  "stream_at_input": [begin,end], "readers":probe["readers"]}
        print(name, "input", result["input_ms"], "tasks", result["long_tasks_ms"], flush=True)
        return result
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="one cold start for a diagnostic run")
    parser.add_argument("--client", choices=CLIENTS, help="profile just one client")
    parser.add_argument("--output", type=Path, default=Path("test-results/performance.json"))
    args = parser.parse_args()
    clients = [args.client] if args.client else list(CLIENTS)
    results = {"seed":SEED, "turns":TURN_COUNT, "tokens_per_second":RATE, "stream_chunks":CHUNKS,
               "cpu":platform.processor(), "logical_cores":psutil.cpu_count(),
               "ram_gib":round(psutil.virtual_memory().total/2**30,1), "os":platform.platform()}
    with tempfile.TemporaryDirectory(prefix=".perf-", dir=ROOT / "tests") as directory:
        backend, model = isolated_backend(Path(directory).resolve(), None)
        backend.Llama = PacedModel
        backend.runtime.load({"model_path":str(model), "context_size":65536, "gpu_layers":0, "threads":2}, remember=True)
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge" if os.name=="nt" else None, headless=True)
            try:
                results["browser"] = browser.version
                for i in range(1 if args.quick else 10):
                    for name in clients if i%2==0 else clients[::-1]:
                        value, assets = cold(browser, base, name, i==0)
                        entry = results.setdefault(name, {"cold_samples":[]})
                        if assets:
                            entry["scripts"] = assets
                            entry["js_kib_gzip"] = round(sum(v["gzip"] for v in assets.values())/1024, 1)
                        entry["cold_samples"].append(value)
                        entry["cold_ms"] = stats(entry["cold_samples"])
                for name in clients:
                    print(name, "cold", results[name]["cold_ms"], "gzip KiB", results[name]["js_kib_gzip"], flush=True)
                    seed(backend)
                    results[name].update(profile(browser, base, backend, name))
            finally:
                browser.close()
    args.output.parent.mkdir(exist_ok=True,parents=True)
    args.output.write_text(json.dumps(results,indent=2)+"\n", encoding="utf-8")
    print("Saved", args.output)


if __name__ == "__main__":
    main()
