"""Browser regression for Stage 6B V5, using only disposable projects and a scripted model."""
import json
import os
from pathlib import Path
import re
import tempfile

from check_agent import DESKTOP, modes
from check_agent_unread_line import SOURCE, TASK
from check_coding import authorize, draft
from check_live import ROOT, button, expect, isolated_backend, load_model, serve, sync_playwright


class LineModel:
    metadata = {"template_thinking_supported": True}
    line = 1
    proposed = "E999"
    style = "FINAL"

    def __init__(self, **kwargs):
        self.calls = 0

    def tokenize(self, data):
        return range((len(data) + 3) // 4)

    def create_chat_completion(self, messages, **kwargs):
        self.calls += 1
        if self.calls == 1:
            text = f"ACTION: read_file\npath: answer.txt\nstart_line: {self.line}\nend_line: {self.line}"
        else:
            answer = f"Line 201 is {self.proposed} [E1]."
            text = ("FINAL: " + answer if self.style == "FINAL" else
                    json.dumps({"name": "finish", "arguments": {"message": answer}}))
        yield {"choices": [{"delta": {"content": text}}]}

    def close(self):
        pass


def run_case(browser, style, line, proposed, scenario="targeted"):
    with tempfile.TemporaryDirectory(dir=ROOT / "tests", prefix=".agent-line-ui-") as tmp:
        project = Path(tmp).resolve()
        folder = project / "sample"
        folder.mkdir()
        source_bytes = (b"error_code=E731\n" + b"\n" * 199 +
                        "error_code=  café=[E9] ```  \n".encode("utf-8") if scenario == "literal" else SOURCE)
        (folder / "answer.txt").write_bytes(source_bytes)
        backend, model = isolated_backend(project, None)
        LineModel.style, LineModel.line, LineModel.proposed = style, line, proposed
        backend.Llama = LineModel
        with serve(backend) as base:
            context = browser.new_context(viewport=DESKTOP, reduced_motion="reduce", service_workers="block")
            page = context.new_page()
            page.set_default_timeout(15000)
            page.add_init_script("Object.defineProperty(navigator, 'clipboard', {value: {writeText: async text => { window.copied = text }}})")
            try:
                page.goto(base + "/frontend/")
                load_model(page, model)
                authorize(page, folder)
                modes(page).select_option("agent")
                task = (TASK if scenario == "targeted" else
                        "What exact error_code is on line 301 of answer.txt? Cite the line." if scenario == "missing" else
                        "Read answer.txt and report the code." if scenario == "general" else
                        "Report both conflicting values of error_code on lines 1 and 201 of answer.txt." if scenario == "conflict" else TASK)
                draft(page).fill(task)
                with page.expect_response("**/agent/runs") as run:
                    draft(page).press("Enter")
                expect(button(page, "Stop reply")).to_be_hidden(timeout=15000)
                events = [json.loads(x) for x in run.value.body().splitlines() if x]
                saved = backend.chat_view(page.url.split("#")[-1])["messages"][-1]
                live = page.locator(".transcript .assistant").last.inner_text()
                terminal = events[-1]
                if scenario == "targeted":
                    assert saved["status"] == "complete" and terminal["type"] == "done", (saved, terminal)
                    assert set(re.findall(r"\bE\d{3}\b", saved["content"])) == {"E856"}, saved
                    assert "E856" in live and "E999" not in live, live
                    assert terminal["answer"] == saved["content"], (terminal, saved)
                    assert backend.runtime.llm.calls == 1, backend.runtime.llm.calls
                    refs = saved["references"]
                    assert any(ref["path"] == "answer.txt" and ref["start_line"] <= 201 <= ref["end_line"]
                               for ref in refs), refs
                    if line == 1:
                        assert any(ref["id"] == "E2" and ref["start_line"] <= 201 <= ref["end_line"]
                                   for ref in refs), refs
                    source = page.locator(".transcript").get_by_role("button", name=re.compile(r"answer\.txt")).last
                    source.click()
                    activity = page.get_by_role("region", name="Tool activity")
                    expect(activity.locator("pre").filter(has_text="E856")).to_be_visible()
                    button(activity, "Back to chat").click()
                    button(page.locator(".transcript .assistant").last, "Copy answer").click()
                    assert page.evaluate("window.copied") == saved["content"]
                elif scenario in ("conflict", "literal"):
                    assert saved["status"] == "complete" and terminal["type"] == "done", (saved, terminal)
                    assert terminal["answer"] == saved["content"]
                    assert backend.runtime.llm.calls == 1
                    refs = saved["references"]
                    if scenario == "conflict":
                        assert len(refs) == 2 and {r["id"] for r in refs} == {"E1", "E2"}, refs
                        for ref_id, line_number, value in (("E1", 1, "E731"), ("E2", 201, "E856")):
                            ref = next(r for r in refs if r["id"] == ref_id)
                            assert ref["start_line"] <= line_number <= ref["end_line"], ref
                            assert value in saved["content"] and value in live
                            sources = page.locator(".transcript .assistant .agent-source")
                            assert sources.count() == 2
                            sources.nth(0 if ref_id == "E1" else 1).click()
                            activity = page.get_by_role("region", name="Tool activity")
                            expect(activity.locator("pre").filter(has_text=value)).to_be_visible()
                            button(activity, "Back to chat").click()
                    else:
                        assert len(refs) == 1, refs
                        assert page.locator(".transcript .assistant .agent-source").count() == 1
                        assert "café=[E9] ```" in saved["content"] and "café=[E9] ```" in live
                        button(page.locator(".transcript .assistant").last, "Copy code").click()
                        assert page.evaluate("window.copied") == "  café=[E9] ```  "
                    button(page.locator(".transcript .assistant").last, "Copy answer").click()
                    assert page.evaluate("window.copied") == saved["content"]
                else:
                    if scenario == "general":
                        assert backend.runtime.llm.calls == 3, backend.runtime.llm.calls
                    assert saved["status"] != "complete" and terminal["type"] == "error", (saved, terminal)
                    assert "E999" not in live and "E856" not in live, live
                    assert "E999" not in saved.get("content", "") and "E856" not in saved.get("content", "")
                page.reload()
                reloaded = page.locator(".transcript .assistant").last.inner_text()
                if scenario == "targeted":
                    assert "E856" in reloaded and "E999" not in reloaded, reloaded
                    button(page.locator(".transcript .assistant").last, "Copy answer").click()
                    assert page.evaluate("window.copied") == saved["content"]
                elif scenario in ("conflict", "literal"):
                    for value in (("E731", "E856") if scenario == "conflict" else ("café=[E9] ```",)):
                        assert value in reloaded, reloaded
                    button(page.locator(".transcript .assistant").last, "Copy answer").click()
                    assert page.evaluate("window.copied") == saved["content"]
                else:
                    assert "E999" not in reloaded and "E856" not in reloaded, reloaded
                assert (folder / "answer.txt").read_bytes() == source_bytes
                print("PASS", scenario, style, "read", line, "proposed", proposed, "status", saved["status"], flush=True)
            finally:
                context.close()


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge" if os.name == "nt" else None, headless=True)
        try:
            for style in ("FINAL", "finish"):
                for line, proposed in ((1, "E999"), (1, "E856"), (201, "E999"), (201, "E856")):
                    run_case(browser, style, line, proposed)
                run_case(browser, style, 1, "E999", "missing")
                run_case(browser, style, 1, "E999", "general")
            run_case(browser, "FINAL", 1, "E999", "conflict")
            run_case(browser, "FINAL", 201, "E999", "literal")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
