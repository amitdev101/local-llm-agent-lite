import tempfile
import unittest
from pathlib import Path

from single_model_agent.agent import AgentConfig, RunState, SingleModelAgent, TaskRequirements
from single_model_agent.provider import ModelChunk, _profile_from_metadata


class ScriptedProvider:
    def __init__(self, answers):
        self.answers = iter(answers)

    def metadata(self):
        return _profile_from_metadata('fake.gguf', {}, 32768)

    def stream(self, messages, request):
        yield ModelChunk(reasoning='thinking chunk')
        yield ModelChunk(text=next(self.answers))

    def cancel_current(self, grace_seconds=1.5):
        pass

    def close(self):
        pass


class AgentLogSourceTests(unittest.TestCase):
    def run_script(self, root, answers, goal, callback, stream=None):
        workspace = root / 'workspace'
        workspace.mkdir()
        (workspace / 'settings.txt').write_text('\n' * 8 + 'status_code=VALUE\n', encoding='utf-8')
        agent = SingleModelAgent(AgentConfig(root / 'fake.gguf', workspace, root / 'data'),
                                 provider=ScriptedProvider(answers), read_only=True,
                                 stream_callback=stream, on_log=callback)
        return agent.run(goal, requirements=TaskRequirements(goal, 'read_only', requires_workspace_evidence=True))

    def test_targeted_read_and_stream_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            events, terminal = [], []
            root = Path(tmp)
            result = self.run_script(root, ['ACTION: read_file\npath: settings.txt\nstart_line: 1\nend_line: 2'],
                'What exact status_code is on line 9 of settings.txt?',
                lambda kind, text: events.append((kind, text)), lambda kind, text: terminal.append((kind, text)))
            self.assertEqual(result.state, RunState.COMPLETED, result.message)
            self.assertTrue(any(k == 'decision' and 'targeted range' in t for k, t in events))
            self.assertTrue(any(k == 'tool' for k, _ in events))
            self.assertIn(('reasoning', 'thinking chunk'), events)
            self.assertTrue(any(k == 'output' and t.startswith('ACTION:') for k, t in events))
            self.assertTrue(any(k == 'response' for k, _ in terminal))
            self.assertTrue(all(k in {'output', 'reasoning', 'decision', 'tool', 'status', 'warning'} for k, _ in events))
            for kind, text in events:
                if kind == 'decision':
                    self.assertNotIn(str(root), text)
                    self.assertNotIn('VALUE', text)

    def test_invalid_response_remains_live_and_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = []
            raw = 'ACTION: malformed-secret-model-output !'
            result = self.run_script(Path(tmp), [raw, raw], 'Read settings.txt',
                                     lambda kind, text: events.append((kind, text)))
            self.assertEqual(result.state, RunState.FAILED)
            self.assertEqual([text for kind, text in events if kind == 'output'], [raw, raw])
            self.assertIn('Repeated invalid model response', result.message)
            self.assertTrue(any(kind == 'warning' and 'malformed' in text for kind, text in events))
            self.assertTrue(any(kind == 'decision' and 'stopped' in text for kind, text in events))
            self.assertFalse(any(raw in text for kind, text in events if kind == 'decision'))

    def test_rejection_explains_the_missing_evidence_before_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = []
            result = self.run_script(Path(tmp), ['FINAL: A guess', 'ACTION: read_file\npath: settings.txt',
                                                  'FINAL: Found the value [E1]'], 'Read settings.txt',
                                     lambda kind, text: events.append((kind, text)))
            self.assertEqual(result.state, RunState.COMPLETED, result.message)
            self.assertTrue(any(k == 'warning' and 'known reference' in t for k, t in events))
            self.assertTrue(any(k == 'decision' and '[E1]' in t and 'settings.txt' in t for k, t in events))

    def test_callback_failure_does_not_change_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            def broken(kind, text):
                raise RuntimeError('consumer disconnected')
            result = self.run_script(Path(tmp), ['ACTION: read_file\npath: settings.txt\nstart_line: 9\nend_line: 9'],
                                     'What exact status_code is on line 9 of settings.txt?', broken)
            self.assertEqual(result.state, RunState.COMPLETED, result.message)


if __name__ == '__main__':
    unittest.main()
