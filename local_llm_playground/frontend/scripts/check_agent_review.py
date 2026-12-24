"""Exercise reviewed file creation, patching and compilation in a disposable project."""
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
CREATE = 'create a python helloworld.py file'
TASK = ('Read parser.py, then use edit_file with operation patch to change "value = 1" to "value = 2". '
        'Keep the line ending. After the patch succeeds, run_check with kind lint once, then summarize.')


class ReviewModel:
    def __init__(self, **kwargs):
        pass

    def tokenize(self, data):
        return range((len(data) + 3) // 4)

    def create_chat_completion(self, messages, **kwargs):
        observations = [m['content'] for m in messages if '<OBSERVATION' in m['content']]
        if any(m['content'] == CREATE for m in messages):
            text = ('FINAL: Created helloworld.py.' if observations else
                    json.dumps({"name": "edit_file", "arguments": {"operation": "create",
                        "path": "helloworld.py", "content": 'print("Hello, World!")\n'}}))
        elif not observations:
            text = 'ACTION: read_file\npath: parser.py'
        elif not any('tool="edit_file"' in item for item in observations):
            text = json.dumps({"name": "edit_file", "arguments": {"operation": "patch", "path": "parser.py",
                                                                  "old_text": "value = 1", "new_text": "value = 2"}})
        elif any('tool="edit_file" status="DECLINED"' in item for item in observations):
            text = 'FINAL: The proposed edit was declined.'
        elif not any('tool="run_check"' in item for item in observations):
            text = 'ACTION: run_check\nkind: lint'
        else:
            text = 'FINAL: Updated parser.py and ran the lint check.'
        yield {'choices': [{'delta': {'content': text}}]}

    def close(self):
        pass


def check_create(page, backend, project, calls, screenshots):
    folder = project / 'workspaceLLM'
    target = folder / 'helloworld.py'
    modes(page).select_option('agent')
    button(page, 'Add').click()
    button(page, 'Workspace').click()
    dialog = page.get_by_role('dialog')
    expect(dialog.get_by_role('textbox', name='Workspace folder')).to_have_value(str(folder))
    button(dialog, 'Use workspace').click()
    draft(page).fill(CREATE)
    draft(page).press('Enter')
    expect(button(page, 'Open workspace')).to_be_visible()
    expect(button(page, 'Send read-only')).to_be_visible()
    expect(draft(page)).to_have_value(CREATE)
    assert not any(url.endswith(('/agent/grants', '/agent/runs')) for url in calls)
    assert folder.is_dir() and not target.exists()
    if screenshots:
        (ROOT / 'frontend/test-results').mkdir(exist_ok=True)
        page.screenshot(path=ROOT / 'frontend/test-results/agent-create-hint.png')
    print('PASS read-only create keeps the draft and requests no grant or inference')
    button(page, 'Open workspace').click()
    edits = dialog.get_by_role('checkbox', name='Review file edits')
    expect(edits).not_to_be_checked()
    edits.check()
    expect(dialog.get_by_role('checkbox', name='Review project checks')).not_to_be_checked()
    button(dialog, 'Use workspace').click()
    expect(draft(page)).to_have_value(CREATE)
    with page.expect_response('**/agent/grants') as grant:
        draft(page).press('Enter')
    flags = grant.value.request.post_data_json
    assert flags['allow_edits'] and not flags['allow_checks']
    preview = page.get_by_role('region', name='Complete action preview')
    finished = page.locator('.transcript .assistant .interruption, .transcript .assistant .prose').last
    expect(preview.or_(finished).first).to_be_visible(timeout=135000)
    assert preview.is_visible(), finished.inner_text()
    content = preview.inner_text()
    assert content.startswith('Target: helloworld.py\nOperation: create\n'), content[:400]
    assert all(value in content.lower() for value in ('print(', 'hello', 'world')), content[:400]
    assert not target.exists()
    if screenshots:
        page.screenshot(path=ROOT / 'frontend/test-results/agent-create-review.png')
    button(page, 'Approve once').click()
    expect(button(page, 'Stop reply')).to_be_hidden(timeout=130000)
    result = backend.chat_view(page.url.split('#')[-1])['messages'][-1]
    actions = [(item['name'], item['status']) for item in result['tool_activity']]
    assert result['status'] == 'complete', (result.get('error'), actions)
    assert actions.count(('edit_file', 'OK')) == 1
    log_root = project / 'single_model_agent/single_model_agent_data/logs'
    logs = list(log_root.glob(f"*/*-agent-{result['run_id']}.log.txt"))
    assert len(logs) == 1, logs
    timeline = logs[0].read_text(encoding='utf-8')
    assert '[RunCompleted]' in timeline and '[EditApplied]' in timeline and CREATE not in timeline
    events = logs[0].with_name(logs[0].name.removesuffix('.log.txt') + '.jsonl')
    assert events.read_bytes() == (backend.DATA / "agent/runs" / (result["run_id"] + ".jsonl")).read_bytes()
    assert not (backend.DATA / "agent/logs").exists()
    print('PASS timestamped backend logs and stable recovery records', logs[0].relative_to(log_root))
    actual = target.read_text(encoding='utf-8')
    assert all(value in actual.lower() for value in ('print(', 'hello', 'world'))
    print('PASS approved create in workspaceLLM', actions, repr(actual[:120]))

    # Even a checks-enabled workspace must send no action permissions when
    # the user explicitly chooses the read-only path for this prompt.
    page.reload()
    page.set_viewport_size({'width': 320, 'height': 740})
    modes(page).select_option('agent')
    button(page, 'Add').click()
    button(page, 'Workspace').click()
    dialog.get_by_role('checkbox', name='Review project checks').check()
    button(dialog, 'Use workspace').click()
    draft(page).fill('Create a second file named example.py')
    button(page, 'Send').click()
    hint = page.locator('.edit-hint')
    expect(hint).to_be_visible()
    assert hint.evaluate('el => el.scrollWidth <= el.clientWidth + 1')
    expect(button(page, 'Send read-only')).to_be_in_viewport(ratio=1)
    if screenshots:
        page.screenshot(path=ROOT / 'frontend/test-results/agent-create-hint-mobile.png')
    page.route('**/agent/grants', lambda route: route.fulfill(status=403, json={'detail': 'Grant test'}))
    with page.expect_request('**/agent/grants') as request:
        button(page, 'Send read-only').click()
    flags = request.value.post_data_json
    assert not flags.get('allow_edits') and not flags.get('allow_checks')
    expect(hint).to_be_hidden()
    print('PASS mobile hint and one-time read-only request without edit or check grants')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshots', action='store_true')
    parser.add_argument('--create', action='store_true', help='Test a create request in an empty workspace')
    parser.add_argument('--gguf', type=Path, help='Use a local model for the approved actions')
    args = parser.parse_args()
    if args.gguf and (not args.gguf.is_file() or args.gguf.suffix.lower() != '.gguf'):
        parser.error('Choose a local .gguf file')
    with tempfile.TemporaryDirectory(dir=ROOT / 'tests', prefix='.agent-review-ui-') as tmp:
        project = Path(tmp).resolve()
        backend, model = isolated_backend(project, args.gguf)
        if not args.gguf:
            backend.Llama = ReviewModel
        folder = project / 'sample'
        folder.mkdir()
        target = folder / 'parser.py'
        target.write_text(BEFORE, encoding='utf-8')
        with serve(backend) as base, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel='msedge' if os.name == 'nt' else None, headless=True)
            context = browser.new_context(viewport=DESKTOP, reduced_motion='reduce', service_workers='block')
            page = context.new_page()
            page.set_default_timeout(15000)
            calls = []
            page.on('request', lambda req: calls.append(req.url) if req.method == 'POST' else None)
            try:
                page.goto(base + '/frontend/')
                load_model(page, model)
                worker = backend.runtime.llm
                if args.create:
                    check_create(page, backend, project, calls, args.screenshots)
                    return
                modes(page).select_option('agent')
                button(page, 'Add').click()
                button(page, 'Workspace').click()
                dialog = page.get_by_role('dialog')
                dialog.get_by_role('textbox', name='Workspace folder').fill(str(folder))
                button(dialog, 'Check folder').click()
                dialog.get_by_role('checkbox', name='Review file edits').check()
                dialog.get_by_role('checkbox', name='Review project checks').check()
                button(dialog, 'Use workspace').click()
                draft(page).fill(TASK)
                with page.expect_response('**/agent/runs') as run:
                    draft(page).press('Enter')
                assert run.value.ok
                preview = page.get_by_role('region', name='Complete action preview')
                finished = page.locator('.transcript .assistant .interruption, .transcript .assistant .prose').last
                expect(preview.or_(finished).first).to_be_visible(timeout=135000 if args.gguf else 10000)
                expect(preview).to_contain_text('value = 1')
                proposal = preview.inner_text().splitlines()
                assert proposal[:2] == ['Target: parser.py', 'Operation: patch']
                assert proposal[-3:] == ['@@ -1 +1 @@', '-' + json.dumps(BEFORE.replace('\n', os.linesep)),
                                         '+' + json.dumps(AFTER.replace('\n', os.linesep))]
                if args.screenshots:
                    (ROOT / 'frontend/test-results').mkdir(exist_ok=True)
                    page.screenshot(path=ROOT / 'frontend/test-results/agent-review-edit.png')
                assert target.read_text(encoding='utf-8') == BEFORE
                with page.expect_response('**/agent/runs/*/decisions') as first:
                    button(page, 'Approve once').click()
                assert first.value.ok and first.value.request.post_data_json['approved'] is True
                expect(preview.filter(has_text='Profile: python.compile').or_(finished).first).to_be_visible(timeout=135000 if args.gguf else 10000)
                expect(preview).to_contain_text('Profile: python.compile')
                assert preview.inner_text().startswith('Profile: python.compile\nCheck: lint\nMode: python_compile\n')
                if args.screenshots:
                    page.screenshot(path=ROOT / 'frontend/test-results/agent-review-check.png')
                expect(page.get_by_text('Project checks run code on your host and may have effects outside this workspace.')).to_be_visible()
                assert target.read_bytes() == AFTER.replace('\n', os.linesep).encode()
                with page.expect_response('**/agent/runs/*/decisions') as second:
                    button(page, 'Approve once').click()
                assert second.value.ok and second.value.request.post_data_json['approved'] is True
                expect(button(page, 'Stop reply')).to_be_hidden(timeout=120000)
                assert backend.runtime.llm is worker
                chat_id = page.url.split('#')[-1]
                answer = backend.chat_view(chat_id)["messages"][-1]
                assert answer["status"] == "complete", answer.get("error")
                assert [(item["name"], item["status"]) for item in answer["tool_activity"]] == [
                    ("read_file", "OK"), ("edit_file", "OK"), ("run_check", "OK")]
                saved = json.dumps(backend.read_events(chat_id))
                storage = page.evaluate('JSON.stringify([localStorage, sessionStorage])')
                for response in (first.value, second.value):
                    token = response.request.post_data_json['control_token']
                    assert token not in saved and token not in storage
                assert not any('/tool-approval/' in url or '/tool-undo/' in url for url in calls)
                page.reload()
                expect(page.locator('.transcript .assistant .prose').last).to_be_visible()
                print('PASS Agent edit and lint review, worker reuse and reload')
                if args.gguf:
                    return

                # Reload drops the workspace grant and its opt-ins. Reconnect and
                # start another run against a reset disposable file on mobile.
                target.write_text(BEFORE, encoding='utf-8')
                page.set_viewport_size({'width': 320, 'height': 740})
                modes(page).select_option('agent')
                button(page, 'Add').click()
                button(page, 'Workspace').click()
                dialog.get_by_role('textbox', name='Workspace folder').fill(str(folder))
                with page.expect_response('**/workspace-tools/folder'):
                    button(dialog, 'Check folder').click()
                edits = dialog.get_by_role('checkbox', name='Review file edits')
                checks = dialog.get_by_role('checkbox', name='Review project checks')
                expect(edits).not_to_be_checked()
                expect(checks).not_to_be_checked()
                edits.check()
                button(dialog, 'Use workspace').click()
                draft(page).fill(TASK)
                with page.expect_response('**/agent/runs') as decline_run:
                    draft(page).press('Enter')
                assert decline_run.value.ok
                expect(preview).to_contain_text('value = 2')
                expect(button(page, 'Approve once')).to_be_visible()
                if args.screenshots:
                    (ROOT / 'frontend/test-results').mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=ROOT / 'frontend/test-results/agent-review-mobile.png')
                decisions_before = len([url for url in calls if url.endswith('/decisions')])
                button(page, 'Approve once').focus()
                page.keyboard.press('Enter')
                expect(button(page, 'Approve once')).to_be_visible()
                assert target.read_text(encoding='utf-8') == BEFORE
                assert len([url for url in calls if url.endswith('/decisions')]) == decisions_before
                button(page, 'Back to chat').click()
                expect(page.get_by_text('Waiting for your decision')).to_be_visible()
                assert target.read_text(encoding='utf-8') == BEFORE
                assert len([url for url in calls if url.endswith('/decisions')]) == decisions_before
                button(page, 'Review action').click()
                expect(preview).to_contain_text('value = 2')
                button(page, 'Back to chat').click()
                button(page, 'Raw logs').click()
                logs = page.get_by_role('dialog', name='Raw logs', exact=True)
                expect(logs).to_contain_text('Waiting for approval')
                logs.get_by_role('button', name='Approval needed', exact=False).click()
                expect(preview).to_contain_text('value = 2')
                assert len([url for url in calls if url.endswith('/decisions')]) == decisions_before
                with page.expect_response('**/agent/runs/*/decisions') as decline:
                    button(page, 'Decline').click()
                assert decline.value.ok and decline.value.request.post_data_json['approved'] is False
                expect(button(page, 'Stop reply')).to_be_hidden(timeout=120000)
                assert target.read_text(encoding='utf-8') == BEFORE
                assert len([url for url in calls if url.endswith('/decisions')]) == decisions_before + 1
                button(page, 'Back to chat').click()
                button(page, 'Raw logs').click()
                expect(logs).to_contain_text('did not receive approval')
                assert decline.value.request.post_data_json['control_token'] not in logs.inner_text()
                assert backend.runtime.llm is worker
                print('PASS mobile review stays pending on Enter and close, then declines without writing')
            finally:
                context.close()
                browser.close()


if __name__ == '__main__':
    main()
