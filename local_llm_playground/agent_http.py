"""Local Agent runs with optional, one-action browser review."""
from __future__ import annotations

import asyncio
import json
import queue
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from agent_runtime import AGENT_DEADLINE_SECONDS, AgentDeadlineExceeded, run_agent
from agent_recovery import Recovery, UncertainWrite, bind_run
from single_model_agent.storage import workspace_identity
from single_model_agent.agent import ReviewProposal
from single_model_agent.key_lookup import KEY_FAILURES, key_failure_message


REVIEW_SECONDS = 120


def _progress_summary(activity):
    """Only describe completed operations. Later errors cannot undo those facts."""
    paths = list(dict.fromkeys(
        item["target"] for item in activity
        if item["name"] == "edit_file" and item["status"] == "OK" and item.get("target")
    ))
    facts = []
    if paths:
        if len(paths) <= 3 and sum(map(len, paths)) <= 512:
            facts.append(f"Saved {', '.join(paths)}.")
        else:
            files = "file" if len(paths) == 1 else "files"
            facts.append(f"Saved {len(paths)} {files}. See Activity for the paths.")
    checks = [item["target"] for item in activity if item["name"] == "run_check"
              and item["status"] == "OK" and item.get("target")]
    if checks:
        facts.append(f"Completed {', '.join(checks)}.")
    return " ".join(facts)


@dataclass(frozen=True)
class WorkspaceGrant:
    expires: float
    chat_id: str
    root: str
    workspace_id: str
    model_id: str
    chat_identity: tuple[int, int]
    allow_edits: bool = False
    allow_checks: bool = False


@dataclass
class PendingReview:
    action_id: str
    fingerprint: str
    expires: float
    decided: threading.Event = field(default_factory=threading.Event)
    approved: bool = False


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GrantRequest(Strict):
    path: str = Field(min_length=1, max_length=4096)
    expected_model_path: str = Field(min_length=1, max_length=4096)
    model_instance_id: str = Field(min_length=1, max_length=128)
    allow_edits: StrictBool = False
    allow_checks: StrictBool = False


class RunRequest(Strict):
    request_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    task: str = Field(min_length=1, max_length=20000)
    expected_model_path: str = Field(min_length=1, max_length=4096)
    model_instance_id: str = Field(min_length=1, max_length=128)
    grant: str = Field(min_length=1, max_length=128)
    raw_logs: StrictBool = False
    resume_from: str | None = Field(None, pattern=r"^[a-f0-9-]{36}$")
    recovery_version: str | None = Field(None, pattern=r"^[a-f0-9]{64}$")


class RecoveryRequest(Strict):
    grant: str = Field(min_length=1, max_length=128)


class UndoRequest(RecoveryRequest):
    checkpoint_id: str = Field(pattern=r"^cp-[a-f0-9]{16}$")
    version: str = Field(pattern=r"^[a-f0-9]{64}$")


class StopRequest(Strict):
    control_token: str = Field(min_length=1, max_length=128)


class DecisionRequest(StopRequest):
    action_id: str = Field(min_length=1, max_length=128)
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    approved: StrictBool


