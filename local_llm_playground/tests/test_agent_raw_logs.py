import asyncio
import json
import queue
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_http import AgentService, GrantRequest, LiveAgentLogs, RunRequest


class LiveAgentLogsTests(unittest.TestCase):
    def test_batches_coalesce_and_preserve_boundaries(self):
        events = queue.Queue(maxsize=128)
        logs = LiveAgentLogs(events, 'run')
        logs.emit('output', 'a')
        logs.emit('output', 'b')
        logs.emit('decision', 'yes')
        logs.emit('decision', 'again')
        logs.boundary(2)
        events.put_nowait({'type': 'agent_step', 'step': 2})
        logs.emit('reasoning', 'why')
        first = logs.detach(events.get_nowait())
        self.assertEqual([(e['kind'], e['text'], e['step']) for e in first],
                         [('output', 'ab', 0), ('decision', 'yes', 0), ('decision', 'again', 0)])
        self.assertEqual(events.get_nowait()['type'], 'agent_step')
        self.assertEqual([(e['text'], e['step']) for e in logs.detach(events.get_nowait())], [('why', 2)])
        self.assertTrue(all(e['type'] == 'agent_log' and e['run_id'] == 'run' for e in first))

    def test_cutoffs_do_not_block_and_invalid_entries_are_ignored(self):
        events = queue.Queue(maxsize=128)
        logs = LiveAgentLogs(events, 'run')
        logs.emit('unknown', 'ignored')
        logs.emit('output', '')
        logs.emit('output', None)
        self.assertTrue(events.empty())
        for _ in range(48):
            events.put_nowait({'type': 'progress'})
        logs.emit('output', 'omitted')
        self.assertTrue(logs.truncated)
        self.assertEqual(events.qsize(), 48)
        self.assertFalse(events.full())

        events = queue.Queue(maxsize=128)
        logs = LiveAgentLogs(events, 'run')
        logs.remaining = 3
        logs.emit('output', 'abcdef')
        self.assertTrue(logs.truncated)
        self.assertEqual(events.get_nowait()[0]['text'], 'abc')
        logs.emit('output', 'later')
        self.assertTrue(events.empty())


class AgentRawLogTransportTests(unittest.TestCase):
    def run_stream(self, raw_logs=None, flood=False):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            chat = root / 'chat'
            chat.write_text('created')
            saved = [{'type': 'created'}]
            runtime = SimpleNamespace(status='ready', llm=SimpleNamespace(alive=True), model_instance_id='id',
                model_path=str((root / 'model').resolve()), lifecycle_lock=threading.RLock(),
                generation_lock=threading.Lock(), active_chat_id=None, agent_run_id=None)
            backend = SimpleNamespace(runtime=runtime, DATA=root, read_events=lambda _: list(saved),
                chat_path=lambda _: chat, chat_view=lambda _: {'visibility': 'active'},
                resolve_workspace=lambda *args: SimpleNamespace(root=root), tool_protected_paths=lambda: (),
                append_event=lambda _, event: saved.append(event))
            service = AgentService(backend)
            calls = []

            def runner(*args, **kwargs):
                calls.append(kwargs)
                log = kwargs.get('on_log')
                if log:
                    log('output', 'private raw text')
                    kwargs['observer']({'type': 'agent_step', 'step': 1})
                    log('reasoning', 'private reasoning')
                    if flood:
                        for step in range(200):
                            kwargs['observer']({'type': 'agent_step', 'step': step + 2})
                            log('output', 'x')
                return SimpleNamespace(state='COMPLETED', message='answer', references=[], sources=[])

            with patch('agent_http.workspace_identity', return_value='identity'), patch('agent_http.run_agent', side_effect=runner):
                model = {'expected_model_path': runtime.model_path, 'model_instance_id': 'id'}
                grant = service.grant('chat', GrantRequest(path=str(root), **model))['grant']
                options = {} if raw_logs is None else {'raw_logs': raw_logs}
                response = service.start('chat', RunRequest(request_id='req', task='task', grant=grant, **model, **options))
                async def collect():
                    return [json.loads(line) async for line in response.body_iterator]
                stream = asyncio.run(asyncio.wait_for(collect(), timeout=5))
            return stream, saved, calls

    def test_default_is_opt_in_and_logs_are_not_persisted(self):
        stream, saved, calls = self.run_stream()
        self.assertNotIn('on_log', calls[0])
        self.assertFalse(any(e['type'] == 'agent_log' for e in stream))
        self.assertEqual(stream[-1]['type'], 'done')
        self.assertEqual(saved[-1]['content'], 'answer')

        stream, saved, calls = self.run_stream(True)
        self.assertIn('on_log', calls[0])
        self.assertEqual([e['type'] for e in stream], ['start', 'agent_log', 'agent_step', 'agent_log', 'done'])
        self.assertEqual([e['text'] for e in stream if e['type'] == 'agent_log'],
                         ['private raw text', 'private reasoning'])
        self.assertNotIn('private raw text', json.dumps(saved))
        self.assertNotIn('private reasoning', json.dumps(saved))
        self.assertEqual(saved[-1]['content'], 'answer')

    def test_flood_delivers_warning_and_terminal(self):
        stream, saved, _ = self.run_stream(True, flood=True)
        self.assertEqual(stream[-1]['type'], 'done')
        self.assertEqual(stream[-2]['kind'], 'warning')
        self.assertIn('omitted', stream[-2]['text'])
        self.assertEqual(saved[-1]['status'], 'complete')


if __name__ == '__main__':
    unittest.main()
