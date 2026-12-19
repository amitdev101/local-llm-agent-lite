import json
import logging
import sys
import tempfile
import types
import unittest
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


if __name__ == "__main__":
    unittest.main()
