"""Exercise interrupted Agent recovery, resume and undo in a disposable workspace."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from check_agent import DESKTOP, modes
from check_coding import draft
from check_live import ROOT, button, expect, isolated_backend, load_model, serve, sync_playwright

BEFORE = 'value = 1\n'
AFTER = 'value = 2\n'
TASK = 'Change value = 1 to value = 2 in first.py and second.py using edit_file patches.'


class RecoveryModel:
    calls = []

    def __init__(self, **kwargs):
        pass

    def tokenize(self, data):
        return range((len(data) + 3) // 4)

    def create_chat_completion(self, messages, **kwargs):
        self.calls.append(messages)
        observations = [m['content'] for m in messages if '<OBSERVATION' in m['content']]
        resumed = any('Previous run edits' in m['content'] for m in messages if m['role'] == 'system')
        if resumed and observations:
            text = 'FINAL: Both files are updated.'
        else:
            target = 'second.py' if resumed or observations else 'first.py'
            text = json.dumps({'name': 'edit_file', 'arguments': {'operation': 'patch', 'path': target,
                              'old_text': 'value = 1', 'new_text': 'value = 2'}})
        yield {'choices': [{'delta': {'content': text}}]}

    def close(self):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshots', action='store_true')
    args = parser.parse_args()
    def capture(dialog, name):
        if args.screenshots:
            output = ROOT / 'frontend/test-results'
            output.mkdir(exist_ok=True)
            dialog.screenshot(path=output / f'agent-recovery-{name}.png')

    RecoveryModel.calls = []
    with tempfile.TemporaryDirectory(dir=ROOT / 'tests', prefix='.agent-recovery-ui-') as tmp:
        project = Path(tmp).resolve()
        backend, model = isolated_backend(project, None)
        backend.Llama = RecoveryModel
        folder = project / 'sample'
        folder.mkdir()
        first, second = folder / 'first.py', folder / 'second.py'
        first.write_text(BEFORE, encoding='utf-8')
        second.write_text(BEFORE, encoding='utf-8')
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
                with page.expect_response('**/agent/runs') as initial:
                    draft(page).press('Enter')
                assert initial.value.ok
                preview = page.get_by_role('region', name='Complete action preview')
                expect(preview).to_contain_text('first.py')
                button(page, 'Approve once').click()
                expect(preview).to_contain_text('second.py')
                assert first.read_text(encoding='utf-8') == AFTER
                assert second.read_text(encoding='utf-8') == BEFORE
                back = button(page, 'Back to chat')
                if back.is_visible():
                    back.click()
                draft(page).fill('Keep this separate draft')
                button(page, 'Stop reply').click()
                expect(button(page, 'Stop reply')).to_be_hidden(timeout=15000)
                expect(draft(page)).to_have_value('Keep this separate draft')
                saved = page.locator('.transcript .assistant .interruption').filter(has_text='Saved first.py.')
                expect(saved).to_have_count(1)
                expect(saved).to_be_visible()
                page.reload()
                expect(button(page, 'Workspace access')).to_be_hidden()
                expect(saved).to_have_count(1)
                expect(saved).to_be_visible()
                expect(draft(page)).to_have_value('Keep this separate draft')
                button(page, 'Review changes').click()
                dialog = page.get_by_role('dialog')
                expect(button(dialog, 'Review and resume')).to_be_hidden()
                button(dialog, 'Workspace settings').click()
                edits = dialog.get_by_role('checkbox', name='Review file edits')
                expect(edits).not_to_be_checked()
                edits.check()
                button(dialog, 'Use workspace').click()
                expect(button(dialog, 'Review and resume')).to_be_enabled()
                expect(dialog.get_by_role('listitem')).to_contain_text('first.py')
                capture(dialog, 'resume')
                with page.expect_response('**/agent/runs') as resumed:
                    button(dialog, 'Review and resume').click()
                assert resumed.value.ok
                body = resumed.value.request.post_data_json
                assert body['task'] == TASK and body['resume_from'] and body['recovery_version']
                expect(preview).to_contain_text('second.py')
                assert first.read_text(encoding='utf-8') == AFTER
                assert second.read_text(encoding='utf-8') == BEFORE
                notes = [m['content'] for call in RecoveryModel.calls for m in call
                         if m['role'] == 'system' and 'Previous run edits' in m['content']]
                assert any('first.py' in note for note in notes), notes
                button(page, 'Approve once').click()
                expect(button(page, 'Stop reply')).to_be_hidden(timeout=15000)
                assert first.read_text(encoding='utf-8') == AFTER
                assert second.read_text(encoding='utf-8') == AFTER
                expect(draft(page)).to_have_value('Keep this separate draft')
                page.set_viewport_size({'width': 320, 'height': 740})
                button(page, 'Review changes').click()
                dialog = page.get_by_role('dialog')
                button(dialog, 'Undo latest edit').click()
                expect(dialog).to_contain_text('second.py')
                assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth + 1')
                capture(dialog, 'undo')
                with page.expect_response('**/undo') as undone:
                    button(dialog, 'Confirm undo').click()
                assert undone.value.ok
                assert first.read_text(encoding='utf-8') == AFTER
                assert second.read_text(encoding='utf-8') == BEFORE
                expect(dialog.get_by_role('listitem').last).to_contain_text('Undone')
                assert len(RecoveryModel.calls) == 4
                print('PASS interrupted Agent recovery, resume and undo')
            finally:
                context.close()
                browser.close()


if __name__ == '__main__':
    main()
