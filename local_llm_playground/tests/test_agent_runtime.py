import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path

from local_llm_playground.agent_runtime import AgentDeadlineExceeded, run_agent as _run_agent
from single_model_agent.agent import RunState
from single_model_agent.tools import Workspace, ToolRegistry


class ScriptedModel:
    alive = True
    metadata = {}

    def __init__(self, responses):
        self.responses = iter(responses)

    def tokenize(self, value):
        return list(value[::4])

    def create_chat_completion(self, **kwargs):
        text = next(self.responses)
        yield {"choices": [{"delta": {"content": text}}]}


class Runtime:
    def __init__(self, responses):
        self.llm = ScriptedModel(responses)
        self.status = "ready"
        self.model_path = "fake.gguf"
        self.loaded_settings = {"context_size": 4096}
        self.lifecycle_lock = threading.RLock()
        self.generation_lock = threading.Lock()


def run_agent(runtime, *args, **kwargs):
    kwargs.setdefault("expected_model", runtime.llm)
    kwargs.setdefault("expected_model_path", runtime.model_path)
    return _run_agent(runtime, *args, **kwargs)


class AgentRuntimeTests(unittest.TestCase):
    def test_format_recovery_discards_malformed_output_and_still_requires_evidence(self):
        malformed = "ACTION: read_file\npath: decoy.py\n</think>\nACTION: read_file\npath: code.py"
        read = '{"name":"read_file","arguments":{"path":"code.py"}}'
        finish = '{"name":"finish","arguments":{"message":"42 [E1]"}}'
        for answers, retry_index in (([malformed, read, finish], 1), ([read, malformed, finish], 2)):
            with self.subTest(retry=retry_index), tempfile.TemporaryDirectory() as temp:
                root = Path(temp) / "project"
                root.mkdir()
                (root / "code.py").write_text("answer = 42\n", encoding="utf8")
                (root / "decoy.py").write_text("decoy = True\n", encoding="utf8")
                runtime = Runtime(answers)
                model = runtime.llm
                model.metadata = {"template_thinking_supported": True}
                events = []
                with patch.object(model, "create_chat_completion", wraps=model.create_chat_completion) as generate:
                    result = run_agent(runtime, Workspace(root), "Find the answer", data_dir=Path(temp) / "data",
                                       run_id="recovery", observer=events.append)
                    retry = generate.call_args_list[retry_index].kwargs["messages"]
                self.assertIn("JSON object", retry[0]["content"])
                self.assertNotIn("decoy.py", str(retry))
                self.assertEqual(result.state, RunState.COMPLETED, result.message)
                self.assertEqual([ref["path"] for ref in result.references], ["code.py"])
                self.assertEqual([e.get("target") for e in events if e.get("status") == "OK"], ["code.py"])

    def test_thinking_switch_is_scoped_to_supported_agent_turns(self):
        for supported in (True, False):
            with self.subTest(supported=supported), tempfile.TemporaryDirectory() as temp:
                root = Path(temp) / "project"
                root.mkdir()
                (root / "code.py").write_text("answer = 42\n", encoding="utf8")
                runtime = Runtime(["ACTION: read_file\npath: code.py", "FINAL: 42 [E1]", "chat"])
                model = runtime.llm
                model.metadata = {"template_thinking_supported": supported}
                with patch.object(model, "create_chat_completion", wraps=model.create_chat_completion) as generate:
                    result = run_agent(runtime, Workspace(root), "Find the answer", data_dir=Path(temp) / "data",
                                       run_id="thinking")
                    self.assertEqual(result.state, RunState.COMPLETED, result.message)
                    self.assertEqual(generate.call_count, 2)
                    for call in generate.call_args_list:
                        if supported:
                            self.assertIs(call.kwargs["template_thinking"], False)
                        else:
                            self.assertNotIn("template_thinking", call.kwargs)
                    self.assertEqual(next(model.create_chat_completion())["choices"][0]["delta"]["content"], "chat")
                    self.assertNotIn("template_thinking", generate.call_args.kwargs)

    def test_deadline_is_distinct_from_stop_and_releases_worker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            runtime = Runtime([])
            cancel = threading.Event()

            def slow_response(**kwargs):
                cancel.wait(2)
                yield {"choices": [{"delta": {"content": "ignored"}}]}

            runtime.llm.create_chat_completion = slow_response
            with self.assertRaises(AgentDeadlineExceeded):
                run_agent(runtime, Workspace(root), "Find code", data_dir=Path(temp) / "data",
                          run_id="timeout", cancel_event=cancel, deadline_seconds=0.05)
            log = next((Path(temp) / "data/logs").glob("*/*-agent-timeout.log.txt"))
            self.assertIn('[RunTimedOut] step=0 {"deadline_seconds": 0.05}', log.read_text(encoding="utf-8"))
            self.assertTrue(cancel.is_set())
            self.assertTrue(runtime.llm.alive)
            self.assertFalse(runtime.generation_lock.locked())

    def test_search_cancels_empty_walk_and_rejects_sensitive_link_targets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            workspace = Workspace(root)
            tools = ToolRegistry.__new__(ToolRegistry)
            tools.workspace = workspace
            cancelled = threading.Event()
            def empty_walk(*args, **kwargs):
                yield str(root), [], []
                cancelled.set()
                yield str(root), [], []
            with patch("single_model_agent.tools.os.walk", side_effect=empty_walk):
                result = tools._search({"query": "secret"}, cancelled)
            self.assertEqual(result.status, "CANCELLED")

            alias = root / "ordinary.txt"
            secret = root / ".env"
            binary_alias = root / "binary.txt"
            binary_target = root / "payload.bin"
            alias.write_text("secret-value", encoding="utf8")
            secret.write_text("secret-value", encoding="utf8")
            binary_alias.write_text("secret-value", encoding="utf8")
            binary_target.write_text("secret-value", encoding="utf8")
            original_resolve = Path.resolve
            def resolve(path, *args, **kwargs):
                if path == alias:
                    return original_resolve(secret, *args, **kwargs)
                if path == binary_alias:
                    return original_resolve(binary_target, *args, **kwargs)
                return original_resolve(path, *args, **kwargs)
            with patch.object(Path, "resolve", resolve):
                result = tools._search({"query": "secret-value"}, threading.Event())
            self.assertEqual(result.status, "OK")
            self.assertNotIn("secret-value", result.content)

    def test_busy_and_stale_model_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            runtime = Runtime([])
            options = dict(data_dir=Path(temp) / "data", run_id="busy")
            runtime.generation_lock.acquire()
            try:
                with self.assertRaisesRegex(RuntimeError, "busy"):
                    run_agent(runtime, Workspace(root), "Find code", **options)
            finally:
                runtime.generation_lock.release()
            with self.assertRaisesRegex(RuntimeError, "changed"):
                run_agent(runtime, Workspace(root), "Find code", expected_model=ScriptedModel([]), **options)
            with self.assertRaisesRegex(RuntimeError, "changed"):
                run_agent(runtime, Workspace(root), "Find code", expected_model_path="other.gguf", **options)
            self.assertFalse(runtime.generation_lock.locked())

    def test_blocked_first_chunk_is_interrupted_and_worker_requires_reload(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            runtime = Runtime([])
            entered, released = threading.Event(), threading.Event()
            class Stuck(ScriptedModel):
                def create_chat_completion(self, **kwargs):
                    entered.set()
                    released.wait(5)
                    raise RuntimeError("worker closed")
                    yield
                def close(self):
                    self.alive = False
                    released.set()
            runtime.llm = Stuck([])
            cancel = threading.Event()
            results = []
            thread = threading.Thread(target=lambda: results.append(run_agent(
                runtime, Workspace(root), "Find code", data_dir=Path(temp) / "data",
                run_id="stuck", cancel_event=cancel)))
            thread.start()
            self.assertTrue(entered.wait(3))
            cancel.set()
            thread.join(4)
            self.assertFalse(thread.is_alive())
            self.assertEqual(results[0].state, RunState.INTERRUPTED)
            self.assertEqual(runtime.status, "error")
            self.assertIn("Load the model again", runtime.error)
            self.assertFalse(runtime.generation_lock.locked())

    def test_blocked_after_chunk_is_interrupted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            runtime = Runtime([])
            entered, released = threading.Event(), threading.Event()
            class Stuck(ScriptedModel):
                def create_chat_completion(self, **kwargs):
                    yield {"choices": [{"delta": {"content": "partial"}}]}
                    entered.set()
                    released.wait(5)
                    raise RuntimeError("worker closed")
                def close(self):
                    self.alive = False
                    released.set()
            runtime.llm = Stuck([])
            cancel = threading.Event()
            results = []
            thread = threading.Thread(target=lambda: results.append(run_agent(
                runtime, Workspace(root), "Find code", data_dir=Path(temp) / "data",
                run_id="stuck_after", cancel_event=cancel)))
            thread.start()
            self.assertTrue(entered.wait(3))
            cancel.set()
            thread.join(4)
            self.assertFalse(thread.is_alive())
            self.assertEqual(results[0].state, RunState.INTERRUPTED)
            self.assertEqual(runtime.status, "error")

    def test_stop_during_inference_preserves_healthy_worker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            runtime = Runtime([])
            started, proceed = threading.Event(), threading.Event()
            def generate(**kwargs):
                started.set()
                proceed.wait(2)
                yield {"choices": [{"delta": {"content": "ignored"}}]}
            runtime.llm.create_chat_completion = generate
            cancel = threading.Event()
            result = []
            thread = threading.Thread(target=lambda: result.append(run_agent(
                runtime, Workspace(root), "Find code", data_dir=Path(temp) / "data",
                run_id="stop", cancel_event=cancel)))
            thread.start()
            self.assertTrue(started.wait(3))
            cancel.set()
            proceed.set()
            thread.join(3)
            self.assertFalse(thread.is_alive())
            self.assertEqual(result[0].state, RunState.INTERRUPTED)
            self.assertTrue(runtime.llm.alive)
            self.assertFalse(runtime.generation_lock.locked())
            self.assertEqual(next(runtime.llm.create_chat_completion())["choices"][0]["delta"]["content"], "ignored")

    def test_changed_source_and_unknown_reference_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            source = root / "code.py"
            source.write_text("original\n", encoding="utf8")
            runtime = Runtime([])
            def responses(**kwargs):
                for text in ["ACTION: read_file\npath: code.py", "FINAL: original [E1]",
                             "FINAL: invented [E4]", "FINAL: invented [E4]"]:
                    if text.startswith("FINAL: original"):
                        source.write_text("changed\n", encoding="utf8")
                    yield {"choices": [{"delta": {"content": text}}]}
            sequence = responses()
            runtime.llm.create_chat_completion = lambda **kwargs: iter([next(sequence)])
            result = run_agent(runtime, Workspace(root), "Find code", data_dir=Path(temp) / "data", run_id="tamper")
            self.assertNotEqual(result.state, RunState.COMPLETED)

    def test_protected_file_and_truncated_observation_cannot_be_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            protected = root / "private"
            protected.mkdir()
            (protected / "secret.txt").write_text("secret-value", encoding="utf8")
            (root / "long.txt").write_text("x" * 20000, encoding="utf8")
            runtime = Runtime(["ACTION: read_file\npath: private/secret.txt",
                               "ACTION: read_file\npath: long.txt", "FINAL: [E1]"])
            result = run_agent(runtime, Workspace(root, (protected,)), "Find code",
                               data_dir=Path(temp) / "data", run_id="protected")
            self.assertNotEqual(result.state, RunState.COMPLETED)
            self.assertNotIn("secret-value", result.message)

    def test_read_only_verified_finish_and_chat(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            (root / "loader.py").write_text('raise ValueError("CODE_46872")\n', encoding="utf8")
            runtime = Runtime([
                "FINAL: guessed [E9]",
                "ACTION: edit_file\noperation: create\npath: evil.py\ncontent: bad",
                "ACTION: run_check\nkind: test",
                "ACTION: read_file\npath: loader.py\nstart_line: 1\nend_line: 1",
                "ACTION: finish\nmessage: CODE_46872 [E1]",
                "chat still works",
            ])
            result = run_agent(runtime, Workspace(root), "Find the code", data_dir=Path(temp) / "data", run_id="run_test")
            self.assertEqual(result.state, RunState.COMPLETED, result.message)
            self.assertIn("CODE_46872", result.message)
            self.assertIn("loader.py · 1–1", result.message)
            self.assertFalse((root / "evil.py").exists())
            self.assertFalse(runtime.generation_lock.locked())
            self.assertEqual(next(runtime.llm.create_chat_completion())["choices"][0]["delta"]["content"], "chat still works")

    def test_observer_reference_and_reserved_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            (root / "code.py").write_text("answer = 42\n", encoding="utf8")
            runtime = Runtime(["ACTION: read_file\npath: missing-secret.txt",
                               "ACTION: read_file\npath: code.py",
                               "FINAL: draft [E9]", "FINAL: 42 [E1]"])
            events = []
            runtime.generation_lock.acquire()
            try:
                result = run_agent(runtime, Workspace(root), "Find code", data_dir=Path(temp) / "data",
                                   run_id="events", observer=events.append, reserved=True)
                self.assertTrue(runtime.generation_lock.locked())
            finally:
                runtime.generation_lock.release()
            self.assertEqual(result.state, RunState.COMPLETED, result.message)
            self.assertNotIn("draft", result.message)
            self.assertNotIn("missing-secret", str(events))
            ref = result.references[0]
            matching = [e for e in events if e.get("id") == ref["action_id"]]
            self.assertEqual([e["status"] for e in matching], ["running", "OK"])
            self.assertEqual(matching[-1]["target"], ref["path"])
            self.assertIn("answer = 42", matching[-1]["output"])
            self.assertEqual(events[0]["type"], "agent_step")

    def test_cancel_after_tool_prevents_completion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            (root / "code.py").write_text("answer = 42\n", encoding="utf8")
            cancel = threading.Event()
            def observe(event):
                if event.get("name") == "read_file" and event.get("status") == "OK":
                    cancel.set()
            result = run_agent(Runtime(["ACTION: read_file\npath: code.py", "FINAL: 42 [E1]"]),
                               Workspace(root), "Find code", data_dir=Path(temp) / "data",
                               run_id="cancel_tool", cancel_event=cancel, observer=observe)
            self.assertEqual(result.state, RunState.INTERRUPTED)
            self.assertFalse(result.references)

    def test_pre_cancelled_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            cancel = threading.Event()
            cancel.set()
            runtime = Runtime([])
            result = run_agent(runtime, Workspace(root), "Find code", data_dir=Path(temp) / "data",
                               run_id="cancelled", cancel_event=cancel)
            self.assertEqual(result.state, RunState.INTERRUPTED)
            self.assertFalse(runtime.generation_lock.locked())


if __name__ == "__main__":
    unittest.main()
