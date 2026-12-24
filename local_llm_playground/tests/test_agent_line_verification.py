import json
import tempfile
import unittest
import uuid
from pathlib import Path

from local_llm_playground.tests.test_agent_controller import ScriptedProvider
from single_model_agent.agent import AgentConfig, RunState, SingleModelAgent, TaskRequirements


def read(path, start, end):
    return f'ACTION: read_file\npath: {path}\nstart_line: {start}\nend_line: {end}'


def answer(style, message):
    if style == 'FINAL':
        return 'FINAL: ' + message
    return json.dumps({'name': 'finish', 'arguments': {'message': message}})


class LineVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.workspace = root / 'workspace'
        self.workspace.mkdir()
        self.config = AgentConfig(root / 'fake.gguf', self.workspace, root / 'data', max_steps=4)
        self.value = 'CODE' + uuid.uuid4().hex[:10]
        self.decoy = 'CODE' + uuid.uuid4().hex[:10]
        self.wrong = 'CODE' + uuid.uuid4().hex[:10]
        self.line = 37
        self.path = 'settings.txt'
        self.key = 'status_code'
        (self.workspace / self.path).write_text(
            f'{self.key}={self.decoy}\n' + '\n' * (self.line - 2) +
            f'{self.key}={self.value}\n', encoding='utf-8')
        self.goal = f'What exact {self.key} is on line {self.line} of {self.path}? Cite the line.'

    def run_script(self, actions, *, edit=False, goal=None, observer=None):
        calls = []
        goal = goal or self.goal
        provider = ScriptedProvider(actions)
        agent = SingleModelAgent(self.config, provider=provider, read_only=not edit,
                                 allow_edits=edit, review=(lambda proposal: True) if edit else None,
                                 observer=observer,
                                 stream_callback=lambda kind, text: calls.append(text) if kind == 'response' else None)
        try:
            result = agent.run(goal, requirements=TaskRequirements(
                goal, 'read_only', requires_workspace_evidence=True))
        finally:
            agent.close()
        return result, calls

    def assert_supported(self, result):
        self.assertEqual(result.state, RunState.COMPLETED, result.message)
        self.assertIn(self.value, result.message)
        self.assertNotIn(self.wrong, result.message)
        self.assertNotIn(self.decoy, result.message)
        self.assertTrue(any(ref['path'] == self.path and
                            ref['start_line'] <= self.line <= ref['end_line']
                            for ref in result.references), result.references)

    def test_exact_line_and_spanning_range_are_accepted(self):
        for start, end in ((self.line, self.line), (self.line - 2, self.line + 1), (1, 1)):
            with self.subTest(start=start):
                initial = read(self.path, start, end)
                result, calls = self.run_script([initial])
                self.assert_supported(result)
                self.assertEqual(calls, [initial])
                action = "2" if start == 1 else "1"
                self.assertEqual(result.references, [dict(id="E" + action, action_id=action,
                    path=self.path, start_line=self.line, end_line=self.line)])

    def test_unread_line_guess_and_wrong_value_are_not_accepted(self):
        for style in ('FINAL', 'finish'):
            for start, proposed in ((1, self.wrong), (1, self.value), (self.line, self.wrong)):
                with self.subTest(style=style, start=start, proposed=proposed):
                    reply = answer(style, f'Line {self.line} is {proposed} [E1].')
                    result, calls = self.run_script([read(self.path, start, start), reply, reply],
                                                    goal="Inspect the project and report the code.")
                    self.assertEqual(calls[1:], [reply, reply])
                    self.assertEqual(result.failure_code, "unverified_line")
                    self.assertEqual(result.references, [])

    def test_wrong_path_or_key_cannot_prove_the_requested_fact(self):
        (self.workspace / 'other.txt').write_text(
            '\n' * (self.line - 1) + f'{self.key}={self.value}\n', encoding='utf-8')
        for style in ('FINAL', 'finish'):
            for path, key in (('other.txt', self.key), (self.path, 'other_code')):
                with self.subTest(style=style, path=path, key=key):
                    (self.workspace / self.path).write_text(
                        '\n' * (self.line - 1) + f'{self.key}={self.value}\n', encoding='utf-8')
                    if key != self.key:
                        (self.workspace / self.path).write_text(
                            '\n' * (self.line - 1) + f'{key}={self.value}\n', encoding='utf-8')
                    reply = answer(style, f'Line {self.line} is {self.value} [E1].')
                    result, _ = self.run_script([read(path, self.line, self.line), reply, reply])
                    self.assertEqual(result.failure_code, "unverified_line")

    def test_model_can_correct_after_reading_the_requested_line(self):
        for style in ('FINAL', 'finish'):
            with self.subTest(style=style):
                result, calls = self.run_script([
                    read(self.path, 1, 1),
                    answer(style, f'Line {self.line} is {self.wrong} [E1].'),
                    read(self.path, self.line, self.line),
                    answer(style, f'Line {self.line} is {self.value} [E2].'),
                ], goal="Inspect the project and report the code.")
                self.assertEqual(len(calls), 4)
                self.assert_supported(result)

    def test_reviewed_edit_does_not_substitute_for_line_evidence(self):
        (self.workspace / 'note.txt').write_text('old\n', encoding='utf-8')
        edit = json.dumps({'name': 'edit_file', 'arguments': {'operation': 'patch',
            'path': 'note.txt', 'old_text': 'old', 'new_text': 'new'}})
        reply = answer('finish', f'Line {self.line} is {self.wrong}.')
        result, _ = self.run_script([edit, reply, reply], edit=True,
                                    goal="Update note.txt and report the status code.")
        self.assertEqual((self.workspace / 'note.txt').read_text(encoding='utf-8'), 'new\n')
        self.assertEqual(result.failure_code, "unverified_line")
        self.assertEqual(result.changed_paths, ('note.txt',))

    def test_compound_question_cannot_drop_the_line_or_reason(self):
        goal = f"What exact {self.key} is on line {self.line} of {self.path}, and why?"
        reply = answer('FINAL', f'The {self.key} is {self.wrong} [E1].')
        result, _ = self.run_script([read(self.path, self.line, self.line), reply, reply], goal=goal)
        self.assertEqual(result.failure_code, "unverified_line")

    def test_edit_location_does_not_require_a_separate_read_answer(self):
        (self.workspace / 'note.txt').write_text('old\n', encoding='utf-8')
        edit = json.dumps({'name': 'edit_file', 'arguments': {'operation': 'patch',
            'path': 'note.txt', 'old_text': 'old', 'new_text': 'new'}})
        result, _ = self.run_script([edit, answer('finish', 'Saved note.txt.')], edit=True,
                                    goal='Replace line 1 of note.txt with new.')
        self.assertEqual(result.state, RunState.COMPLETED, result.message)
        self.assertEqual(result.changed_paths, ('note.txt',))

    def test_named_path_and_key_work_with_quotes_and_non_ascii_text(self):
        name = 'test values.txt'
        (self.workspace / name).write_text('flag=wrong\nFlag=résumé = x\n', encoding='utf-8')
        result, _ = self.run_script([read(name, 1, 2)],
                                    goal='In "test values.txt", what is the exact `Flag` on line 2?')
        self.assertEqual(result.state, RunState.COMPLETED, result.message)
        self.assertIn('\nrésumé = x\n', result.message)
        self.assertNotIn('wrong', result.message)
        self.assertEqual(result.references[0]['path'], name)

    def test_no_budget_for_a_followup_cannot_substitute_a_hash_check(self):
        self.config.max_steps = 1
        result, _ = self.run_script([read(self.path, 1, 1)])
        self.assertEqual(result.failure_code, "unverified_line")
        self.assertEqual(result.references, [])

    def test_multiple_lines_use_their_own_read_and_preserve_literal_data(self):
        value = "  café=[E9] ``` <think>  "
        source = self.workspace / self.path
        source.write_text(f'{self.key}={self.decoy}\n{self.key}={value}\n', encoding='utf-8')
        result, calls = self.run_script([read(self.path, 1, 1)],
            goal=f"Report both conflicting values of {self.key} on lines 1 and 2 of {self.path}.")
        self.assertEqual(result.state, RunState.COMPLETED, result.message)
        self.assertEqual(len(calls), 1)
        self.assertIn(f'\n{self.decoy}\n', result.message)
        self.assertIn(f'\n````text\n{value}\n````', result.message)
        self.assertEqual([(r['id'], r['start_line']) for r in result.references], [('E1', 1), ('E2', 2)])

    def test_drift_after_the_read_blocks_completion(self):
        def change_file(event):
            if event.get('name') == 'read_file' and event['status'] == 'OK':
                (self.workspace / self.path).write_text('changed', encoding='utf-8')
        result, _ = self.run_script([read(self.path, self.line, self.line)], observer=change_file)
        self.assertEqual(result.failure_code, "unverified_line")
        self.assertFalse(result.references)

    def test_missing_or_oversized_lines_never_complete_from_the_file_hash(self):
        for source in ('x\n', '\n' * (self.line - 1) + self.key + '=' + 'x' * 20000):
            with self.subTest(size=len(source)):
                (self.workspace / self.path).write_text(source, encoding='utf-8')
                result, calls = self.run_script([read(self.path, 1, self.line)])
                self.assertEqual(result.failure_code, "unverified_line")
                self.assertEqual(len(calls), 1)
                self.assertFalse(result.references)


if __name__ == '__main__':
    unittest.main()
