"""Exercise browser decisions against a live controller and disposable workspace."""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_http import AgentService, DecisionRequest, GrantRequest, RecoveryRequest, RunRequest, UndoRequest
from agent_recovery import decorate_latest
from local_llm_playground.tests.test_agent_runtime import Runtime
from single_model_agent.tools import Workspace


class AgentDecisionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        folder = root / "project"
        folder.mkdir()
        self.file = folder / "sample.py"
        self.file.write_bytes(b"answer = 41\n")
        chat = root / "chat.jsonl"
        chat.touch()
        self.events = []
        self.runtime = Runtime([
            'ACTION: edit_file\noperation: patch\npath: sample.py\nold_text: "41"\nnew_text: "42"',
            'ACTION: run_check\nkind: lint',
            'FINAL: Updated and checked the file.',
        ])
        self.runtime.model_instance_id = "model-1"
        self.runtime.model_path = str((root / "fake.gguf").resolve())
        self.runtime.active_chat_id = self.runtime.agent_run_id = None
        backend = SimpleNamespace(
            runtime=self.runtime, DATA=root / "data", chat_path=lambda _: chat,
            chat_view=lambda _: {"visibility": "active"}, tool_protected_paths=lambda: (),
            resolve_workspace=lambda path, _: Workspace(Path(path)),
            read_events=lambda _: list(self.events),
            append_event=lambda _, event: self.events.append(event),
        )
        self.service = AgentService(backend)
        self.addCleanup(self.service.shutdown)
        model = {"expected_model_path": self.runtime.model_path, "model_instance_id": "model-1"}
        values = GrantRequest(path=str(folder), allow_edits=True, allow_checks=True, **model)
        grant = self.service.grant("chat", values)["grant"]
        request = RunRequest(request_id="req", task="Update and check", grant=grant, **model)
        self.stream = self.service.start("chat", request).body_iterator

    async def until(self, field, value):
        async def read():
            async for line in self.stream:
                event = json.loads(line)
                if event["type"] == "start":
                    self.token, self.run_id = event["control_token"], event["run_id"]
                if event.get(field) == value:
                    return event
            self.fail(f"Stream ended before {value}")
        return await asyncio.wait_for(read(), timeout=10)

    async def proposal(self):
        item = await self.until("status", "approval")
        return DecisionRequest(control_token=self.token, action_id=item["id"],
                               fingerprint=item["fingerprint"], approved=True)

    def assert_rejected(self, decision, status, chat="chat"):
        with self.assertRaises(HTTPException) as failure:
            self.service.decide(chat, self.run_id, decision)
        self.assertEqual(failure.exception.status_code, status)

    async def test_one_decision_per_exact_action_and_run(self):
        first = await self.proposal()
        self.assert_rejected(first, 404, "another-chat")
        self.assert_rejected(first.model_copy(update={"control_token": "another-tab"}), 404)
        self.assert_rejected(first.model_copy(update={"action_id": "other"}), 409)
        self.assert_rejected(first.model_copy(update={"fingerprint": "0" * 64}), 409)
        with self.assertRaises(ValidationError):
            DecisionRequest(**{**first.model_dump(), "approved": "true"})
        self.assertEqual(self.file.read_bytes(), b"answer = 41\n")
        self.service.decide("chat", self.run_id, first)
        self.assert_rejected(first, 409)
        second = await self.proposal()
        self.assertNotEqual(first.fingerprint, second.fingerprint)
        self.assert_rejected(first, 409)
        self.assertEqual(self.file.read_bytes(), b"answer = 42\n")
        self.service.decide("chat", self.run_id, second.model_copy(update={"approved": False}))
        terminal = await self.until("type", "error")
        self.assertIn("Saved sample.py.", terminal["message"])
        self.assertIn("declined", terminal["message"])
        self.assert_rejected(second, 404)
        self.assertEqual([item["status"] for item in self.events[-1]["tool_activity"]], ["OK", "DECLINED"])
        for private in (first.fingerprint, second.fingerprint, self.token, "answer = 41"):
            self.assertNotIn(private, json.dumps(self.events))
        self.assertFalse(self.runtime.generation_lock.locked())

    async def test_expiry_does_not_approve(self):
        with patch("agent_http.REVIEW_SECONDS", 0.1):
            proposal = await self.proposal()
            await self.until("type", "error")
        self.assert_rejected(proposal, 404)
        self.assertEqual(self.events[-1]["tool_activity"][0]["status"], "TIMED_OUT")
        self.assertEqual(self.file.read_bytes(), b"answer = 41\n")

    def grant(self, edits=True, folder=None):
        request = GrantRequest(path=str(folder or self.file.parent), allow_edits=edits,
                               expected_model_path=self.runtime.model_path, model_instance_id="model-1")
        return self.service.grant("chat", request)["grant"]

    def inspect_run(self):
        return self.service.recover("chat", self.run_id, RecoveryRequest(grant=self.grant(False)))

    def undo(self, state, edits=True):
        return self.service.recover("chat", self.run_id, UndoRequest(grant=self.grant(edits),
            checkpoint_id=state["latest_checkpoint_id"], version=state["version"]))

    async def interrupted_edit(self):
        edit = await self.proposal()
        self.service.decide("chat", self.run_id, edit)
        await self.proposal()
        self.service.stop("chat", self.run_id, self.token)
        await self.until("type", "stopped")
        self.assertEqual(self.file.read_bytes(), b"answer = 42\n")
        return self.inspect_run()

    async def test_recovery_rechecks_scope_content_and_backup(self):
        state = await self.interrupted_edit()
        self.assertTrue(state["can_resume"])
        self.assertEqual([e["path"] for e in state["edits"]], ["sample.py"])
        with self.assertRaises(HTTPException) as error:
            self.undo(state, False)
        self.assertEqual(error.exception.status_code, 403)
        with self.assertRaises(HTTPException):
            self.service.recover("chat", self.run_id, RecoveryRequest(grant=self.grant(folder=self.file.parent.parent)))
        self.file.write_bytes(b"my own edit")
        with self.assertRaises(HTTPException):
            self.undo(state)
        self.assertEqual(self.file.read_bytes(), b"my own edit")
        self.file.write_bytes(b"answer = 42\n")
        snapshot = self.service.b.DATA / "agent" / "snapshots" / self.run_id / state["latest_checkpoint_id"]
        (snapshot / "before.bin").write_bytes(b"corrupt")
        with self.assertRaises(HTTPException):
            self.undo(state)
        self.assertEqual(self.file.read_bytes(), b"answer = 42\n")
        self.assertFalse(self.runtime.generation_lock.locked())

    async def test_unfinished_checkpoint_never_grants_undo_or_resume(self):
        state = await self.interrupted_edit()
        snapshot = self.service.b.DATA / "agent" / "snapshots" / self.run_id / state["latest_checkpoint_id"]
        manifest = snapshot / "manifest.json"
        data = json.loads(manifest.read_text())
        data["write_completed"] = False
        data.pop("after_hash")
        manifest.write_text(json.dumps(data))
        with self.assertRaises(HTTPException) as blocked:
            self.inspect_run()
        self.assertEqual(blocked.exception.status_code, 409)
        self.assertIn("intended contents", blocked.exception.detail)
        with self.assertRaises(HTTPException):
            self.undo(state)
        self.assertEqual(json.loads(manifest.read_text()), data)
        self.assertEqual(self.file.read_bytes(), b"answer = 42\n")

    async def test_reconcile_verified_checkpoint_and_guard_against_replayed_undo(self):
        await self.interrupted_edit()
        current = self.inspect_run()
        self.assertEqual(len(current["edits"]), 1)
        self.events[-1]["tool_activity"] = []
        decorate_latest(self.service.b.DATA / "agent", self.service.b.chat_path("chat"), "chat", self.events)
        self.assertEqual(self.events[-1]["tool_activity"][0]["target"], "sample.py")
        undone = self.undo(current)
        self.assertIsNone(undone["latest_checkpoint_id"])
        self.assertTrue(undone["edits"][0]["undone"])
        with self.assertRaises(HTTPException):
            self.undo(current)
        self.assertEqual(self.file.read_bytes(), b"answer = 41\n")

    async def test_late_invalid_response_preserves_verified_create_once(self):
        self.runtime.llm.metadata = {"template_thinking_supported": True}
        self.runtime.llm.responses = iter([
            '{"name":"edit_file","arguments":{"operation":"create","path":"notes.txt","content":""}}',
            '{"name":"read_file","arguments":{"path":"sample.py"}}',
            '{"name":', '{"name":',
        ])
        decision = await self.proposal()
        self.service.decide("chat", self.run_id, decision)
        terminal = await self.until("type", "error")
        self.assertEqual(self.file.with_name("notes.txt").read_bytes(), b"")
        self.assertEqual(terminal["message"], self.events[-1]["error"])
        self.assertEqual(terminal["message"].count("notes.txt"), 1)
        self.assertIn("valid response", terminal["message"])
        self.assertEqual(self.events[-1]["status"], "error")
        self.assertEqual([a["name"] for a in self.events[-1]["tool_activity"]], ["edit_file", "read_file"])
        self.assertEqual(self.service.lookup("chat", "req")["status"], "error")
        self.assertEqual(len(self.inspect_run()["edits"]), 1)
        self.assert_rejected(decision, 404)

    async def test_lost_terminal_and_progress_flood_do_not_repeat_a_verified_edit(self):
        import agent_http
        run = agent_http.run_agent

        def flood(*args, **kwargs):
            # Fill the progress budget before the consumer can drain it.
            for _ in range(256):
                kwargs["observer"]({"type": "agent_step", "phase": "thinking", "step": 1, "max_steps": 8})
            return run(*args, **kwargs)

        self.runtime.llm.responses = iter([
            'ACTION: edit_file\noperation: patch\npath: sample.py\nold_text: "41"\nnew_text: "42"',
            'FINAL: Updated.',
        ])
        with patch.object(agent_http, "run_agent", flood):
            decision = await self.proposal()
            finished = self.service.runs[self.run_id]["finished"]
            self.service.decide("chat", self.run_id, decision)
            self.assertEqual((await self.until("status", "OK"))["id"], decision.action_id)
            # Simulate losing the reply after the edit, without reading the terminal.
            await self.stream.aclose()
            self.assertTrue(await asyncio.to_thread(finished.wait, 5))
        self.assertEqual(self.service.lookup("chat", "req")["status"], "complete")
        self.assertEqual(len([e for e in self.events if e["type"] == "assistant"]), 1)
        self.assertEqual(len(self.inspect_run()["edits"]), 1)
        self.assertEqual(self.file.read_bytes(), b"answer = 42\n")
        self.assert_rejected(decision, 404)

    async def test_checkpoint_outlives_lost_observer_and_deadline(self):
        import agent_http
        run = agent_http.run_agent

        def timeout(*args, **kwargs):
            observer = kwargs["observer"]
            def drop_result(event):
                if event.get("status") != "OK":
                    observer(event)
            kwargs["observer"] = drop_result
            run(*args, **kwargs)
            kwargs["cancel_event"].set()
            raise agent_http.AgentDeadlineExceeded()

        self.runtime.llm.responses = iter([
            'ACTION: edit_file\noperation: patch\npath: sample.py\nold_text: "41"\nnew_text: "42"',
            'FINAL: Updated.',
        ])
        with patch.object(agent_http, "run_agent", timeout):
            decision = await self.proposal()
            self.service.decide("chat", self.run_id, decision)
            verified = await self.until("status", "OK")
            terminal = await self.until("type", "error")
        self.assertEqual(verified["id"], decision.action_id)
        self.assertEqual(terminal["code"], "timeout")
        self.assertIn("Saved sample.py.", terminal["message"])
        self.assertIn("time limit", terminal["message"])
        self.assertEqual(self.events[-1]["error"], terminal["message"])
        self.assertEqual(len(self.events[-1]["tool_activity"]), 1)
        self.assertEqual(len(self.inspect_run()["edits"]), 1)
        self.assertFalse(self.runtime.generation_lock.locked())

    async def test_history_save_failure_never_claims_success_or_replays(self):
        append = self.service.b.append_event
        def fail_assistant(chat, event):
            if event["type"] == "assistant":
                raise OSError("private storage details")
            append(chat, event)
        self.service.b.append_event = fail_assistant
        self.runtime.llm.responses = iter([
            'ACTION: edit_file\noperation: patch\npath: sample.py\nold_text: "41"\nnew_text: "42"',
            'FINAL: Updated.',
        ])
        decision = await self.proposal()
        self.service.decide("chat", self.run_id, decision)
        terminal = await self.until("type", "error")
        self.assertEqual(terminal["message"], "Saved sample.py. The agent could not save the result.")
        self.assertEqual(self.service.lookup("chat", "req")["status"], "interrupted")
        self.assertFalse(any(e["type"] == "assistant" for e in self.events))
        self.assertEqual(self.file.read_bytes(), b"answer = 42\n")
        self.assert_rejected(decision, 404)
        self.assertFalse(self.runtime.generation_lock.locked())

    async def test_resume_rejects_duplicate_edits_and_stale_requests(self):
        state = await self.interrupted_edit()
        request = RunRequest(request_id="next", task="Update and check", grant=self.grant(),
            expected_model_path=self.runtime.model_path, model_instance_id="model-1",
            resume_from=self.run_id, recovery_version=state["version"])
        with self.assertRaises(HTTPException):
            self.service.start("chat", request.model_copy(update={"task": "Different task"}))
        with self.assertRaises(HTTPException):
            self.service.start("chat", request)
        self.runtime.llm.responses = iter([
            'ACTION: edit_file\noperation: patch\npath: sample.py\nold_text: "42"\nnew_text: "43"',
            'ACTION: edit_file\noperation: create\npath: other.py\ncontent: "print(7)"',
            'FINAL: Updated two files.',
        ])
        self.stream = self.service.start("chat", request.model_copy(update={"grant": self.grant()})).body_iterator
        self.assertEqual((await self.until("status", "REJECTED"))["name"], "edit_file")
        self.service.decide("chat", self.run_id, await self.proposal())
        await self.until("type", "done")
        both = self.inspect_run()
        self.assertFalse(both["can_resume"])
        self.assertEqual([e["path"] for e in both["edits"]], ["sample.py", "other.py"])
        first = self.undo(both)
        self.assertFalse(self.file.with_name("other.py").exists())
        with self.assertRaises(HTTPException):
            self.undo(both)
        self.assertEqual(self.file.read_bytes(), b"answer = 42\n")
        self.undo(first)
        self.assertEqual(self.file.read_bytes(), b"answer = 41\n")

    async def test_stop_while_reviewing(self):
        proposal = await self.proposal()
        self.service.stop("chat", self.run_id, self.token)
        await self.until("type", "stopped")
        self.assert_rejected(proposal, 404)
        self.assertEqual(self.events[-1]["tool_activity"][0]["status"], "CANCELLED")
        self.assertEqual(self.file.read_bytes(), b"answer = 41\n")
        self.assertFalse(self.runtime.generation_lock.locked())
