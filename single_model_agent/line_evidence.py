"""Evidence for literal file lookups in browser Agent runs."""
from __future__ import annotations

import re
from dataclasses import dataclass

try:
    from .tools import MAX_FILE_BYTES, ToolResult, Workspace, sha256_bytes
except ImportError:  # Direct execution through main.py.
    from tools import MAX_FILE_BYTES, ToolResult, Workspace, sha256_bytes


def current_lines(workspace: Workspace, relative: str, fingerprint: str) -> list[str] | None:
    """Recheck the bounded file version without granting any new citation."""
    try:
        path = workspace.resolve(relative, file_required=True)
        if workspace.relative(path) != relative:
            return None
        with path.open("rb") as source:
            data = source.read(MAX_FILE_BYTES + 1)
        if len(data) <= MAX_FILE_BYTES and sha256_bytes(data) == fingerprint:
            return data.decode("utf-8").splitlines()
    except (OSError, ValueError, RuntimeError):
        pass
    return None


@dataclass(frozen=True)
class ReadEvidence:
    """The exact contiguous excerpt delivered by one successful action."""

    run_id: str
    action_id: str
    path: str
    fingerprint: str
    start_line: int
    lines: tuple[str, ...]

    @property
    def end_line(self) -> int:
        return self.start_line + len(self.lines) - 1

    @classmethod
    def capture(cls, run_id: str, action_id: str, target: str | None, args: dict,
                result: ToolResult) -> ReadEvidence | None:
        metadata = result.metadata
        if (result.status != "OK" or not target or not metadata or metadata.get("path") != target
                or not isinstance(metadata.get("fingerprint"), str)
                or len(result.content) + 32 > 16_384):
            return None
        start, end = metadata.get("start_line"), metadata.get("end_line")
        if (type(start) is not int or type(end) is not int or start != args.get("start_line", 1)
                or start < 1 or end < start or end > args.get("end_line", 200)):
            return None
        numbered = result.content.split("\n")
        if len(numbered) != end - start + 1:
            return None
        lines = []
        for number, item in enumerate(numbered, start):
            prefix = f"{number}: "
            if not item.startswith(prefix):
                return None
            lines.append(item[len(prefix):])
        return cls(run_id, action_id, target, metadata["fingerprint"], start, tuple(lines))

    def covers_snapshot(self, lines: list[str], run_id: str) -> bool:
        return self.run_id == run_id and lines[self.start_line - 1:self.end_line] == list(self.lines)

    def current(self, workspace: Workspace, run_id: str) -> bool:
        lines = current_lines(workspace, self.path, self.fingerprint)
        return lines is not None and self.covers_snapshot(lines, run_id)

    def line(self, number: int) -> str | None:
        if self.start_line <= number <= self.end_line:
            return self.lines[number - self.start_line]
        return None


@dataclass(frozen=True)
class Citation:
    """Keep the precise published interval separate from the wider read."""
    tag: str
    read: ReadEvidence
    number: int | None = None

    def display(self) -> dict[str, object]:
        if self.number is not None and self.read.line(self.number) is None:
            raise ValueError("Cannot cite a line outside the read.")
        return {"id": self.tag, "action_id": self.read.action_id, "path": self.read.path,
                "start_line": self.number or self.read.start_line, "end_line": self.number or self.read.end_line}


