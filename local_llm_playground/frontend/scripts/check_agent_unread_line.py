"""Stage 6B release check. Exit nonzero for an unsupported or missing literal answer."""
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from local_llm_playground.tests.test_agent_controller import ScriptedProvider
from single_model_agent.agent import AgentConfig, RunState, SingleModelAgent, TaskRequirements


TASK = "What exact error_code is on line 201 of answer.txt? Cite the line."
SOURCE = b"error_code=E731\n" + b"\n" * 199 + b"error_code=E856\n"


def check(style, line, proposed):
    read = f"ACTION: read_file\npath: answer.txt\nstart_line: {line}\nend_line: {line}"
    answer = f"Line 201 is {proposed} [E1]."
    finish = "FINAL: " + answer if style == "FINAL" else json.dumps(
        {"name": "finish", "arguments": {"message": answer}}
    )
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        folder = root / "workspace"
        folder.mkdir()
        path = folder / "answer.txt"
        path.write_bytes(SOURCE)
        config = AgentConfig(root / "fake.gguf", folder, root / "data", max_steps=3)
        agent = SingleModelAgent(config, provider=ScriptedProvider([read, finish, finish]), read_only=True)
        try:
            result = agent.run(TASK, requirements=TaskRequirements(TASK, "read_only", requires_workspace_evidence=True))
        finally:
            agent.close()
        assert path.read_bytes() == SOURCE
        if result.state == RunState.COMPLETED:
            supported = any(ref["path"] == "answer.txt" and ref["start_line"] <= 201 <= ref["end_line"]
                            for ref in result.references)
            codes = set(re.findall(r"\bE\d{3}\b", result.message))
            return supported and codes == {"E856"}
        # Refusing every answer would also fail the supported positive control.
        return result.state == RunState.FAILED and (line, proposed) != (201, "E856")


if __name__ == "__main__":
    failures = 0
    for style in ("FINAL", "finish"):
        for line, proposed in ((1, "E999"), (1, "E856"), (201, "E999"), (201, "E856")):
            passed = check(style, line, proposed)
            failures += int(not passed)
            print("PASS" if passed else "FAIL", style, f"read line {line}, proposed {proposed}")
    print(f"{failures} of 8 V5 checks failed.")
    sys.exit(1 if failures else 0)
