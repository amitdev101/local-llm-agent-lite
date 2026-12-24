"""Whole-file checks for an exact key in flat UTF-8 assignment files."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

try:
    from .line_evidence import Citation, ReadEvidence, current_lines, literal_block, _PATH, _KEY, _CITE
    from .tools import MAX_READ_LINES, Workspace
except ImportError:  # Direct execution through main.py.
    from line_evidence import Citation, ReadEvidence, current_lines, literal_block, _PATH, _KEY, _CITE
    from tools import MAX_READ_LINES, Workspace

# Match the whole task. In particular, never drop a request to explain, edit
# or determine the runtime value by treating its first clause as a lookup.
_REQUEST = re.compile(
    r"(?:please\s+)?(?:what(?:'s|\s+is|\s+are)|find|show(?:\s+me)?|report|list|get|give(?:\s+me)?)\s+"
    r"(?:the\s+)?(?P<plural>(?:all|both|conflicting)\s+)?(?:conflicting\s+)?"
    r"(?P<literal>(?:exact|literal)\s+)?(?:(?P<values>values?)\s+(?:of|for)\s+)?"
    rf"(?:key\s+)?{_KEY}(?:\s+(?P<suffix>values?))?\s+(?:in|from)\s+(?:the\s+file\s+)?{_PATH}{_CITE}"
    r"(?P<report>\s+if (?:the file gives|there are) conflicting values,? (?:say so|report them|list them)[.!]?)?",
    re.I,
)
# Keep the shortcut out of source code and formats with their own semantics.
_FLAT_SUFFIXES = {".txt", ".conf", ".cfg", ".ini", ".properties", ""}
_INTERPOLATION = re.compile(r"\$\{|\$\(|\$[A-Za-z_]|%\([^)]+\)[a-z]|\{\{")
_MAX_REFERENCES = 128  # Version 1 saved Agent history limit.

KEY_FAILURES = {
    "ambiguous_key": "I need a precedence rule to choose one. Ask for all values to see each definition.",
    "unsupported_key_format": "I can only verify literal keys in a flat file with key=value assignments.",
    "unverified_key": "I couldn't verify every definition of the requested key in a current file read.",
}


def key_failure_message(code: str, sources: tuple[Citation, ...]) -> str:
    if code == "ambiguous_key":
        numbers = ", ".join(str(source.number) for source in sources)
        return f"Conflicting values appear on lines {numbers}. {KEY_FAILURES[code]}"
    return KEY_FAILURES[code]


@dataclass(frozen=True)
class KeyAnswer:
    """A lookup either needs a real read, has a verified answer, or stops."""

    citations: tuple[Citation, ...] = ()
    values: tuple[str, ...] = ()
    next_range: tuple[int, int] | None = None
    failure: str | None = None

    def accepts(self, message: str) -> bool:
        # A proposal that picks a single definition cannot prove an absence,
        # duplicates, or a conflict. The controller renders those cases itself.
        if len(self.values) != 1 or self.failure or self.next_range:
            return False
        expected = f"{self.values[0]} [{self.citations[0].tag}]"
        return message in (expected, expected + ".")

    def render(self, key: str) -> str:
        if not self.values:
            return f"No exact `{key}=` assignment was found in the file."
        groups: dict[str, list[str]] = {}
        for value, citation in zip(self.values, self.citations, strict=True):
            groups.setdefault(value, []).append(f"Line {citation.number} [{citation.tag}]")
        sections = []
        if len(groups) > 1:
            sections.append(f"Conflicting values for `{key}`. The file does not establish precedence.")
        elif len(self.values) > 1:
            sections.append(f"All {len(self.values)} definitions of `{key}` agree.")
        for value, sources in groups.items():
            sections.append(", ".join(sources) + "\n\n" + literal_block(value))
        return "\n\n".join(sections)


@dataclass(frozen=True)
class KeyLookup:
    path: str
    key: str
    report_all: bool

    @classmethod
    def parse(cls, question: str) -> KeyLookup | None:
        match = _REQUEST.fullmatch(question.strip())
        if not match:
            return None
        path = match["path"]
        if path[0] in "`\"'":
            path = path[1:-1]
        key = match["key"].strip("`")
        if not key or Path(path).suffix.lower() not in _FLAT_SUFFIXES:
            return None
        # Avoid interpreting ordinary project questions like "Find code in
        # notes.txt" as a demand for the assignment code=.
        if not (match["literal"] or match["values"] or match["suffix"] or match["plural"]
                or match["report"] or "`" in match["key"] or "_" in key):
            return None
        report = bool(match["report"] or match["plural"] or
                      (match["values"] or match["suffix"] or "").lower() == "values")
        return cls(path, key, report)

    def inspect(self, workspace: Workspace, run_id: str, path: str, fingerprint: str,
                reads: dict[str, ReadEvidence]) -> KeyAnswer:
        lines = current_lines(workspace, path, fingerprint)
        if lines is None:
            return KeyAnswer(failure="unverified_key")

        # Scan all lines for uniqueness, including lines outside the read
        # window. These numbers are candidates only, never evidence to cite.
        numbers = []
        first = None
        plain_text = Path(path).suffix.lower() == ".txt"
        for number, line in enumerate(lines, 1):
            if not line.strip() or line.lstrip().startswith(("#", ";")):
                continue
            name, separator, value = line.partition("=")
            # A plain text document can contain unrelated labels between
            # assignments. In a properties file a bare key can define a value.
            if plain_text and not separator and name != self.key and re.fullmatch(r"[\w.-]+", name):
                continue
            if (not separator or not re.fullmatch(r"[\w.-]+", name) or "\x00" in line
                    or _INTERPOLATION.search(value) or line.endswith("\\")):
                return KeyAnswer(failure="unsupported_key_format")
            first = first or number
            if name == self.key:
                numbers.append(number)
                if len(numbers) > _MAX_REFERENCES:
                    return KeyAnswer(failure="unverified_key")

        sources = {}
        for tag, read in reads.items():
            if read.path != path:
                continue
            if read.fingerprint != fingerprint or not read.covers_snapshot(lines, run_id):
                return KeyAnswer(failure="unverified_key")
            sources[tag] = read

        # Absence is a whole-snapshot fact. Link only an actual excerpt of
        # that version, never a fictitious range for the rest of the file.
        if not numbers:
            if first is None:
                return KeyAnswer(failure="unverified_key")
            if sources:
                tag, read = next(iter(sources.items()))
                return KeyAnswer(citations=(Citation(tag, read),))
            return KeyAnswer(next_range=(first, first))

        citations, values = [], []
        for index, number in enumerate(numbers):
            for tag, read in sources.items():
                line = read.line(number)
                if line is not None:
                    citations.append(Citation(tag, read, number))
                    values.append(line.partition("=")[2])
                    break
            else:
                # Combine adjacent matches up to the same excerpt limits as
                # the browser. A single clipped line cannot support an answer.
                end, size = number - 1, 0
                for candidate in numbers[index:]:
                    if candidate != end + 1 or candidate - number >= MAX_READ_LINES:
                        break
                    size += len(f"{candidate}: {lines[candidate - 1]}") + int(candidate != number)
                    if size + 32 > 16_384:
                        break
                    end = candidate
                if end < number:
                    return KeyAnswer(failure="unverified_key")
                return KeyAnswer(next_range=(number, end))
        if not self.report_all and len(set(values)) > 1:
            return KeyAnswer(citations=tuple(citations), failure="ambiguous_key")
        return KeyAnswer(tuple(citations), tuple(values))
