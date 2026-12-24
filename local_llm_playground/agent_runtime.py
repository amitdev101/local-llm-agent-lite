"""Borrow the loaded model for an isolated project task."""
from __future__ import annotations

import threading
import time
import sys
from pathlib import Path

project = str(Path(__file__).resolve().parents[1])
if project not in sys.path:
    sys.path.insert(0, project)
from single_model_agent.agent import AgentConfig, SingleModelAgent, TaskRequirements
from local_llm_playground.agent_provider import BorrowedProvider


AGENT_DEADLINE_SECONDS = 120


class AgentDeadlineExceeded(TimeoutError):
    """The controller ran out of time while the client was still connected."""


def run_agent(runtime, workspace, task, *, data_dir, run_id, cancel_event=None,
              expected_model, expected_model_path, max_output_tokens=1024, temperature=None,
              sampling=None, seed=None, deadline_seconds=AGENT_DEADLINE_SECONDS, observer=None, reserved=False,
              allow_edits=False, allow_checks=False, review=None, resume_edits=None, logs_dir=None,
              on_verified_edit=None, on_log=None):
    """Reserve the model until controller cleanup; caller owns the fresh cancellation event."""
    cancel = cancel_event if cancel_event is not None else threading.Event()
    if not reserved and not runtime.generation_lock.acquire(blocking=False):
        raise RuntimeError("Model is busy.")
    provider = None
    finished = threading.Event()
    timed_out = threading.Event()
    deadline_lock = threading.Condition()
    deadline = time.monotonic() + deadline_seconds
    paused = False
    try:
        with runtime.lifecycle_lock:
            model, path = runtime.llm, runtime.model_path
            if runtime.status != "ready" or model is None or not getattr(model, "alive", True):
                raise RuntimeError("Load a healthy model before starting the agent.")
            if model is not expected_model or path != expected_model_path:
                raise RuntimeError("The selected model changed; select it again.")
            context_size = int(runtime.loaded_settings.get("context_size", 0))
            if context_size < 512:
                raise RuntimeError("The loaded model context is unavailable.")
            provider = BorrowedProvider(runtime, model, path, context_size, seed=seed, sampling=sampling,
                                        json_actions=allow_edits is True or allow_checks is True)
        config = AgentConfig(Path(path), workspace.root, Path(data_dir), context_size=context_size,
                             max_output_tokens=max_output_tokens, temperature=temperature, max_steps=8,
                             logs_dir=logs_dir)
        def review_with_paused_deadline(proposal):
            nonlocal deadline, paused
            with deadline_lock:
                if cancel.is_set() or finished.is_set() or time.monotonic() >= deadline:
                    return False
                paused = True
                started = time.monotonic()
                deadline_lock.notify_all()
            try:
                return review(proposal) if review is not None else False
            finally:
                with deadline_lock:
                    deadline += time.monotonic() - started
                    paused = False
                    deadline_lock.notify_all()

        agent = SingleModelAgent(config, provider=provider, workspace=workspace,
                                 read_only=not (allow_edits is True or allow_checks is True), observer=observer,
                                 allow_edits=allow_edits, allow_checks=allow_checks,
                                 resume_edits=resume_edits,
                                 on_verified_edit=on_verified_edit,
                                 on_log=on_log,
                                 review=review_with_paused_deadline if review is not None else None)
        requirements = TaskRequirements(task, "read_only", requires_workspace_evidence=True)
        def watch_deadline():
            with deadline_lock:
                while not finished.is_set() and not cancel.is_set():
                    remaining = deadline - time.monotonic()
                    if not paused and remaining <= 0:
                        timed_out.set()
                        cancel.set()
                        break
                    deadline_lock.wait(None if paused else remaining)
                else:
                    return
            provider.cancel_current()
        threading.Thread(target=watch_deadline, daemon=True).start()
        def watch_cancel():
            while not finished.wait(0.05):
                if cancel.is_set():
                    provider.cancel_current()
                    return
        threading.Thread(target=watch_cancel, daemon=True).start()
        result = agent.run(task, run_id=run_id, cancel_event=cancel, requirements=requirements)
        if timed_out.is_set():
            if agent.current_store:
                agent.current_store.append("RunTimedOut", {"deadline_seconds": deadline_seconds})
            raise AgentDeadlineExceeded()
        return result
    finally:
        finished.set()
        with deadline_lock:
            deadline_lock.notify_all()
        if provider:
            provider.close()
        runtime.last_model_activity = time.monotonic()
        if not reserved:
            runtime.generation_lock.release()