class LiveAgentLogs:
    """Batch consecutive chunks on this response only. Never queue one slot per token."""

    kinds = {"output", "reasoning", "decision", "tool", "status", "warning"}

    def __init__(self, events, run_id):
        self.events = events
        self.run_id = run_id
        self.step = 0
        self.lock = threading.Lock()
        self.batch = None
        self.remaining = 512 * 1024
        self.entries = 8192
        self.truncated = False

    def boundary(self, step=None):
        # A tool or step event must stay in order relative to the raw text.
        with self.lock:
            self.batch = None
            if step is not None:
                self.step = step

    def emit(self, kind, text):
        if kind not in self.kinds or not isinstance(text, str) or not text:
            return
        with self.lock:
            if self.truncated:
                return
            if self.batch is None:
                # Preserve queue capacity for approval, cancellation and completion.
                if self.events.qsize() >= 48:
                    self.truncated = True
                    return
                self.batch = []
                self.events.put_nowait(self.batch)
            for offset in range(0, len(text), 8192):
                part = text[offset:offset + min(8192, self.remaining)]
                if not part or not self.entries:
                    self.truncated = True
                    break
                last = self.batch[-1] if self.batch else None
                if (kind in ("output", "reasoning") and last and last["kind"] == kind
                        and len(last["text"]) + len(part) <= 8192):
                    last["text"] += part
                else:
                    self.batch.append(self.record(kind, part))
                    self.entries -= 1
                self.remaining -= len(part)
                if not self.remaining and offset + len(part) < len(text):
                    self.truncated = True
                    break

    def record(self, kind, text):
        return {"type": "agent_log", "run_id": self.run_id, "step": self.step,
                "kind": kind, "text": text, "time": time.time_ns() // 1_000_000}

    def detach(self, batch):
        with self.lock:
            if batch is self.batch:
                self.batch = None
        return batch


def check_mutation(request: Request):
    host = request.headers.get("host", "")
    try:
        parsed = urlsplit("http://" + host)
        if parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or parsed.username or parsed.password:
            raise ValueError()
        _ = parsed.port
        source = urlsplit(request.headers.get("origin", ""))
        if (source.scheme != request.url.scheme or source.netloc != host
                or source.path or source.query or source.fragment):
            raise ValueError()
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise ValueError()
    except ValueError:
        raise HTTPException(403, "Invalid local request") from None


class AgentService:
    def __init__(self, backend):
        self.b = backend
        self.lock = threading.RLock()
        self.grants = {}
        self.runs = {}

    def model(self, path, instance):
        r = self.b.runtime
        if r.status != "ready" or r.llm is None or not getattr(r.llm, "alive", True):
            raise HTTPException(409, "Load a healthy model first")
        try:
            resolved = str(Path(path).expanduser().resolve())
        except (OSError, RuntimeError, ValueError):
            raise HTTPException(400, "Invalid model path") from None
        if instance != r.model_instance_id or resolved != r.model_path:
            raise HTTPException(409, "The selected model changed")
        return r.llm

    def grant(self, chat_id, values):
        b = self.b
        if b.chat_view(chat_id)["visibility"] != "active":
            raise HTTPException(409, "Restore this chat first")
        with b.runtime.lifecycle_lock:
            self.model(values.expected_model_path, values.model_instance_id)
        try:
            workspace = b.resolve_workspace(values.path, b.tool_protected_paths())
            identity = workspace_identity(workspace.root)
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(400, "Choose a valid project folder") from None
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = time.monotonic()
            self.grants = {k: v for k, v in self.grants.items() if v.expires > now}
            try:
                stat = b.chat_path(chat_id).stat()
            except OSError:
                raise HTTPException(409, "The chat changed; check access again") from None
            self.grants[token] = WorkspaceGrant(now + 120, chat_id, str(workspace.root), identity,
                                                values.model_instance_id, (stat.st_dev, stat.st_ino),
                                                values.allow_edits, values.allow_checks)
        return {"grant": token}

    def lookup(self, chat_id, request_id):
        # Snapshot both sources together so a run finishing during lookup
        # cannot appear to have been interrupted.
        with self.lock:
            events = self.b.read_events(chat_id)
            active_runs = set(self.runs)
        user = next((e for e in events if e.get("type") == "user" and e.get("request_id") == request_id and e.get("mode") == "agent"), None)
        if not user:
            raise HTTPException(404, "Request not found")
        run_id = user.get("run_id")
        assistant = next((e for e in reversed(events) if e.get("type") == "assistant"
                          and e.get("mode") == "agent" and e.get("run_id") == run_id
                          and e.get("message_id") == user.get("agent_message_id")), None)
        if assistant:
            status = assistant.get("status", "error")
            return {"status": status, "run_id": run_id, "message_id": assistant.get("message_id")}
        return {"status": "running" if run_id in active_runs else "interrupted", "run_id": run_id, "message_id": user.get("agent_message_id")}

    def _consume(self, chat_id, token):
        grant = self.grants.pop(token, None)
        if not grant or grant.expires <= time.monotonic() or grant.chat_id != chat_id:
            raise HTTPException(403, "Access expired. Check the folder again.")
        return grant

    def _workspace(self, grant):
        b = self.b
        try:
            stat = b.chat_path(grant.chat_id).stat()
            if (stat.st_dev, stat.st_ino) != grant.chat_identity:
                raise ValueError("Chat changed")
            workspace = b.resolve_workspace(grant.root, b.tool_protected_paths())
            if not grant.workspace_id or workspace_identity(workspace.root) != grant.workspace_id:
                raise ValueError("Workspace changed")
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(409, "The project folder or chat changed. Check access again.") from None
        if b.chat_view(grant.chat_id)["visibility"] != "active":
            raise HTTPException(409, "Restore this chat first")
        return workspace

    def _inspect(self, run_id, grant, workspace):
        b = self.b
        try:
            recovery = Recovery(b.DATA / "agent", run_id, grant, workspace, b.runtime.model_path,
                                b.read_events(grant.chat_id))
            return recovery, recovery.inspect()
        except UncertainWrite as error:
            raise HTTPException(409, str(error)) from None
        except (KeyError, OSError, TypeError, ValueError, RuntimeError):
            raise HTTPException(409, "Cannot verify this run. Check the original folder, model and file contents.") from None

    def recover(self, chat_id, run_id, values):
        r = self.b.runtime
        with self.lock:
            grant = self._consume(chat_id, values.grant)
            if not r.generation_lock.acquire(blocking=False):
                raise HTTPException(409, "Wait for the active run to finish.")
            try:
                with r.lifecycle_lock:
                    self.model(r.model_path, grant.model_id)
                    workspace = self._workspace(grant)
                    recovery, state = self._inspect(run_id, grant, workspace)
                    if not isinstance(values, UndoRequest):
                        return state
                    if not grant.allow_edits:
                        raise HTTPException(403, "Enable Review file edits to undo a change.")
                    if state["version"] != values.version or state["latest_checkpoint_id"] != values.checkpoint_id:
                        raise HTTPException(409, "The latest edit changed. Review changes again.")
                    try:
                        return recovery.undo(values.checkpoint_id, logs_dir=getattr(self.b, "AGENT_LOGS", None))
                    except (KeyError, OSError, TypeError, ValueError, RuntimeError):
                        raise HTTPException(409, "Cannot verify the undo. Check the file and review changes again.") from None
            finally:
                r.generation_lock.release()

    def start(self, chat_id, values):
        b, r = self.b, self.b.runtime
        task = values.task.strip()
        if not task:
            raise HTTPException(400, "Enter a task")
        with self.lock:
            if any(e.get("request_id") == values.request_id for e in b.read_events(chat_id)):
                raise HTTPException(409, "Request ID already used")
            grant = self._consume(chat_id, values.grant)
            if grant.model_id != values.model_instance_id:
                raise HTTPException(403, "Access expired; check the folder again")
            if not r.generation_lock.acquire(blocking=False):
                raise HTTPException(409, "A model operation is already active")
            try:
                with r.lifecycle_lock:
                    if any(e.get("request_id") == values.request_id for e in b.read_events(chat_id)):
                        raise HTTPException(409, "Request ID already used")
                    model = self.model(values.expected_model_path, values.model_instance_id)
                    workspace = self._workspace(grant)
                    resume_edits = None
                    if values.resume_from or values.recovery_version:
                        if not grant.allow_edits:
                            raise HTTPException(403, "Enable Review file edits before resuming.")
                        recovery, state = self._inspect(values.resume_from, grant, workspace)
                        if (not state["can_resume"] or state["version"] != values.recovery_version
                                or task != recovery.task):
                            raise HTTPException(409, "The task or project changed. Review changes again.")
                        resume_edits = [{k: edit[k] for k in ("path", "created", "undone")}
                                        for edit in state["edits"]]
                    run_id, message_id = str(uuid.uuid4()), str(uuid.uuid4())
                    if grant.allow_edits:
                        bind_run(b.DATA / "agent", run_id, grant, r.model_path, values.resume_from)
                    token = secrets.token_urlsafe(32)
                    cancel = threading.Event()
                    events = queue.Queue(maxsize=128)
                    gate, finished = threading.Event(), threading.Event()
                    record = {"chat": chat_id, "token": token, "cancel": cancel, "gate": gate, "finished": finished}
                    r.active_chat_id, r.agent_run_id = chat_id, run_id
                    first_task = not any(e.get("type") == "user" for e in b.read_events(chat_id))
                    b.append_event(chat_id, {"type": "user", "content": task, "status": "complete", "request_id": values.request_id, "mode": "agent", "run_id": run_id, "agent_message_id": message_id})
                    if first_task:
                        b.append_event(chat_id, {"type": "renamed", "title": task[:60]})
                    self.runs[run_id] = record
            except Exception:
                r.active_chat_id = r.agent_run_id = None
                r.generation_lock.release()
                raise

        activities = {}
        verified = {}
        logs = LiveAgentLogs(events, run_id) if values.raw_logs else None

        def verified_edit(action_id, target, checkpoint_id):
            # Invoked at the durable checkpoint, even if the next log write,
            # observer, or model call fails. Checkpoint IDs stay server-side.
            verified[checkpoint_id] = (action_id, target)

        def observe(item):
            if not isinstance(item, dict) or item.get("type") not in {"agent_step", "tool_activity"}:
                return
            if logs:
                logs.boundary(item.get("step"))
            item = {**item, "run_id": run_id}
            if item["type"] == "tool_activity" and isinstance(item.get("id"), str):
                if item["status"] == "DECLINED" and record.get("review_expired"):
                    item.update(status="TIMED_OUT", output="Review expired. The action was skipped.")
                activities[item["id"]] = {k: v for k, v in item.items() if k in {"id", "name", "status", "target"}}
            # Leave room for all eight actions, their decisions and the terminal.
            if (item["type"] == "agent_step" or item.get("status") == "running") and events.qsize() >= 64:
                return
            try:
                events.put_nowait(item)
            except queue.Full:
                pass

        def review(proposal: ReviewProposal) -> bool:
            enabled = {"edit_file": grant.allow_edits, "run_check": grant.allow_checks}
            if (not enabled.get(proposal.name) or proposal.workspace_id != grant.workspace_id
                    or proposal.run_id != run_id or not proposal.output or len(proposal.output) > 65_536):
                return False
            with self.lock:
                if cancel.is_set() or "pending" in record or proposal.id in activities:
                    return False
                pending = PendingReview(proposal.id, proposal.fingerprint, time.monotonic() + REVIEW_SECONDS)
                item = {"type": "tool_activity", "run_id": run_id, "id": proposal.id, "name": proposal.name,
                        "status": "approval", "target": proposal.target}
                try:
                    events.put_nowait({**item, "output": proposal.output, "fingerprint": proposal.fingerprint})
                except queue.Full:
                    return False
                record["pending"] = pending
                if logs:
                    logs.boundary()
                activities[proposal.id] = item
            try:
                while not cancel.is_set():
                    remaining = pending.expires - time.monotonic()
                    if remaining <= 0 or pending.decided.wait(min(remaining, 0.1)):
                        break
                with self.lock:
                    if cancel.is_set() or not pending.decided.is_set():
                        record["review_expired"] = not cancel.is_set()
                        return False
                    if not pending.approved:
                        return False
                    try:
                        current = b.chat_path(chat_id).stat()
                        return ((current.st_dev, current.st_ino) == grant.chat_identity
                                and r.model_instance_id == grant.model_id and r.llm is model
                                and b.chat_view(chat_id)["visibility"] == "active"
                                and workspace_identity(workspace.root) == grant.workspace_id)
                    except (OSError, ValueError, RuntimeError, HTTPException):
                        return False
            finally:
                with self.lock:
                    record.pop("pending", None)

        def saved_activity():
            return [
                {**item, "status": "CANCELLED"}
                if item.get("status") in {"running", "approval"} else dict(item)
                for item in activities.values()
            ]

        def worker():
            state, result = "FAILED", None
            try:
                gate.wait()
                if not cancel.is_set():
                    result = run_agent(
                        r, workspace, task, data_dir=b.DATA / "agent", run_id=run_id,
                        logs_dir=getattr(b, "AGENT_LOGS", None),
                        cancel_event=cancel, expected_model=model,
                        expected_model_path=r.model_path, observer=observe, reserved=True,
                        on_verified_edit=verified_edit,
                        **({"on_log": logs.emit} if logs else {}),
                        allow_edits=grant.allow_edits, allow_checks=grant.allow_checks,
                        **({"resume_edits": resume_edits} if resume_edits is not None else {}),
                        review=review if grant.allow_edits or grant.allow_checks else None,
                    )
                    state = getattr(result.state, "value", str(result.state))
                    # The source may have changed while the controller was closing.
                    # Check once before producing either the saved or streamed answer.
                    if getattr(result, "sources", None) or (state == "COMPLETED" and result.references):
                        if not result.references_current(workspace, run_id):
                            state = "UNVERIFIED"
            except AgentDeadlineExceeded:
                state = "TIMED_OUT"
            except Exception:
                state = "FAILED"

            # Serialize stop and finalization: a successful stop before persistence wins.
            with self.lock:
                for action_id, target in verified.values():
                    if activities.get(action_id, {}).get("status") != "OK":
                        observe({"type": "tool_activity", "id": action_id, "name": "edit_file",
                                 "status": "OK", "target": target})
                activity = saved_activity()
                progress = _progress_summary(activity)
                if state == "TIMED_OUT" and not record.get("stopped_by_user"):
                    status, answer, references = "error", "", []
                    message = f"Agent reached the {AGENT_DEADLINE_SECONDS}-second time limit."
                    if progress:
                        message = f"{progress} {message}"
                    else:
                        message += " Try a narrower question or name a specific file."
                    details = {"error": message}
                    terminal = {"type": "error", "run_id": run_id, "message": message, "code": "timeout"}
                elif cancel.is_set() or state == "INTERRUPTED":
                    status, answer, references = "interrupted", "", []
                    details = {"interruption_reason": "stopped" if record.get("stopped_by_user") else "disconnect"}
                    terminal = {"type": "stopped", "run_id": run_id, "metrics": None}
                elif state == "COMPLETED":
                    status, answer = "complete", result.message
                    references = list(getattr(result, "references", []))
                    details = {}
                    terminal = {"type": "done", "run_id": run_id, "answer": answer,
                                "references": references, "metrics": None}
                else:
                    status, answer, references = "error", "", []
                    conflict = state == "CONFLICT"
                    last = next(reversed(activities.values()), {})
                    reason = last.get("status")
                    if conflict:
                        message = "The project changed. Review a fresh proposal before trying again."
                    elif state == "UNVERIFIED":
                        message = "The source or its reference changed before the answer could be saved. Try again."
                    elif getattr(result, "failure_code", None) in KEY_FAILURES:
                        message = key_failure_message(result.failure_code, result.sources)
                    elif getattr(result, "failure_code", None) == "invalid_model_response":
                        message = "The model could not produce a valid response."
                    elif getattr(result, "failure_code", None) == "unverified_line":
                        message = "The agent could not verify the requested line. Check the file, line number and key."
                    elif reason == "TIMED_OUT":
                        message = "Review expired. The action was skipped." if record.get("review_expired") else "The check timed out."
                    elif reason == "DECLINED":
                        message = "The proposed action was declined."
                    elif reason == "UNAVAILABLE":
                        message = "No registered check is available for this project."
                    elif reason == "FAILED" and last.get("name") == "run_check":
                        message = "The project check failed. See Activity for details."
                    elif reason == "REJECTED" and last.get("name") in {"edit_file", "run_check"}:
                        message = "Agent could not prepare a complete review. The action was skipped."
                    elif progress:
                        message = "The agent stopped before finishing the task."
                    else:
                        message = "The agent could not verify enough project evidence to answer."
                    if progress:
                        message = f"{progress} {message}"
                    details = {"error": message}
                    terminal = {"type": "error", "run_id": run_id, "message": message,
                                "code": "conflict" if conflict else "agent_failed"}
                try:
                    b.append_event(chat_id, {
                        "type": "assistant", "content": answer, "status": status,
                        "message_id": message_id, "request_id": values.request_id,
                        "mode": "agent", "run_id": run_id, "references": references,
                        "tool_activity": activity, **details,
                    })
                except Exception:
                    terminal = {"type": "error", "run_id": run_id,
                                "message": (progress + " The agent could not save the result.").strip(),
                                "code": "agent_failed"}
                finally:
                    with r.lifecycle_lock:
                        self.runs.pop(run_id, None)
                        r.active_chat_id = r.agent_run_id = None
                        r.last_model_activity = time.monotonic()
                        r.generation_lock.release()
                        finished.set()
            # Terminal must survive a full progress queue.
            while True:
                try:
                    events.put_nowait(terminal)
                    break
                except queue.Full:
                    try:
                        events.get_nowait()
                    except queue.Empty:
                        pass

        thread = threading.Thread(target=worker, daemon=True)
        try:
            thread.start()
        except Exception:
            try:
                b.append_event(chat_id, {"type": "assistant", "content": "", "status": "error", "message_id": message_id, "request_id": values.request_id, "mode": "agent", "run_id": run_id, "references": [], "tool_activity": [], "error": "The agent could not start."})
            except Exception:
                pass
            finally:
                with self.lock, r.lifecycle_lock:
                    self.runs.pop(run_id, None)
                    r.active_chat_id = r.agent_run_id = None
                    r.generation_lock.release()
                    finished.set()
            raise HTTPException(500, "Could not start agent") from None

        async def stream():
            yield json.dumps({"type": "start", "run_id": run_id, "message_id": message_id, "control_token": token}) + "\n"
            gate.set()
            while True:
                try:
                    item = await asyncio.to_thread(events.get, True, 1)
                except queue.Empty:
                    item = {"type": "tool_wait", "run_id": run_id}
                if logs and isinstance(item, list):
                    for entry in logs.detach(item):
                        yield json.dumps(entry) + "\n"
                    continue
                if logs and logs.truncated and item["type"] in {"done", "stopped", "error"}:
                    yield json.dumps(logs.record("warning", "Raw log limit reached. Some output was omitted.")) + "\n"
                yield json.dumps(item, ensure_ascii=False) + "\n"
                if item["type"] in {"done", "stopped", "error"}:
                    break

        self_service = self

        class AgentResponse(StreamingResponse):
            async def __call__(self, scope, receive, send):
                try:
                    await super().__call__(scope, receive, send)
                finally:
                    with self_service.lock:
                        cancel.set()
                        gate.set()

        return AgentResponse(stream(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})

    def _controlled_run(self, chat_id, run_id, token):
        run = self.runs.get(run_id)
        if not run or run["chat"] != chat_id or not token.isascii() or not secrets.compare_digest(run["token"], token):
            raise HTTPException(404, "Run not found")
        return run

    def decide(self, chat_id, run_id, values: DecisionRequest):
        with self.lock:
            run = self._controlled_run(chat_id, run_id, values.control_token)
            pending = run.get("pending")
            if (not pending or run["cancel"].is_set() or pending.decided.is_set()
                    or pending.expires <= time.monotonic() or values.action_id != pending.action_id
                    or not secrets.compare_digest(pending.fingerprint, values.fingerprint)):
                raise HTTPException(409, "The proposal is no longer available for review")
            pending.approved = values.approved
            pending.decided.set()
        return {"accepted": True}

    def stop(self, chat_id, run_id, token):
        with self.lock:
            run = self._controlled_run(chat_id, run_id, token)
            run["stopped_by_user"] = True
            run["cancel"].set()
            run["gate"].set()
        return {"stopping": True}

    def shutdown(self, timeout=5):
        with self.lock:
            runs = list(self.runs.values())
            for run in runs:
                run["cancel"].set()
                run["gate"].set()
        deadline = time.monotonic() + timeout
        for run in runs:
            run["finished"].wait(max(0, deadline - time.monotonic()))
