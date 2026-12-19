"""Read-only agent HTTP integration, scoped to one backend instance."""
from __future__ import annotations

import asyncio
import json
import queue
import secrets
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from agent_runtime import AGENT_DEADLINE_SECONDS, AgentDeadlineExceeded, run_agent
from single_model_agent.storage import workspace_identity


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GrantRequest(Strict):
    path: str = Field(min_length=1, max_length=4096)
    expected_model_path: str = Field(min_length=1, max_length=4096)
    model_instance_id: str = Field(min_length=1, max_length=128)


class RunRequest(Strict):
    request_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    task: str = Field(min_length=1, max_length=20000)
    expected_model_path: str = Field(min_length=1, max_length=4096)
    model_instance_id: str = Field(min_length=1, max_length=128)
    grant: str = Field(min_length=1, max_length=128)


class StopRequest(Strict):
    control_token: str = Field(min_length=1, max_length=128)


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
            self.grants = {k: v for k, v in self.grants.items() if v[0] > now}
            try:
                stat = b.chat_path(chat_id).stat()
            except OSError:
                raise HTTPException(409, "The chat changed; check access again") from None
            self.grants[token] = (now + 120, chat_id, str(workspace.root), identity, values.model_instance_id, (stat.st_dev, stat.st_ino))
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

    def start(self, chat_id, values):
        b, r = self.b, self.b.runtime
        task = values.task.strip()
        if not task:
            raise HTTPException(400, "Enter a task")
        with self.lock:
            if any(e.get("request_id") == values.request_id for e in b.read_events(chat_id)):
                raise HTTPException(409, "Request ID already used")
            grant = self.grants.pop(values.grant, None)
            if not grant or grant[0] <= time.monotonic() or grant[1] != chat_id or grant[4] != values.model_instance_id:
                raise HTTPException(403, "Access expired; check the folder again")
            if not r.generation_lock.acquire(blocking=False):
                raise HTTPException(409, "A model operation is already active")
            try:
                with r.lifecycle_lock:
                    if any(e.get("request_id") == values.request_id for e in b.read_events(chat_id)):
                        raise HTTPException(409, "Request ID already used")
                    model = self.model(values.expected_model_path, values.model_instance_id)
                    try:
                        stat = b.chat_path(chat_id).stat()
                        if (stat.st_dev, stat.st_ino) != grant[5]:
                            raise ValueError("Chat changed")
                        workspace = b.resolve_workspace(grant[2], b.tool_protected_paths())
                        identity = workspace_identity(workspace.root)
                    except (OSError, ValueError, RuntimeError):
                        raise HTTPException(409, "The project folder or chat changed; check access again") from None
                    if identity != grant[3]:
                        raise HTTPException(409, "The project folder changed")
                    if b.chat_view(chat_id)["visibility"] != "active":
                        raise HTTPException(409, "Restore this chat first")
                    run_id, message_id = str(uuid.uuid4()), str(uuid.uuid4())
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
        def observe(item):
            if not isinstance(item, dict) or item.get("type") not in {"agent_step", "tool_activity"}:
                return
            item = {**item, "run_id": run_id}
            if item["type"] == "tool_activity" and isinstance(item.get("id"), str):
                activities[item["id"]] = {k: v for k, v in item.items() if k in {"id", "name", "status", "target"}}
            try:
                events.put_nowait(item)
            except queue.Full:
                pass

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
                        cancel_event=cancel, expected_model=model,
                        expected_model_path=r.model_path, observer=observe, reserved=True,
                    )
                    state = getattr(result.state, "value", str(result.state))
            except AgentDeadlineExceeded:
                state = "TIMED_OUT"
            except Exception:
                state = "FAILED"

            # Serialize stop and finalization: a successful stop before persistence wins.
            with self.lock:
                if state == "TIMED_OUT" and not record.get("stopped_by_user"):
                    status, answer, references = "error", "", []
                    message = (f"Agent reached the {AGENT_DEADLINE_SECONDS}-second time limit. "
                               "Try a narrower question or name a specific file.")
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
                    message = ("The project changed during the run." if conflict else
                               "The agent could not verify enough project evidence to answer.")
                    details = {"error": message}
                    terminal = {"type": "error", "run_id": run_id, "message": message,
                                "code": "conflict" if conflict else "agent_failed"}
                try:
                    b.append_event(chat_id, {
                        "type": "assistant", "content": answer, "status": status,
                        "message_id": message_id, "request_id": values.request_id,
                        "mode": "agent", "run_id": run_id, "references": references,
                        "tool_activity": saved_activity(), **details,
                    })
                except Exception:
                    terminal = {"type": "error", "run_id": run_id,
                                "message": "The agent could not save the result.",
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

        return AgentResponse(stream(), media_type="application/x-ndjson")

    def stop(self, chat_id, run_id, token):
        with self.lock:
            run = self.runs.get(run_id)
            if not run or run["chat"] != chat_id or not token.isascii() or not secrets.compare_digest(run["token"], token):
                raise HTTPException(404, "Run not found")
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
