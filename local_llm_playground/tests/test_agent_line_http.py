"""Pre-persistence source checks through the browser service and real controller."""
import asyncio
import json
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent_http
from agent_http import AgentService, GrantRequest, RunRequest
from local_llm_playground.tests.test_agent_runtime import Runtime
from single_model_agent.tools import Workspace


class LineHttpTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, fault):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / 'project'
            workspace.mkdir()
            value = 'CODE' + uuid.uuid4().hex[:10]
            source = workspace / 'settings.txt'
            source.write_text('\n' * 8 + f'status_code={value}\n', encoding='utf-8')
            chat = root / 'chat.jsonl'
            chat.touch()
            saved = []
            start = 8 if fault == 'wrong_subrange' else 9
            runtime = Runtime([f'ACTION: read_file\npath: settings.txt\nstart_line: {start}\nend_line: 9'])
            runtime.model_instance_id = 'model-1'
            runtime.model_path = str((root / 'fake.gguf').resolve())
            runtime.active_chat_id = runtime.agent_run_id = None
            backend = SimpleNamespace(runtime=runtime, DATA=root / 'data', chat_path=lambda _: chat,
                chat_view=lambda _: {'visibility': 'active'}, tool_protected_paths=lambda: (),
                resolve_workspace=lambda path, _: Workspace(Path(path)),
                read_events=lambda _: list(saved), append_event=lambda _, event: saved.append(event))
            service = AgentService(backend)
            original = agent_http.run_agent
            injected = []

            def invoke(*args, **kwargs):
                result = original(*args, **kwargs)
                if not result.references:
                    return result
                if fault == 'modify':
                    source.write_text('\n' * 8 + 'status_code=CHANGED\n', encoding='utf-8')
                elif fault == 'delete':
                    source.unlink()
                elif fault in ('range', 'wrong_subrange'):
                    result.references[0]['start_line'] = result.references[0]['end_line'] = 8
                elif fault == 'action':
                    result.references[0]['action_id'] = 'forged'
                injected.append(fault)
                return result
            model = {'expected_model_path': runtime.model_path, 'model_instance_id': 'model-1'}
            grant = service.grant('chat', GrantRequest(path=str(workspace), **model))['grant']
            request = RunRequest(request_id='req', task='What exact status_code is on line 9 of settings.txt? Cite the line.',
                                 grant=grant, **model)
            try:
                with patch.object(agent_http, 'run_agent', invoke):
                    stream = service.start('chat', request).body_iterator
                    events = await asyncio.wait_for(self.collect(stream), timeout=10)
            finally:
                service.shutdown()
            self.assertEqual(injected, [fault])
            terminal = events[-1]
            assistant = [event for event in saved if event['type'] == 'assistant'][-1]
            if fault is None:
                self.assertEqual(terminal['type'], 'done', terminal)
                self.assertEqual(assistant['status'], 'complete', assistant)
                self.assertIn(value, terminal['answer'])
                self.assertIn(value, assistant['content'])
                self.assertTrue(terminal['references'])
                self.assertEqual(terminal['references'], assistant['references'])
            else:
                self.assertEqual(terminal['type'], 'error', terminal)
                self.assertEqual(assistant['status'], 'error', assistant)
                self.assertEqual(assistant['content'], '')
                self.assertEqual(assistant['references'], [])
                self.assertNotIn('answer', terminal)
                self.assertFalse(terminal.get('references'))
                self.assertNotIn(value, json.dumps(terminal))

    @staticmethod
    async def collect(stream):
        return [json.loads(line) async for line in stream]

    async def test_current_reference_is_saved_and_streamed(self):
        await self.exercise(None)

    async def test_changed_and_forged_sources_are_not_saved_or_streamed(self):
        for fault in ('modify', 'delete', 'range', 'wrong_subrange', 'action'):
            with self.subTest(fault=fault):
                await self.exercise(fault)


if __name__ == '__main__':
    unittest.main()
