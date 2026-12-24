import tempfile
import unittest
import sys
import threading
from pathlib import Path
from threading import Event
from unittest.mock import patch

from single_model_agent.protocol import ToolCall
from single_model_agent.storage import DataPaths, EventStore
from single_model_agent.tools import ToolRegistry, Workspace
from single_model_agent.build_profiles import CheckPlan, PlanResolution


class ReviewToolsTests(unittest.TestCase):
    def test_registered_checks_and_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'workspace'
            root.mkdir()
            source = root / 'example.py'
            source.write_text('x = 1\n', encoding='utf-8')
            paths = DataPaths.create(Path(tmp) / 'data')
            registry = ToolRegistry(Workspace(root), paths, EventStore(paths, root, 'test'))
            call = ToolCall('run_check', {'kind': 'build'}, 'test', '')
            plan = CheckPlan('test-python', 'build', 'python_compile', root, inputs=(source,))
            with patch.object(registry, 'check_resolution', return_value=PlanResolution('READY', '', plan)):
                state = registry.action_state(call)
                self.assertIn('test-python', registry.review_preview(call, state))
                result = registry.execute(call, Event(), 'run', expected_state=state)
                self.assertEqual(result.status, 'OK')
                self.assertEqual(result.metadata['exit_code'], 0)
                source.write_text('x =\n', encoding='utf-8')
                self.assertEqual(registry.execute(call, Event(), 'run', expected_state=state).status, 'CONFLICT')
                state = registry.action_state(call)
                self.assertEqual(registry.execute(call, Event(), 'run', expected_state=state).status, 'FAILED')

    def test_subprocess_truncation_and_cancellation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'workspace'
            root.mkdir()
            paths = DataPaths.create(Path(tmp) / 'data')
            registry = ToolRegistry(Workspace(root), paths, EventStore(paths, root, 'test'))
            plan = CheckPlan('test', 'test', 'subprocess', root, (sys.executable, '-c', "print('x' * 100000)"))
            result = registry._run_subprocess(plan, Event())
            self.assertEqual(result.status, 'OK')
            self.assertTrue(result.metadata['truncated'])
            self.assertLess(len(result.content), 66000)
            cancel = Event()
            timer = threading.Timer(0.2, cancel.set)
            timer.start()
            try:
                plan = CheckPlan('test', 'test', 'subprocess', root, (sys.executable, '-c', 'import time; time.sleep(30)'))
                result = registry._run_subprocess(plan, cancel)
                self.assertEqual(result.status, 'CANCELLED')
                self.assertLess(result.metadata['duration_seconds'], 10)
            finally:
                timer.cancel()
    def test_edit_preview_and_execution_preserve_bytes_and_detect_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'workspace'
            root.mkdir()
            target = root / 'file.txt'
            target.write_bytes(b'one\r\ntwo')
            paths = DataPaths.create(Path(tmp) / 'data')
            registry = ToolRegistry(Workspace(root), paths, EventStore(paths, root, 'test'))
            call = ToolCall('edit_file', {'operation': 'patch', 'path': 'file.txt', 'old_text': 'one\r\n', 'new_text': 'new\n'}, 'test', '')
            state = registry.action_state(call)
            prepared = registry.prepare_review(call, state)
            preview = prepared.preview
            self.assertIn('one\\r\\n', preview)
            self.assertIn('new\\n', preview)
            result = registry.execute(call, Event(), 'run', expected_state=state, prepared=prepared)
            self.assertEqual(result.status, 'OK')
            self.assertEqual(target.read_bytes(), b'new\ntwo')
            with self.assertRaises(ValueError):
                registry.review_preview(call, state)
            self.assertEqual(registry.execute(call, Event(), 'run', expected_state=state).status, 'REJECTED')

    def test_create_empty_and_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'workspace'
            root.mkdir()
            paths = DataPaths.create(Path(tmp) / 'data')
            registry = ToolRegistry(Workspace(root), paths, EventStore(paths, root, 'test'))
            call = ToolCall('edit_file', {'operation': 'create', 'path': 'empty.txt', 'content': ''}, 'test', '')
            state = registry.action_state(call)
            self.assertIn('empty.txt', registry.review_preview(call, state))
            # Empty creation must be treated as a file creation, not a no-op.
            prepared = registry.prepare_review(call, state)
            self.assertEqual(registry.execute(call, Event(), 'run', expected_state=state, prepared=prepared).status, 'OK')
            self.assertEqual((root / 'empty.txt').read_bytes(), b'')


if __name__ == '__main__':
    unittest.main()
