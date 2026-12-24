import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from pathlib import Path

from local_llm_playground.tests.test_agent_runtime import Runtime, run_agent
from single_model_agent.agent import RunState
from single_model_agent.tools import Workspace


EDIT = '{"name":"edit_file","arguments":{"operation":"patch","path":"code.py","old_text":"value = 1","new_text":"value = 2"}}'
CHECK = '{"name":"run_check","arguments":{"kind":"lint"}}'
FINISH = '{"name":"finish","arguments":{"message":"Done"}}'


class ReviewControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'project'
        self.root.mkdir()
        self.file = self.root / 'code.py'
        self.file.write_text('value = 1\n', encoding='utf-8')
        self.events = []

    def run_script(self, action, **kwargs):
        return run_agent(Runtime([action, FINISH, FINISH]), Workspace(self.root), 'Update project',
                         data_dir=Path(self.temp.name) / 'data', run_id='review-test',
                         observer=self.events.append, **kwargs)

    def test_missing_denied_and_nonliteral_decisions_do_not_edit(self):
        for decision in (None, False, 1):
            with self.subTest(decision=decision):
                review = None if decision is None else lambda proposal: decision
                self.run_script(EDIT, allow_edits=True, review=review)
                self.assertEqual(self.file.read_text(), 'value = 1\n')

    def test_wrong_capability_never_calls_review(self):
        calls = []
        self.run_script(EDIT, allow_checks=True, review=lambda proposal: calls.append(proposal) or True)
        self.assertEqual(calls, [])
        self.assertEqual(self.file.read_text(), 'value = 1\n')

    def test_cancel_during_review_never_edits(self):
        cancel = threading.Event()
        def review(proposal):
            cancel.set()
            return True
        result = self.run_script(EDIT, allow_edits=True, review=review, cancel_event=cancel)
        self.assertEqual(result.state, RunState.INTERRUPTED)
        self.assertEqual(self.file.read_text(), 'value = 1\n')

    def test_verified_edit_survives_stop_before_delivery(self):
        cancel = threading.Event()
        effects = []
        def verified(action_id, target, checkpoint_id):
            effects.append((action_id, target, checkpoint_id))
            cancel.set()
        result = self.run_script(EDIT, allow_edits=True, review=lambda p: True,
                                 cancel_event=cancel, on_verified_edit=verified)
        self.assertEqual(result.state, RunState.INTERRUPTED)
        self.assertEqual(result.changed_paths, ('code.py',))
        self.assertEqual(effects[0][:2], ('1', 'code.py'))
        self.assertTrue(effects[0][2].startswith('cp-'))
        self.assertEqual(self.file.read_text(), 'value = 2\n')

    def test_verified_edit_precedes_edit_log_failure(self):
        from single_model_agent.storage import EventStore
        original = EventStore.append
        effects = []
        def append(store, event, *args, **kwargs):
            if event == 'EditApplied':
                raise OSError('log failed')
            return original(store, event, *args, **kwargs)
        with patch.object(EventStore, 'append', append):
            result = self.run_script(EDIT, allow_edits=True, review=lambda p: True,
                                     on_verified_edit=lambda *effect: effects.append(effect))
        self.assertEqual(result.state, RunState.FAILED)
        self.assertEqual(result.changed_paths, ('code.py',))
        self.assertEqual(effects[0][:2], ('1', 'code.py'))

    def test_drift_after_preview_conflicts(self):
        def review(proposal):
            self.file.write_text('external = 3\n', encoding='utf-8')
            return True
        self.run_script(EDIT, allow_edits=True, review=review)
        self.assertEqual(self.file.read_text(), 'external = 3\n')
        self.assertTrue(any(e.get('status') == 'CONFLICT' for e in self.events))

    def test_review_wait_pauses_deadline(self):
        def review(proposal):
            time.sleep(1.25)
            return True
        result = self.run_script(EDIT, allow_edits=True, review=review, deadline_seconds=1)
        self.assertEqual(result.state, RunState.COMPLETED, result.message)
        self.assertEqual(self.file.read_text(), 'value = 2\n')
        self.assertTrue(any(e.get('status') == 'OK' for e in self.events))

    def test_lint_success_and_failure_are_visible(self):
        for content, expected in [('value = 1\n', 'OK'), ('def broken(:\n', 'FAILED')]:
            with self.subTest(expected=expected):
                self.file.write_text(content, encoding='utf-8')
                self.events.clear()
                proposals = []
                self.run_script(CHECK, allow_checks=True, review=lambda p: proposals.append(p) or True)
                self.assertEqual(len(proposals), 1)
                final = [e for e in self.events if e.get('name') == 'run_check' and e.get('status') != 'running']
                self.assertTrue(final, self.events)
                self.assertEqual(final[-1]['status'], expected)
                self.assertTrue(final[-1].get('output'))


if __name__ == '__main__':
    unittest.main()
