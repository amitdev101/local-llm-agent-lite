"""Private browser recovery records. Transcripts and backups convey no authority."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from single_model_agent.storage import DataPaths, EventStore, utc_now, workspace_identity
from single_model_agent.tools import MAX_FILE_BYTES, ToolRegistry


class UncertainWrite(ValueError):
    """A started write has no durable verification and cannot be replayed."""


def _verified(row):
    step = row.get("step")
    action = row.get("action_id", str(step))
    digest = row.get("intended_hash")
    return (type(step) is int and step > 0 and action == str(step)
            and row.get("write_completed") is True
            and row.get("verification_status") == "CONTENT_VERIFIED"
            and isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest) is not None
            and row.get("after_hash") == digest)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _model_key(path):
    path = Path(path).resolve()
    # Test workers and in-memory model providers may have no local artifact.
    if not path.exists():
        return _digest(str(path))
    stat = path.stat()
    return _digest([str(path), stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns])


def _direct(path):
    if path.is_symlink() or path.resolve() != path:
        raise ValueError("Unexpected redirect in Agent storage")
    return path


def _hash_file(path):
    _direct(path)
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("File changed")
    with path.open("rb") as stream:
        data = stream.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("File changed")
    return hashlib.sha256(data).hexdigest()


def _json(path):
    if not _direct(path).is_file() or path.stat().st_size > 65536:
        raise ValueError("Missing recovery metadata")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid recovery metadata")
    return data


def _owner(chat_id, identity):
    return _digest([chat_id, *identity])


def _record(root, run_id):
    if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-f-]{36}", run_id):
        raise ValueError("Invalid run")
    return _direct(root / "recovery" / (run_id + ".json"))


def bind_run(root, run_id, grant, model_path, parent):
    record = _record(root, run_id)
    record.parent.mkdir(parents=True, exist_ok=True)
    ToolRegistry._write_manifest(record, {
        "owner": _owner(grant.chat_id, grant.chat_identity),
        "workspace": grant.workspace_id, "model": _model_key(model_path),
        "parent": parent,
    })


def forget_bindings(root, chat_id, stat, events):
    """Revoke recovery on permanent deletion, retaining local backups and logs."""
    owner = _owner(chat_id, (stat.st_dev, stat.st_ino))
    for event in events:
        if event.get("type") != "user" or event.get("mode") != "agent":
            continue
        try:
            record = _record(root, event.get("run_id"))
            if _json(record).get("owner") == owner:
                record.unlink()
        except (ValueError, OSError, RuntimeError):
            continue


def _manifests(root, run, identity):
    directory = _direct(root / "snapshots" / run)
    if not directory.exists():
        return []
    entries = []
    for folder in directory.iterdir():
        if not re.fullmatch(r"cp-[0-9a-f]{16}", folder.name):
            raise ValueError("Unknown checkpoint")
        path = _direct(folder) / "manifest.json"
        row = _json(path)
        if (row.get("run_id") != run or row.get("checkpoint_id") != folder.name
                or row.get("workspace_id") != identity or type(row.get("step")) is not int
                or not isinstance(row.get("path"), str) or not row["path"]):
            raise ValueError("Invalid checkpoint")
        if row.get("write_started") is True:
            entries.append((path, row))
    if len({row["step"] for _, row in entries}) != len(entries):
        raise ValueError("Ambiguous checkpoint order")
    return sorted(entries, key=lambda pair: pair[1]["step"])


def decorate_latest(root, chat_path, chat_id, messages):
    """Display applied edits after a crash without touching a project on reload."""
    if not messages:
        return
    last = messages[-1]
    if last["type"] != "assistant" or last.get("mode") != "agent":
        return
    try:
        run = last.get("run_id")
        info = _json(_record(root, run))
        stat = chat_path.stat()
        if info["owner"] != _owner(chat_id, (stat.st_dev, stat.st_ino)):
            return
        entries = _manifests(root, run, info["workspace"])
        if entries or info.get("parent") or last.get("status") in {"error", "interrupted"}:
            last["recoverable"] = True
        recorded = [item for item in last.get("tool_activity", [])
                    if item["name"] == "edit_file"]
        for _, row in entries:
            if not _verified(row):
                continue
            item = next((item for item in recorded if item.get("id") == str(row["step"]) and item.get("target") == row["path"]), None)
            if item is None:
                if any(item.get("id") == str(row["step"]) for item in last.get("tool_activity", [])):
                    continue
                item = {"id": str(row["step"]), "name": "edit_file",
                        "target": row["path"], "status": "OK"}
                last.setdefault("tool_activity", []).append(item)
            else:
                recorded.remove(item)
                item["status"] = "OK"
            if row.get("undone"):
                item["status"] = "UNDONE"
    except (KeyError, TypeError, ValueError, OSError, RuntimeError):
        return


class Recovery:
    def __init__(self, root, run, grant, workspace, model_path, events):
        self.root, self.workspace, self.model_path = root, workspace, model_path
        self.run = run
        turns = [e for e in events if e.get("type") in {"user", "assistant"}]
        if (len(turns) < 2 or turns[-1]["type"] != "assistant" or turns[-2]["type"] != "user"
                or any(e.get("run_id") != run or e.get("mode") != "agent" for e in turns[-2:])):
            raise ValueError("Run is no longer current")
        self.task = turns[-2]["content"]
        self.applied = {
            turn.get("run_id"): [item.get("target") for item in turn.get("tool_activity", [])
                                 if item.get("name") == "edit_file" and item.get("status") == "OK"]
            for turn in turns if turn.get("mode") == "agent" and turn["type"] == "assistant"
        }
        self.can_resume = turns[-1].get("status") in {"interrupted", "error"}
        self.chain = []
        owner = _owner(grant.chat_id, grant.chat_identity)
        model = _model_key(model_path)
        while run:
            if run in self.chain or len(self.chain) >= 32:
                raise ValueError("Invalid recovery chain")
            info = _json(_record(root, run))
            if info["owner"] != owner or info["workspace"] != grant.workspace_id or info["model"] != model:
                raise ValueError("Recovery belongs to a different folder, model or chat")
            self.chain.append(run)
            run = info["parent"]
        self.chain.reverse()
        self.identity = grant.workspace_id

    def inspect(self):
        if workspace_identity(self.workspace.root) != self.identity:
            raise ValueError("Workspace changed")
        rows, expected = [], {}
        for run in self.chain:
            recorded = list(self.applied[run])
            for file, row in _manifests(self.root, run, self.identity):
                path = self.workspace.resolve(row["path"], file_required=True, allow_missing=True)
                if self.workspace.relative(path) != row["path"]:
                    raise ValueError("File redirected")
                before, after = row["before_hash"], row["intended_hash"]
                if not isinstance(after, str) or not re.fullmatch(r"[0-9a-f]{64}", after):
                    raise ValueError("Unknown intended content")
                if row["existed_before"]:
                    if (not before or row["backup"] != "before.bin"
                            or _hash_file(file.parent / "before.bin") != before):
                        raise ValueError("Invalid backup")
                elif before is not None or row["backup"] is not None:
                    raise ValueError("Invalid create")
                if not row["write_completed"]:
                    current = _hash_file(path)
                    if current == before:
                        observation = "The original file state is present."
                    elif current == after:
                        observation = "The intended contents are present."
                    else:
                        observation = "The file differs from both expected states."
                    raise UncertainWrite(
                        f"An unfinished write could not be verified. {observation} Undo and resume are unavailable."
                    )
                if not _verified(row):
                    raise ValueError("Invalid completed write")
                if row.get("undo_started") and not row.get("undone") and _hash_file(path) == before:
                    row.update(undone=True, undone_at=utc_now())
                    ToolRegistry._write_manifest(file, row)
                # Several edits can affect one file. Its last applied revision wins.
                if not row.get("undone"):
                    expected[path] = after
                else:
                    expected.setdefault(path, before)
                rows.append(row)
                if row["path"] in recorded:
                    recorded.remove(row["path"])
            if recorded:
                raise ValueError("A completed edit has no checkpoint")
        if any(_hash_file(path) != digest for path, digest in expected.items()):
            raise ValueError("Workspace differs from the last verified edit")
        self.latest = next((row for row in reversed(rows) if not row.get("undone")), None)
        return {
            "edits": [{"path": r["path"], "created": not r["existed_before"],
                       "undone": bool(r.get("undone")), "checkpoint_id": r["checkpoint_id"]} for r in rows],
            "latest_checkpoint_id": self.latest["checkpoint_id"] if self.latest else None,
            "can_resume": self.can_resume and len(self.chain) < 32,
            "version": _digest([self.run, rows]),
        }

    def undo(self, checkpoint_id, *, logs_dir=None):
        if not self.latest or checkpoint_id != self.latest["checkpoint_id"]:
            raise ValueError("Stale undo")
        paths = DataPaths.create(self.root, logs_dir=logs_dir)
        audit = EventStore(paths, self.workspace.root, self.model_path, private=True)
        result = ToolRegistry(self.workspace, paths, audit).undo(self.latest["run_id"], checkpoint_id=checkpoint_id)
        if result.status != "OK":
            raise ValueError("Undo refused")
        return self.inspect()
