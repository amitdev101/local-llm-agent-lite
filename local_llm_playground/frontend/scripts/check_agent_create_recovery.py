"""Exercise recovery after an approved blank-file create and a failed Agent run."""
import json
import os
from pathlib import Path
import tempfile

from check_agent import DESKTOP, modes
from check_coding import draft
from check_live import ROOT, button, expect, isolated_backend, load_model, serve, sync_playwright

TASK = 'Create an empty notes.txt, then continue.'
NEW_DRAFT = 'Keep this separate draft'


class CreateThenFailModel:
    metadata = {"template_thinking_supported": True}

    def __init__(self, **kwargs):
        self.invalid_calls = 0

    def tokenize(self, data):
        return range((len(data) + 3) // 4)

    def create_chat_completion(self, messages, **kwargs):
        observations = [m['content'] for m in messages if '<OBSERVATION' in m['content']]
        if observations:
            self.invalid_calls += 1
            text = '{"name":'
        else:
            text = json.dumps({'name': 'edit_file', 'arguments': {
                'operation': 'create', 'path': 'notes.txt', 'content': ''}})
        yield {'choices': [{'delta': {'content': text}}]}

    def close(self):
        pass


def main():
    with tempfile.TemporaryDirectory(dir=ROOT / 'tests', prefix='.agent-create-recovery-ui-') as tmp:
        project = Path(tmp).resolve()
        backend, model = isolated_backend(project, None)
        backend.Llama = CreateThenFailModel
        folder = project / 'sample'
        folder.mkdir()
        notes = folder / 'notes.txt'
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel='msedge' if os.name == 'nt' else None, headless=True)
            context = browser.new_context(viewport=DESKTOP, reduced_motion='reduce', service_workers='block')
            page = context.new_page()
            page.set_default_timeout(15000)
            try:
                page.goto(base + '/frontend/')
                load_model(page, model)
                modes(page).select_option('agent')
                button(page, 'Add').click()
                button(page, 'Workspace').click()
                dialog = page.get_by_role('dialog')
                dialog.get_by_role('textbox', name='Workspace folder').fill(str(folder))
                button(dialog, 'Check folder').click()
                dialog.get_by_role('checkbox', name='Review file edits').check()
                button(dialog, 'Use workspace').click()
                draft(page).fill(TASK)
                with page.expect_response('**/agent/runs') as run:
                    draft(page).press('Enter')
                assert run.value.ok
                preview = page.get_by_role('region', name='Complete action preview')
                expect(preview).to_contain_text('notes.txt')
                assert not notes.exists()
                with page.expect_response('**/agent/runs/*/decisions') as decision:
                    button(page, 'Approve once').click()
                assert decision.value.ok and decision.value.request.post_data_json['approved'] is True
                expect(button(page, 'Stop reply')).to_be_hidden(timeout=15000)
                chat_id = page.url.split('#')[-1]
                answer = backend.chat_view(chat_id)['messages'][-1]
                assert answer['status'] == 'error', answer
                assert 'notes.txt' in answer.get('error', ''), answer
                assert backend.runtime.llm.invalid_calls == 2
                assert 'valid response' in answer['error']
                assert [(a['name'], a['status']) for a in answer['tool_activity']].count(('edit_file', 'OK')) == 1
                expect(page.locator('.transcript .assistant .interruption').last).to_contain_text('notes.txt')
                expect(draft(page)).to_have_value('')
                button(page, 'Review changes').click()
                dialog = page.get_by_role('dialog')
                expect(dialog.get_by_role('listitem')).to_contain_text('notes.txt')
                # Close recovery without resuming or undoing, then preserve a new draft across reload.
                page.keyboard.press('Escape')
                draft(page).fill(NEW_DRAFT)
                page.reload()
                expect(page.locator('.transcript .assistant .interruption').last).to_contain_text('notes.txt')
                expect(draft(page)).to_have_value(NEW_DRAFT)
                button(page, 'Review changes').click()
                dialog = page.get_by_role('dialog')
                expect(button(dialog, 'Review and resume')).to_be_hidden()
                expect(button(dialog, 'Workspace settings')).to_be_visible()
                assert notes.read_bytes() == b'' and list(folder.iterdir()) == [notes]
                saved = backend.chat_view(chat_id)['messages'][-1]
                assert saved['status'] == 'error' and 'notes.txt' in saved.get('error', '')
                assert [(a['name'], a['status']) for a in saved['tool_activity']].count(('edit_file', 'OK')) == 1
                assert saved['run_id'] == answer['run_id'] and backend.runtime.llm.invalid_calls == 2
                print('PASS blank create stays recorded after failure and reload. New draft preserved.')
            finally:
                context.close()
                browser.close()


if __name__ == '__main__':
    main()
