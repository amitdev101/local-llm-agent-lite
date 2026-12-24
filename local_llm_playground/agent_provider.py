"""Borrow an already-loaded playground worker for one controller run."""
from __future__ import annotations

import threading
from contextlib import closing
from dataclasses import replace

from single_model_agent.provider import ModelChunk, _profile_from_metadata


class BorrowedProvider:
    def __init__(self, runtime, model, model_path, context_size, *, seed=None, sampling=None, json_actions=False):
        self.runtime, self.model = runtime, model
        self.model_path, self.context_size, self.seed = model_path, context_size, seed
        self._cancel = threading.Event()
        self._guard = threading.Lock()
        self._active = False
        self._timer = None
        self.sampling = dict(sampling or {})
        self.json_actions = json_actions

    def metadata(self):
        profile = _profile_from_metadata(self.model_path, getattr(self.model, "metadata", {}), self.context_size)
        # Require support advertised by the loaded worker, independent of filename.
        supported = getattr(self.model, "metadata", {}).get("template_thinking_supported") is True
        return replace(profile, thinking_control="template_kwargs" if supported else "unavailable")

    def stream(self, messages, request):
        with self._guard:
            if self._cancel.is_set():
                raise InterruptedError("Run cancelled before generation.")
            self._active = True
        try:
            # Account for message text and reserve space for role/template framing.
            prompt = "\n".join(f"{m['role']}: {m['content']}" for m in messages)
            used = len(self.model.tokenize(prompt.encode("utf-8"))) + 256 + 16 * len(messages)
            remaining = self.context_size - used
            if remaining < 1:
                raise RuntimeError("The prompt exceeds the available model context.")
            options = dict(messages=messages, temperature=self.sampling.get("temperature", request.temperature),
                           top_p=self.sampling.get("top_p", request.top_p), top_k=self.sampling.get("top_k", request.top_k),
                           min_p=self.sampling.get("min_p", request.min_p),
                           repeat_penalty=self.sampling.get("repeat_penalty", request.repeat_penalty),
                           max_tokens=min(request.max_output_tokens or 1024, remaining), stream=True)
            if self.seed is not None:
                options["seed"] = self.seed
            if self.json_actions:
                options["response_format"] = {"type": "json_object"}
            if request.enable_thinking is not None:
                if self.metadata().thinking_control != "template_kwargs":
                    raise RuntimeError("Thinking control is unavailable for this worker.")
                options["template_thinking"] = request.enable_thinking
            with closing(self.model.create_chat_completion(**options)) as chunks:
                first = True
                for chunk in chunks:
                    if self._cancel.is_set():
                        raise InterruptedError("Run cancelled during generation.")
                    delta = (chunk.get("choices") or [{}])[0].get("delta", {})
                    yield ModelChunk(delta.get("content") or "", delta.get("reasoning_content") or "", first)
                    first = False
            if self._cancel.is_set():
                raise InterruptedError("Run cancelled during generation.")
        except Exception as error:
            if self._cancel.is_set():
                raise InterruptedError("Run cancelled; the model worker may require reload.") from error
            raise
        finally:
            with self._guard:
                self._active = False

    def cancel_current(self, grace_seconds=1.5):
        self._cancel.set()
        def watchdog():
            with self.runtime.lifecycle_lock:
                with self._guard:
                    if self._active and self.runtime.llm is self.model:
                        self.runtime.status = "error"
                        self.runtime.error = "The model worker stalled. Load the model again to continue."
                        target = self.model
                    else:
                        target = None
            if target is not None:
                target.close()
        with self._guard:
            if self._timer is None and self._active:
                self._timer = threading.Timer(grace_seconds, watchdog)
                self._timer.daemon = True
                self._timer.start()

    def close(self):
        with self._guard:
            if self._timer:
                self._timer.cancel()
