"""Keep native model allocation in a process that can be stopped during loading."""
import multiprocessing
import os
import threading
from contextlib import closing

import psutil


def thinking_chat_formatter(model):
    from llama_cpp.llama_chat_format import Jinja2ChatFormatter

    template = model.metadata.get("tokenizer.chat_template", "")
    if "enable_thinking" not in template:
        raise ValueError("The loaded GGUF template does not support the thinking switch.")
    bos, eos = model.token_bos(), model.token_eos()
    return Jinja2ChatFormatter(
        template=template,
        bos_token=model.detokenize([bos], special=True).decode("utf-8") if bos >= 0 else "",
        eos_token=model.detokenize([eos], special=True).decode("utf-8") if eos >= 0 else "",
        stop_token_ids=[eos] if eos >= 0 else None,
    )


def thinking_chat_completion(model, formatter, enable_thinking, **request):
    from llama_cpp.llama_chat_format import chat_formatter_to_chat_completion_handler

    starts_inside_thinking = False

    def format_prompt(**options):
        nonlocal starts_inside_thinking
        result = formatter(**options, enable_thinking=enable_thinking)
        starts_inside_thinking = result.prompt.rstrip().endswith("<think>")
        return result

    handler = chat_formatter_to_chat_completion_handler(format_prompt)
    with closing(handler(llama=model, **request)) as chunks:
        for chunk in chunks:
            delta = (chunk.get("choices") or [{}])[0].get("delta", {})
            content = delta.get("content")
            if starts_inside_thinking and content:
                # The generated stream starts after the template's opening tag.
                if not content.lstrip().startswith("<think>"):
                    delta["content"] = "<think>" + content
                starts_inside_thinking = False
            yield chunk


def _serve(connection, settings, parent_pid, parent_created):
    # Also release memory if the launcher forcibly replaces the server on Windows.
    def watch_parent():
        while True:
            try:
                if psutil.Process(parent_pid).create_time() != parent_created:
                    break
            except psutil.NoSuchProcess:
                break
            except psutil.AccessDenied:
                pass
            threading.Event().wait(1)
        os._exit(0)

    threading.Thread(target=watch_parent, daemon=True, name="model-parent-watch").start()
    model = None
    try:
        from llama_cpp import Llama
        model = Llama(**settings)
        formatter = None
        metadata = dict(getattr(model, "metadata", {}) or {})
        profile = {key: str(metadata.get(key, ""))[:65536] for key in
                   ("general.architecture", "general.name", "general.file_type", "tokenizer.chat_template")}
        profile["template_thinking_supported"] = "enable_thinking" in profile["tokenizer.chat_template"]
        connection.send(("ready", profile))
        while True:
            operation, value = connection.recv()
            try:
                if operation == "tokenize":
                    connection.send(("result", model.tokenize(value)))
                elif operation == "generate":
                    template_thinking = value.pop("template_thinking", None)
                    if template_thinking is None:
                        chunks = model.create_chat_completion(**value)
                    else:
                        if formatter is None:
                            formatter = thinking_chat_formatter(model)
                        chunks = thinking_chat_completion(model, formatter, template_thinking, **value)
                    try:
                        for chunk in chunks:
                            connection.send(("chunk", chunk))
                            # Pull one chunk at a time: stopping a response leaves no
                            # unread output that could corrupt the next token count.
                            action, _ = connection.recv()
                            if action == "stop":
                                break
                            if action != "next":
                                raise RuntimeError("Invalid model stream command")
                    finally:
                        chunks.close()
                    connection.send(("done", None))
                else:
                    raise RuntimeError("Unknown model command")
            except Exception as error:
                connection.send(("error", str(error)))
    except (EOFError, BrokenPipeError, ConnectionResetError):
        pass
    except Exception as error:
        try:
            connection.send(("error", str(error)))
        except (EOFError, OSError):
            pass
    finally:
        if model is not None:
            model.close()
        connection.close()


class ProcessModel:
    """Small synchronous proxy; ModelRuntime serializes inference and loading."""

    def __init__(self, **settings):
        context = multiprocessing.get_context("spawn")
        self.connection, child = context.Pipe()
        self._close_lock = threading.Lock()
        self._closed = False
        parent = psutil.Process()
        self.process = context.Process(target=_serve, args=(child, settings, parent.pid, parent.create_time()),
                                       name="playground-model", daemon=True)
        try:
            self.process.start()
        except BaseException:
            self.connection.close()
            raise
        finally:
            child.close()

    @property
    def alive(self):
        return not self._closed and self.process.is_alive()

    def _receive(self):
        try:
            kind, value = self.connection.recv()
        except (EOFError, OSError) as error:
            raise RuntimeError("The model worker stopped. Load the model again to continue.") from error
        if kind == "error":
            raise RuntimeError(value)
        return kind, value

    def wait_ready(self):
        kind, profile = self._receive()
        if kind != "ready":
            raise RuntimeError("The model worker did not finish loading")
        self.metadata = profile if isinstance(profile, dict) else {}

    def tokenize(self, value):
        self.connection.send(("tokenize", value))
        kind, result = self._receive()
        if kind != "result":
            raise RuntimeError("Invalid tokenizer response")
        return result

    def create_chat_completion(self, **kwargs):
        self.connection.send(("generate", kwargs))
        waiting = False
        try:
            while True:
                kind, chunk = self._receive()
                if kind == "done":
                    return
                if kind != "chunk":
                    raise RuntimeError("Invalid model response")
                waiting = True
                yield chunk
                self.connection.send(("next", None))
                waiting = False
        finally:
            if waiting and self.alive:
                self.connection.send(("stop", None))
                kind, _ = self._receive()
                if kind != "done":
                    raise RuntimeError("The model stream did not stop cleanly")

    def close(self):
        # Independent of recv(): cancellation must interrupt a blocked native load.
        with self._close_lock:
            if self._closed:
                return
            if self.process.is_alive():
                self.process.terminate()
            self.process.join(timeout=3)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(timeout=3)
            if self.process.is_alive():
                raise RuntimeError("The model worker could not be stopped. Try Unload again.")
            self.connection.close()
            self._closed = True
            self.process.close()
