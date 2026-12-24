import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi import HTTPException
from agent_http import AgentDeadlineExceeded, AgentService, GrantRequest, RunRequest, WorkspaceGrant


class AgentHttpTests(unittest.TestCase):
    def test_duplicate_never_consumes_grant_or_runs(self):
        backend = SimpleNamespace(read_events=lambda chat: [{"request_id": "request1"}], runtime=SimpleNamespace())
        service = AgentService(backend)
        service.grants["grant"] = object()
        values = RunRequest(request_id="request1", task="hello", expected_model_path="model", model_instance_id="id", grant="grant")
        with self.assertRaises(HTTPException) as error:
            service.start("chat", values)
        self.assertEqual(error.exception.status_code, 409)
        self.assertIn("grant", service.grants)

    def test_request_rechecked_after_generation_lock(self):
        import threading, time
        runtime = SimpleNamespace(generation_lock=threading.Lock(), lifecycle_lock=threading.RLock(),
                                  active_chat_id=None, agent_run_id=None)
        backend = SimpleNamespace(runtime=runtime)
        reads = iter([[], [{"request_id": "req"}]])
        backend.read_events = lambda _: next(reads)
        service = AgentService(backend)
        service.grants["grant"] = WorkspaceGrant(time.monotonic() + 10, "chat", "path", "identity", "id", (0, 0))
        values = RunRequest(request_id="req", task="task", expected_model_path="model",
                            model_instance_id="id", grant="grant")
        with self.assertRaises(HTTPException) as error:
            service.start("chat", values)
        self.assertEqual(error.exception.status_code, 409)
        self.assertFalse(runtime.generation_lock.locked())

    def test_lookup_unfinished_is_interrupted_after_restart(self):
        backend = SimpleNamespace(read_events=lambda chat: [{"type": "user", "mode": "agent", "request_id": "req", "run_id": "run", "agent_message_id": "msg"}])
        self.assertEqual(AgentService(backend).lookup("chat", "req"), {"status": "interrupted", "run_id": "run", "message_id": "msg"})

    def test_gate_cancellation_and_shutdown_before_stream(self):
        self._check_reserved_run(timeout=False)

    def test_timeout_reports_a_saved_error_and_releases_the_worker(self):
        self._check_reserved_run(timeout=True)

    def _check_reserved_run(self, *, timeout):
        import tempfile, threading, time
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            chat = root / "chat"
            chat.write_text("created")
            events = [{"type": "created"}]
            runtime = SimpleNamespace(status="ready", llm=SimpleNamespace(alive=True), model_instance_id="id",
                model_path=str((root / "model").resolve()), lifecycle_lock=threading.RLock(), generation_lock=threading.Lock(),
                active_chat_id=None, agent_run_id=None)
            backend = SimpleNamespace(runtime=runtime, DATA=root, read_events=lambda _: list(events),
                chat_path=lambda _: chat, chat_view=lambda _: {"visibility": "active"},
                resolve_workspace=lambda *args: SimpleNamespace(root=root), tool_protected_paths=lambda: (),
                append_event=lambda _, event: events.append(event))
            service = AgentService(backend)
            with patch("agent_http.workspace_identity", return_value="identity"), patch("agent_http.run_agent") as runner:
                grant = service.grant("chat", GrantRequest(path=str(root), expected_model_path=runtime.model_path, model_instance_id="id"))["grant"]
                response = service.start("chat", RunRequest(request_id="req", task="task", expected_model_path=runtime.model_path, model_instance_id="id", grant=grant))
                self.assertTrue(runtime.generation_lock.locked())
                runner.assert_not_called()
                if timeout:
                    def expire(*args, cancel_event, **kwargs):
                        cancel_event.set()
                        raise AgentDeadlineExceeded()

                    async def collect():
                        return [json.loads(line) async for line in response.body_iterator]

                    runner.side_effect = expire
                    stream = asyncio.run(asyncio.wait_for(collect(), timeout=5))
                    self.assertEqual(stream[-1]["code"], "timeout")
                    self.assertEqual(events[-1]["error"], stream[-1]["message"])
                    self.assertIn("time limit", events[-1]["error"])
                    self.assertEqual(events[-1]["status"], "error")
                else:
                    service.shutdown(timeout=2)
                    runner.assert_not_called()
                    self.assertEqual(events[-1]["status"], "interrupted")
                self.assertFalse(runtime.generation_lock.locked())
                self.assertEqual(events[-1]["request_id"], "req")

    def test_stop_requires_chat_and_token(self):
        import threading
        service = AgentService(SimpleNamespace())
        cancel = threading.Event()
        service.runs["run"] = {"chat": "chat", "token": "secret", "cancel": cancel, "gate": threading.Event()}
        with self.assertRaises(HTTPException):
            service.stop("other", "run", "secret")
        with self.assertRaises(HTTPException):
            service.stop("chat", "run", "wrong")
        self.assertFalse(cancel.is_set())
        service.stop("chat", "run", "secret")
        self.assertTrue(cancel.is_set())

if __name__ == "__main__":
    unittest.main()
