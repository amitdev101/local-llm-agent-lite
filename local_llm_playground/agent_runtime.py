"""In-process, read-only agent runner; no HTTP or browser dependencies."""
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
              sampling=None, seed=None, deadline_seconds=AGENT_DEADLINE_SECONDS, observer=None, reserved=False):
    """Reserve the model until controller cleanup; caller owns the fresh cancellation event."""
    cancel = cancel_event if cancel_event is not None else threading.Event()
    if not reserved and not runtime.generation_lock.acquire(blocking=False):
        raise RuntimeError("Model is busy.")
    timer = None
    provider = None
    finished = threading.Event()
    timed_out = threading.Event()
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
            provider = BorrowedProvider(runtime, model, path, context_size, seed=seed, sampling=sampling)
        config = AgentConfig(Path(path), workspace.root, Path(data_dir), context_size=context_size,
                             max_output_tokens=max_output_tokens, temperature=temperature, max_steps=8)
        agent = SingleModelAgent(config, provider=provider, workspace=workspace, read_only=True, observer=observer)
        requirements = TaskRequirements(task, "read_only", requires_workspace_evidence=True)
        def expire():
            if finished.is_set() or cancel.is_set():
                return
            timed_out.set()
            cancel.set()
            provider.cancel_current()
        timer = threading.Timer(deadline_seconds, expire)
        timer.daemon = True
        timer.start()
        def watch_cancel():
            while not finished.wait(0.05):
                if cancel.is_set():
                    provider.cancel_current()
                    return
        threading.Thread(target=watch_cancel, daemon=True).start()
        result = agent.run(task, run_id=run_id, cancel_event=cancel, requirements=requirements)
        if timed_out.is_set():
            raise AgentDeadlineExceeded()
        return result
    finally:
        finished.set()
        if timer:
            timer.cancel()
        if provider:
            provider.close()
        runtime.last_model_activity = time.monotonic()
        if not reserved:
            runtime.generation_lock.release()
