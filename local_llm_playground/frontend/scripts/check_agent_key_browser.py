"""Stage 6B V1 browser acceptance checks with disposable projects and scripted models."""
import json
import os
from pathlib import Path
import re
import tempfile

from check_agent import DESKTOP, modes
from check_coding import authorize, draft
from check_live import ROOT, button, expect, isolated_backend, load_model, serve, sync_playwright

QUESTION = 'What is the exact error_code in answer.txt? Cite the supporting line or lines.'
ALL = 'Report all conflicting values of error_code in answer.txt. Cite the supporting lines.'
VALUES = ('E731', '[E1]', '[E9]', '  **bold** <think>literal</think>  ', '~~~', '~~~~', '  café = 東京  ')


class KeyModel:
    metadata = {'template_thinking_supported': True}
    proposed = 'E731'

    def __init__(self, **kwargs):
        self.calls = 0

    def tokenize(self, data):
        return range((len(data) + 3) // 4)

    def create_chat_completion(self, messages, **kwargs):
        self.calls += 1
        if self.calls == 1:
            text = 'ACTION: read_file\npath: answer.txt\nstart_line: 1\nend_line: 1'
        else:
            text = f'FINAL: {self.proposed} [E1]'
        yield {'choices': [{'delta': {'content': text}}]}

    def close(self):
        pass


def run_case(browser, values, lines, question, label):
    with tempfile.TemporaryDirectory(dir=ROOT / 'tests', prefix='.agent-key-ui-') as tmp:
        project = Path(tmp).resolve()
        folder = project / 'sample'
        folder.mkdir()
        rows = [''] * max(lines)
        for line, value in zip(lines, values):
            rows[line - 1] = 'error_code=' + value
        rows.insert(1, 'last_error_code=DECOY') if max(lines) == 1 else None
        source = ('\n'.join(rows) + '\n').encode('utf-8')
        (folder / 'answer.txt').write_bytes(source)
        backend, model = isolated_backend(project, None)
        KeyModel.proposed = values[0]
        backend.Llama = KeyModel
        with serve(backend) as base:
            context = browser.new_context(viewport=DESKTOP, reduced_motion='reduce', service_workers='block')
            page = context.new_page()
            page.set_default_timeout(15000)
            page.add_init_script("Object.defineProperty(navigator, 'clipboard', {value: {writeText: async text => { window.copied = text }}})")
            try:
                page.goto(base + '/frontend/')
                load_model(page, model)
                authorize(page, folder)
                modes(page).select_option('agent')
                draft(page).fill(question)
                with page.expect_response('**/agent/runs') as run:
                    draft(page).press('Enter')
                expect(button(page, 'Stop reply')).to_be_hidden(timeout=15000)
                events = [json.loads(x) for x in run.value.body().splitlines() if x]
                saved = backend.chat_view(page.url.split('#')[-1])['messages'][-1]
                terminal = events[-1]
                live = page.locator('.transcript .assistant').last
                if len(values) > 1 and question == QUESTION:
                    assert saved['status'] != 'complete' and terminal['type'] == 'error', (saved, terminal)
                    combined = saved.get('content', '') + ' ' + str(terminal)
                    assert re.search(r'conflict', combined, re.I) and re.search(r'precedence', combined, re.I), combined
                    assert not saved.get('references'), saved
                    assert not any(v in saved.get('content', '') for v in values), saved
                    page.set_viewport_size({'width': 320, 'height': 800})
                    page.reload()
                    assert not any(v in page.locator('.transcript .assistant').last.inner_text() for v in values)
                    assert (folder / 'answer.txt').read_bytes() == source
                    print('PASS', label, flush=True)
                    return
                assert saved['status'] == 'complete' and terminal['type'] == 'done', (saved, terminal)
                assert terminal['answer'] == saved['content'], (terminal, saved)
                assert backend.runtime.llm.calls == 1, backend.runtime.llm.calls
                refs = saved['references']
                for line in lines:
                    assert any(r['path'] == 'answer.txt' and r['start_line'] <= line <= r['end_line'] for r in refs), refs
                if len(values) == 1:
                    code = live.locator('pre code')
                    assert code.count() == 1 and code.inner_text() == values[0], (code.count(), code.all_inner_texts(), values)
                    button(live, 'Copy code').click()
                    assert page.evaluate('window.copied') == values[0]
                else:
                    assert all(v in saved['content'] and v in live.inner_text() for v in values), (saved, live.inner_text())
                    assert re.search(r'conflict|ambig|disagree|multiple|different', saved['content'], re.I), saved
                if len(values) > 1:
                    sources = live.locator('.agent-source')
                    assert sources.count() == len(refs), (sources.count(), refs)
                    for line, value in zip(lines, values):
                        index = next(i for i, r in enumerate(refs) if r['start_line'] <= line <= r['end_line'])
                        sources.nth(index).click()
                        activity = page.get_by_role('region', name='Tool activity')
                        expect(activity.locator('pre').filter(has_text=value)).to_be_visible()
                        button(activity, 'Back to chat').click()
                button(live, 'Copy answer').click()
                assert page.evaluate('window.copied') == saved['content']
                page.set_viewport_size({'width': 320, 'height': 800})
                page.reload()
                reloaded = page.locator('.transcript .assistant').last
                if len(values) == 1:
                    assert reloaded.locator('pre code').inner_text() == values[0]
                    button(reloaded, 'Copy code').click()
                    assert page.evaluate('window.copied') == values[0]
                else:
                    assert all(v in reloaded.inner_text() for v in values)
                if len(values) > 1:
                    assert reloaded.locator('.agent-source').count() == len(refs)
                button(reloaded, 'Copy answer').click()
                assert page.evaluate('window.copied') == saved['content']
                assert (folder / 'answer.txt').read_bytes() == source
                print('PASS', label, flush=True)
            finally:
                context.close()


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge' if os.name == 'nt' else None, headless=True)
        try:
            for i, value in enumerate(VALUES):
                run_case(browser, (value,), (1,), QUESTION, f'literal {i + 1}')
            for question in (ALL, QUESTION, QUESTION + ' If the file gives conflicting values, say so.'):
                for values, lines in ((('E731', 'E856'), (1, 3)), (('E856', 'E731'), (1, 3)), (('E731', 'E856'), (1, 201))):
                    run_case(browser, values, lines, question, f'{question[:8]} {values} {lines}')
        finally:
            browser.close()


if __name__ == '__main__':
    main()
