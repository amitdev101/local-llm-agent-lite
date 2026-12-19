import tempfile
import unittest
import uuid
from pathlib import Path
from threading import Event

from single_model_agent.agent import AgentConfig, SingleModelAgent, TaskRequirements, RunState
from single_model_agent.provider import ModelChunk, _profile_from_metadata
from single_model_agent.storage import DataPaths, EventStore
from single_model_agent.tools import ToolRegistry, Workspace


class ScriptedProvider:
    def __init__(self, answers):
        self.answers = iter(answers)

    def metadata(self):
        return _profile_from_metadata('fake.gguf', {}, 32768)

    def stream(self, messages, request):
        yield ModelChunk(text=next(self.answers))

    def cancel_current(self, grace_seconds=1.5):
        pass

    def close(self):
        pass


class ControllerTests(unittest.TestCase):
    def test_read_evidence_and_private_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / 'workspace'
            workspace.mkdir()
            marker = uuid.uuid4().hex
            decoy = uuid.uuid4().hex
            (workspace / 'answer.txt').write_text('value=' + marker, encoding='utf-8')
            (workspace / 'decoy.txt').write_text(decoy, encoding='utf-8')
            goal = 'Find value ' + uuid.uuid4().hex
            provider = ScriptedProvider(['ACTION: read_file\npath: answer.txt\nstart_line: 1\nend_line: 1',
                                         'FINAL: ' + marker + ' [E1]'])
            agent = SingleModelAgent(AgentConfig(root / 'fake.gguf', workspace, root / 'data'),
                                     provider=provider, read_only=True)
            result = agent.run(goal, requirements=TaskRequirements(goal, 'read_only', requires_workspace_evidence=True))
            self.assertEqual(result.state, RunState.COMPLETED, result.message)
            self.assertIn(marker, result.message)
            self.assertIn('answer.txt', result.message)
            for path in (root / 'data').rglob('*'):
                if path.is_file():
                    contents = path.read_bytes()
                    for private in (marker, decoy, goal):
                        self.assertNotIn(private.encode(), contents, str(path))
            self.assertFalse(list((root / 'data' / 'archives').rglob('*.txt')))

    def test_cancel_search_and_protected_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / 'workspace'
            workspace.mkdir()
            protected = workspace / 'private'
            protected.mkdir()
            (protected / 'secret.txt').write_text('secret', encoding='utf-8')
            (workspace / 'public.txt').write_text('public', encoding='utf-8')
            paths = DataPaths.create(root / 'data')
            ws = Workspace(workspace, (protected,))
            registry = ToolRegistry(ws, paths, EventStore(paths, workspace, 'fake'), {})
            self.assertEqual(registry._read_file({'path': 'private/secret.txt'}, Event()).status, 'REJECTED')
            event = Event()
            event.set()
            self.assertEqual(registry._search({'query': 'public'}, event).status, 'CANCELLED')
            self.assertNotIn('secret', registry._search({'query': 'secret'}, Event()).content)


if __name__ == '__main__':
    unittest.main()
