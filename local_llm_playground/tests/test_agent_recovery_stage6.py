import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from local_llm_playground import agent_recovery as recovery
from single_model_agent.storage import workspace_identity
from single_model_agent.tools import Workspace


class RecoveryStage6Tests(unittest.TestCase):
    def test_unfinished_write_is_never_promoted_from_current_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            target = root / 'note.txt'
            before, after = b'old', b'new'
            backup = root / 'before.bin'
            backup.write_bytes(before)
            row = {'path': 'note.txt', 'before_hash': hashlib.sha256(before).hexdigest(),
                   'intended_hash': hashlib.sha256(after).hexdigest(), 'existed_before': True,
                   'backup': 'before.bin', 'write_completed': False}
            instance = recovery.Recovery.__new__(recovery.Recovery)
            instance.root, instance.workspace = root, Workspace(root)
            instance.identity, instance.chain = workspace_identity(root), ['run']
            instance.applied = {'run': []}
            for content in (before, after, b'other'):
                target.write_bytes(content)
                with patch.object(recovery, '_manifests', return_value=[(root / 'manifest.json', dict(row))]), \
                     patch.object(recovery.ToolRegistry, '_write_manifest') as write:
                    with self.assertRaises(recovery.UncertainWrite):
                        instance.inspect()
                    write.assert_not_called()

    def test_verified_checkpoint_requires_matching_action_and_hashes(self):
        digest = hashlib.sha256(b'new').hexdigest()
        row = {'step': 1, 'write_completed': True, 'verification_status': 'CONTENT_VERIFIED',
               'intended_hash': digest, 'after_hash': digest}
        self.assertTrue(recovery._verified(row))  # Legacy manifest derives action from step.
        self.assertTrue(recovery._verified({**row, 'action_id': '1'}))
        for changes in ({'action_id': '2'}, {'after_hash': '0' * 64},
                        {'verification_status': 'NOT_RUN'}, {'write_completed': False}):
            self.assertFalse(recovery._verified({**row, **changes}))


if __name__ == '__main__':
    unittest.main()
