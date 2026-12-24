import json
import logging
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

class AgentHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The backend creates its chat store at import time. Load it against a
        # temporary project even when running just this test file.
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        root = Path(temp.name) / "playground"
        (root / "frontendStandalone").mkdir(parents=True)
        source = Path(__file__).resolve().parents[1] / "backend.py"
        module = types.ModuleType("agent_history_test")
        module.__file__ = str(root / "backend.py")
        with patch.object(sys, "path", [str(source.parent), *sys.path]), \
                patch.dict(sys.modules, {module.__name__: module}), \
                patch("logging.basicConfig"), patch("logging.FileHandler", return_value=logging.NullHandler()):
            exec(compile(source.read_bytes(), str(source), "exec"), module.__dict__)
        cls.backend = module

    def test_daily_agent_logs_preserve_private_records_and_rotate_at_midnight(self):
        from single_model_agent.storage import DataPaths, EventStore
        b = self.backend
        self.assertEqual(b.AGENT_LOGS, b.PROJECT_ROOT / "single_model_agent/single_model_agent_data/logs")
        paths = DataPaths.create(b.DATA / "agent", logs_dir=b.AGENT_LOGS)
        store = EventStore(paths, b.ROOT, "local.gguf", run_id="sample", private=True)
        times = [datetime(2025, 4, 6, 23, 59, 59, 251000), datetime(2025, 4, 7, 0, 0, 0, 42000)]
        with patch("single_model_agent.storage.utc_now", side_effect=[
                t.astimezone(timezone.utc).isoformat(timespec="milliseconds") for t in times]):
            store.append("ModelResponse", {"duration_ms": 145, "response": "hidden answer"}, step=1)
            store.append("ToolOutput", {"tool": "read_file", "status": "OK", "content": "hidden code"}, step=2)
        logs = sorted(b.AGENT_LOGS.glob("*/*-agent-sample.log.txt"))
        self.assertEqual([p.relative_to(b.AGENT_LOGS).as_posix() for p in logs], [
            "2025-04-06/23-59-59-251-agent-sample.log.txt", "2025-04-07/00-00-00-042-agent-sample.log.txt"])
        self.assertIn('"duration_ms": 145', logs[0].read_text(encoding="utf-8"))
        self.assertIn('"tool": "read_file"', logs[1].read_text(encoding="utf-8"))
        copies = sorted(b.AGENT_LOGS.glob("*/*-agent-sample.jsonl"))
        self.assertEqual(b"".join(f.read_bytes() for f in copies), store.run_file.read_bytes())
        self.assertEqual(store.run_file.read_bytes(), store.session_file.read_bytes())
        for log in logs + copies:
            self.assertNotIn(b"hidden", log.read_bytes())
        self.assertFalse((b.DATA / "agent/logs").exists())

    def test_server_logs_roll_over_separately(self):
        b = self.backend
        handler = b.PlaygroundLogHandler(b.LOGS)
        for day, message in [(6, "before"), (6, "same day"), (7, "after")]:
            record = logging.LogRecord("playground", logging.INFO, __file__, 1, message, (), None)
            record.created = datetime(2025, 4, day, 10, 15, 11).timestamp()
            handler.handle(record)
        self.assertEqual((b.LOGS / "2025-04-06/10-15-11-000-playground.log.txt").read_text().splitlines(),
                         ["before", "same day"])
        self.assertEqual((b.LOGS / "2025-04-07/10-15-11-000-playground.log.txt").read_text().strip(), "after")

    def test_backup_validates_and_removes_authority(self):
        b = self.backend
        row = {"type": "assistant", "content": "answer", "mode": "agent", "run_id": "run", "control_token": "secret", "references": [{"id": "E1", "action_id": "1", "path": "src/a.py", "start_line": 1, "end_line": 2}], "tool_activity": [{"id": "1", "name": "read_file", "status": "OK", "target": "src/a.py", "output": "private", "undo": True}]}
        restored = json.loads(b.backup_lines([row]))
        self.assertNotIn("control_token", restored)
        self.assertNotIn("output", restored["tool_activity"][0])
        self.assertNotIn("undo", restored["tool_activity"][0])
        for changes in ({"id": "2"}, {"target": "src/b.py"}, {"status": "FAILED"}, {"name": "edit_file"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                b.backup_lines([{**row, "tool_activity": [{**row["tool_activity"][0], **changes}]}])
        row["references"][0]["path"] = "../secret"
        with self.assertRaises(ValueError):
            b.backup_lines([row])

    def test_agent_answer_cannot_start_a_chat_alternative(self):
        b = self.backend
        with tempfile.TemporaryDirectory() as temp, patch.object(b, "CHATS", Path(temp)):
            b.append_event("abc", {"type": "user", "content": "find", "request_id": "req", "mode": "agent", "run_id": "run", "agent_message_id": "msg"})
            b.append_event("abc", {"type": "assistant", "content": "answer", "message_id": "msg", "mode": "agent", "run_id": "run", "status": "complete"})
            with self.assertRaises(b.HTTPException) as error:
                b.branch_chat("abc", b.BranchRequest(message_id="msg"))
            self.assertEqual(error.exception.status_code, 409)
            self.assertEqual(list(Path(temp).iterdir()), [b.chat_path("abc")])

    def test_recover_once_and_view(self):
        b = self.backend
        with tempfile.TemporaryDirectory() as temp, patch.object(b, "CHATS", Path(temp)):
            b.append_event("abc", {"type": "user", "content": "find", "request_id": "req", "mode": "agent", "run_id": "run", "agent_message_id": "msg"})
            b.recover_agent_history()
            b.recover_agent_history()
            messages = b.chat_view("abc")["messages"]
            self.assertEqual(len(messages), 2)
            self.assertEqual(messages[1]["status"], "interrupted")
            self.assertEqual(messages[1]["references"], [])
            self.assertEqual(messages[1]["tool_activity"], [])

    def test_restart_saves_verified_activity_for_older_turns(self):
        from local_llm_playground.agent_recovery import _owner
        b = self.backend
        with tempfile.TemporaryDirectory() as temp, patch.object(b, "CHATS", Path(temp) / 'chats'), \
                patch.object(b, "DATA", Path(temp) / 'data'):
            b.CHATS.mkdir()
            run = '11111111-1111-1111-1111-111111111111'
            b.append_event('abc', {'type': 'user', 'content': 'edit', 'mode': 'agent',
                                   'run_id': run, 'agent_message_id': 'msg'})
            chat = b.chat_path('abc')
            stat = chat.stat()
            storage = b.DATA / 'agent'
            binding = storage / 'recovery' / (run + '.json')
            binding.parent.mkdir(parents=True)
            binding.write_text(json.dumps({'owner': _owner('abc', (stat.st_dev, stat.st_ino)),
                                           'workspace': 'workspace', 'parent': None}))
            folder = storage / 'snapshots' / run / 'cp-1234567890abcdef'
            folder.mkdir(parents=True)
            digest = 'a' * 64
            row = {'run_id': run, 'checkpoint_id': folder.name, 'workspace_id': 'workspace',
                   'step': 1, 'path': 'note.txt', 'write_started': True, 'write_completed': True,
                   'verification_status': 'CONTENT_VERIFIED', 'intended_hash': digest, 'after_hash': digest}
            (folder / 'manifest.json').write_text(json.dumps(row))
            b.recover_agent_history()
            b.recover_agent_history()
            b.append_event('abc', {'type': 'user', 'content': 'later'})
            messages = b.chat_view('abc')['messages']
            self.assertEqual(messages[1]['tool_activity'], [
                {'id': '1', 'name': 'edit_file', 'target': 'note.txt', 'status': 'OK'}])
            self.assertEqual(chat.read_text().count('"agent_reconciled"'), 1)
            backup = b.chat_backup()['chats'][0]['events']
            self.assertNotIn('agent_reconciled', str(backup))
            restored = [json.loads(line) for line in b.backup_lines(backup).splitlines()]
            self.assertEqual(restored[1]['tool_activity'], messages[1]['tool_activity'])
            self.assertNotIn('recoverable', restored[1])

            row['undone'] = True
            (folder / 'manifest.json').write_text(json.dumps(row))
            b.reconcile_agent_activity('abc')
            b.append_event('abc', {'type': 'user', 'content': 'after undo'})
            b.recover_agent_history()
            self.assertEqual(chat.read_text().count('"agent_reconciled"'), 2)
            restored = [json.loads(line) for line in b.backup_lines(b.read_events('abc')).splitlines()]
            self.assertEqual(restored[1]['tool_activity'][0]['status'], 'UNDONE')
            self.assertEqual(b.chat_view('abc')['messages'][1]['tool_activity'][0]['status'], 'UNDONE')


if __name__ == "__main__":
    unittest.main()
