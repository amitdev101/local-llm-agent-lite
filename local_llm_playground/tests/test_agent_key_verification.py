import json
import tempfile
import unittest
from pathlib import Path

from local_llm_playground.tests.test_agent_controller import ScriptedProvider
from single_model_agent.agent import AgentConfig, RunState, SingleModelAgent, TaskRequirements
from single_model_agent.protocol import FinalMessage, ToolCall, parse_response


SINGULAR = 'What is the exact error_code in answer.txt? Cite the supporting line or lines.'
CONFLICTS = 'Report all conflicting values of error_code in answer.txt. Cite the supporting lines.'


def read(start=1, end=1):
    return f'ACTION: read_file\npath: answer.txt\nstart_line: {start}\nend_line: {end}'


class KeyVerificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.workspace = root / 'workspace'
        self.workspace.mkdir()
        self.path = self.workspace / 'answer.txt'
        self.config = AgentConfig(root / 'fake.gguf', self.workspace, root / 'data', max_steps=6)

    def run_script(self, content, actions, goal=SINGULAR, observer=None):
        self.path.write_text(content, encoding='utf-8')
        calls = []
        agent = SingleModelAgent(self.config, provider=ScriptedProvider(actions), read_only=True,
                                 observer=observer,
                                 stream_callback=lambda kind, text: calls.append(text) if kind == 'response' else None)
        try:
            result = agent.run(goal, requirements=TaskRequirements(goal, 'read_only',
                                                                    requires_workspace_evidence=True))
        finally:
            agent.close()
        return result, calls

    def assert_lines(self, result, *lines):
        for line in lines:
            self.assertTrue(any(r['path'] == 'answer.txt' and r['start_line'] <= line <= r['end_line']
                                for r in result.references), result.references)

    def test_unique_key_ignores_similar_keys_and_case(self):
        content = 'other_code=DECOY\nError_code=CASE\nerror_code_extra=SUFFIX\nerror_code=RIGHT\n'
        result, calls = self.run_script(content, [read()])
        self.assertEqual(result.state, RunState.COMPLETED, result.message)
        self.assertIn('RIGHT', result.message)
        for value in ('DECOY', 'CASE', 'SUFFIX'):
            self.assertNotIn(value, result.message)
        self.assert_lines(result, 4)
        self.assertEqual(calls, [read()])

    def test_absent_exact_key_is_reported_after_complete_scan(self):
        result, calls = self.run_script('Error_code=CASE\nerror_code_extra=OTHER\n', [read()])
        self.assertEqual(result.state, RunState.COMPLETED, result.message)
        self.assertRegex(result.message.lower(), r'(no|not found|absent)')
        self.assertNotIn('CASE', result.message)
        self.assertNotIn('OTHER', result.message)
        self.assertEqual(calls, [read()])

    def test_identical_duplicates_and_literal_value(self):
        value = '  café=[E9] ``` <think>  '
        result, calls = self.run_script(f'error_code={value}\nerror_code={value}\n', [read()])
        self.assertEqual(result.state, RunState.COMPLETED, result.message)
        self.assertIn(value, result.message)
        self.assertEqual(result.message.count(value), 1)
        self.assertIn('agree', result.message)
        self.assert_lines(result, 1, 2)
        self.assertEqual(calls, [read()])

    def test_conflicts_in_both_orders_and_both_questions(self):
        for goal in (SINGULAR, CONFLICTS):
            for first, second in (('ALPHA', 'BETA'), ('BETA', 'ALPHA')):
                with self.subTest(goal=goal, first=first):
                    result, calls = self.run_script(f'error_code={first}\nerror_code={second}\n', [read()], goal)
                    if goal == SINGULAR:
                        self.assertEqual(result.state, RunState.FAILED, result.message)
                        self.assertEqual(result.failure_code, 'ambiguous_key')
                        self.assertRegex(result.message.lower(), r'conflict')
                        self.assertRegex(result.message.lower(), r'precedence')
                        self.assertFalse(result.references)
                        self.assertEqual(calls, [read()])
                        continue
                    self.assertEqual(result.state, RunState.COMPLETED, result.message)
                    self.assertIn(first, result.message)
                    self.assertIn(second, result.message)
                    self.assert_lines(result, 1, 2)
                    self.assertEqual(calls, [read()])

    def test_adjacent_conflicts_past_default_read_boundary(self):
        content = 'filler\n' * 200 + 'error_code=ALPHA\nerror_code=BETA\n'
        result, calls = self.run_script(content, [read(1, 200)], CONFLICTS)
        self.assertEqual(result.state, RunState.COMPLETED, result.message)
        self.assertIn('ALPHA', result.message)
        self.assertIn('BETA', result.message)
        self.assert_lines(result, 201, 202)
        # Adjacent lines should be covered together by a read, not independently guessed.
        ids_201 = {r['action_id'] for r in result.references if r['start_line'] <= 201 <= r['end_line']}
        ids_202 = {r['action_id'] for r in result.references if r['start_line'] <= 202 <= r['end_line']}
        self.assertTrue(ids_201 & ids_202, result.references)
        self.assertEqual(calls, [read(1, 200)])

    def test_changed_source_during_reads_cannot_complete_with_stale_values(self):
        def change(event):
            if event.get('name') == 'read_file' and event.get('status') == 'OK':
                self.path.write_text('error_code=CHANGED\n', encoding='utf-8')
        result, _ = self.run_script('error_code=OLD\n', [read()], observer=change)
        self.assertNotEqual(result.state, RunState.COMPLETED, result.message)
        self.assertFalse(result.references)

    def test_drift_between_actions_invalidates_the_search(self):
        def change(event):
            if event.get('type') == 'agent_step' and event.get('step') == 2:
                self.path.write_text('other=DECOY\nerror_code=NEW\n', encoding='utf-8')
        result, _ = self.run_script('other=DECOY\nerror_code=OLD\n', [read()], observer=change)
        self.assertEqual(result.failure_code, 'unverified_key')
        self.assertFalse(result.references)

    def test_large_adjacent_assignments_are_split_within_budget(self):
        values = ('a' * 9000, 'b' * 9000)
        content = 'other=DECOY\n' + ''.join(f'error_code={value}\n' for value in values)
        result, calls = self.run_script(content, [read(1, 200)], CONFLICTS)
        self.assertEqual(result.state, RunState.COMPLETED, result.message[:100])
        self.assertEqual(len(calls), 1)
        self.assertEqual([(r['action_id'], r['start_line']) for r in result.references], [('2', 2), ('3', 3)])
        for value in values:
            self.assertIn(value, result.message)
        self.config.max_steps = 2
        result, _ = self.run_script(content, [read(1, 200)], CONFLICTS)
        self.assertEqual(result.failure_code, 'unverified_key')
        self.assertFalse(result.references)

    def test_incomplete_and_structured_files_never_supply_a_literal(self):
        for content in ('', '  \n', 'error_code=' + 'x' * 17000, 'error_code: E1\n',
                        '[section]\nerror_code=E1\n', 'error_code=${runtime}\n',
                        'error_code=E1\nerror_code = E2\n'):
            with self.subTest(prefix=content[:20]):
                result, _ = self.run_script(content, [read(1, 200)])
                self.assertEqual(result.state, RunState.FAILED)
                self.assertIn(result.failure_code, ('unverified_key', 'unsupported_key_format'))
                self.assertFalse(result.references)

    def test_wrong_file_cannot_satisfy_either_answer_path(self):
        (self.workspace / 'other.txt').write_text('error_code=WRONG\n', encoding='utf-8')
        for reply in ('FINAL: WRONG [E1]', json.dumps({'name':'finish', 'arguments':{'message':'WRONG [E1]'}})):
            result, calls = self.run_script('error_code=RIGHT\n',
                [read().replace('answer.txt', 'other.txt'), reply, reply])
            self.assertEqual(len(calls), 3)
            self.assertEqual(result.failure_code, 'unverified_key')
            self.assertFalse(result.references)

    def test_proposals_checked_even_when_the_controller_finishes_first(self):
        for content in ('error_code=E17\nlast_error_code=E42\n', 'error_code=E17\nerror_code=E42\n'):
            self.path.write_text(content, encoding='utf-8')
            agent = SingleModelAgent(self.config, provider=ScriptedProvider([read(1, 2)]), read_only=True)
            self.addCleanup(agent.close)
            goal = SINGULAR + ' If the file gives conflicting values, say so.'
            result = agent.run(goal, requirements=TaskRequirements(goal, 'read_only', requires_workspace_evidence=True))
            self.assertEqual(result.state, RunState.COMPLETED, result.message)
            for message in ('E17 [E1]', 'E42 [E1]', 'E17 [E9]', 'E17 [E1] because the server changed'):
                for raw in ('FINAL: ' + message, json.dumps({'name': 'finish', 'arguments': {'message': message}})):
                    parsed = parse_response(raw, agent.provider.metadata().parser_name)
                    self.assertIsInstance(parsed, (FinalMessage, ToolCall))
                    answer = parsed.content if isinstance(parsed, FinalMessage) else parsed.arguments['message']
                    accepted, _ = agent._completion_allowed(answer)
                    self.assertEqual(accepted, message == 'E17 [E1]' and 'last_error_code' in content, raw)

    def test_compound_and_effective_questions_are_not_auto_answered(self):
        for goal in ('What is the exact error_code in answer.txt, and why was it changed?',
                     'What is the effective error_code in answer.txt? Cite the supporting lines.'):
            with self.subTest(goal=goal):
                reply = 'FINAL: I cannot determine the requested explanation or precedence. [E1]'
                result, calls = self.run_script('error_code=VALUE\n', [read(), reply], goal)
                self.assertEqual(calls, [read(), reply])
                self.assertNotIn('why it was changed: VALUE', result.message)

    def test_generic_find_code_remains_supported(self):
        reply = 'FINAL: VALUE [E1]'
        result, calls = self.run_script('error_code=VALUE\n', [read(), reply], 'Find code')
        self.assertEqual(result.state, RunState.COMPLETED, result.message)
        self.assertIn('VALUE', result.message)
        self.assertEqual(calls, [read(), reply])


if __name__ == '__main__':
    unittest.main()