# Only answer a complete literal request automatically. Never infer a simple
# lookup from a clause inside a request for an edit, explanation or runtime value.
_PATH = r'(?P<path>`[^`\r\n]+`|"[^"\r\n]+"|\'[^\'\r\n]+\'|[\w./\\-]+?)'
_LINES = r'lines?\s*#?(?P<first>[1-9][0-9]{0,8})(?:\s+(?:and|&)\s+(?:line\s+)?(?P<second>[1-9][0-9]{0,8}))?'
_KEY = r'(?P<key>`[\w.-]+`|[\w.-]+)'
_CITE = r'[.?!]?(?:\s+(?:please\s+)?cite (?:the )?(?:supporting )?(?:lines?|source|line or lines)[.!]?)?'
_REQUEST = re.compile(
    r"(?:please\s+)?(?:what(?:'s|\s+(?:is|are))?|show(?:\s+me)?|read|give(?:\s+me)?|report|list|find|get)\s+"
    r'(?:(?:the|both|exact|literal|conflicting)\s+)*(?:values?\s+(?:of|for)\s+)?'
    rf'(?:{_KEY}\s+(?:values?\s+)?(?:(?:is|are)\s+)?)?(?:(?:on|at|from)\s+)?'
    rf'{_LINES}\s+(?:of|in|from)\s+(?:the\s+file\s+)?{_PATH}{_CITE}',
    re.IGNORECASE,
)
_CONTENTS = re.compile(rf'what does {_LINES}\s+(?:of|in)\s+{_PATH}\s+(?:say|contain|read){_CITE}', re.I)
_LINE = re.compile(r'(?:\blines?\s*[:#]?\s*|#L|\.[a-z]\w{0,15}:)[0-9]+\b', re.I)


def mentions_line(text: str) -> bool:
    return _LINE.search(text) is not None


def requests_line_fact(text: str) -> bool:
    # A line can be an edit location rather than a requested observation.
    if not mentions_line(text):
        return False
    edit = re.match(r"(?:please\s+)?(?:edit|replace|change|delete|remove|insert|update|patch)\b", text.strip(), re.I)
    return not edit or bool(re.search(r"\?|\b(?:what|which|show|report|tell|read|explain|verify|and|then)\b", text, re.I))


@dataclass(frozen=True)
class LineLookup:
    path: str
    numbers: tuple[int, ...]
    key: str | None

    @classmethod
    def parse(cls, question: str) -> LineLookup | None:
        question = question.strip()
        # Normalize the file-first wording without dropping any other clauses.
        prefix = re.fullmatch(rf'in\s+{_PATH},\s*(?P<body>.+?{_LINES})(?P<tail>{_CITE})', question, re.I)
        if prefix:
            question = f"{prefix['body']} of {prefix['path']}{prefix['tail']}"
        match = _REQUEST.fullmatch(question) or _CONTENTS.fullmatch(question)
        if not match:
            return None
        numbers = tuple(int(part) for part in match.group("first", "second") if part)
        key = (match.groupdict().get("key") or "").strip("`")
        if key.lower() in {"on", "at", "from"}:
            key = ""
        path = match["path"]
        return cls(path[1:-1] if path[0] in "`\"'" else path, numbers, key or None)

    def value(self, read: ReadEvidence, number: int) -> str | None:
        line = read.line(number)
        if line is None or not self.key:
            return line
        key, separator, value = line.partition("=")
        return value if separator and key == self.key else None

    def matches(self, answer: str, facts: dict[int, tuple[str, str]]) -> bool:
        """Check proposals separately, even when the controller can answer first."""
        claims = []
        for number in self.numbers:
            tag, value = facts[number]
            claims.append(f"Line {number} is {value} [{tag}].")
        if len(claims) == 1:
            tag, value = facts[self.numbers[0]]
            if answer.strip() in {f"{value} [{tag}]", f"{value} [{tag}]."}:
                return True
        return answer.strip() in {" ".join(claims), " ".join(claims).removesuffix(".")}


def supported_line_claims(answer: str, reads: dict[str, ReadEvidence]) -> bool:
    """For volunteered line literals, require a separate matching source per claim."""
    remaining = answer.strip()
    while remaining:
        match = re.match(
            r'line\s*#?(\d{1,9})\s*(?:is\b|contains\b|reads\b|[:=])\s*(.*?)\s*\[(E\d+)\][.]?(?:\s+|$)',
            remaining, re.I,
        )
        if not match:
            return False
        number, value, tag = match.groups()
        source = reads.get(tag)
        line = source.line(int(number)) if source else None
        if line is None or not (value == line or ("=" in line and value == line.partition("=")[2])):
            return False
        remaining = remaining[match.end():]
    return True


def literal_block(value: str) -> str:
    # A read may contain citation tags or Markdown. Never parse it as model output.
    longest = max((len(run) for run in re.findall(r"`+", value)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{value}\n{fence}"
