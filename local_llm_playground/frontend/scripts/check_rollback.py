"""Check Python startup and rollback with the production build and temporary chats.

FastAPI requests run in process. No browser, network listener or model worker starts.
"""
from pathlib import Path
import re
import sys
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient

from check_live import ROOT, import_backend, isolated_backend
import main as launcher


def check_launcher(root, args, path):
    with (
        patch.object(launcher, "ROOT", root),
        patch.object(sys, "argv", ["main.py", *args]),
        patch.object(launcher, "clear_stale_server"),
        patch.object(launcher, "ensure_runtime"),
        patch("uvicorn.Server") as server,
        patch.object(launcher.threading, "Thread") as worker,
        patch.object(launcher.webbrowser, "open") as opened,
    ):
        server.return_value.started = True
        launcher.main()
        server.return_value.run.assert_called_once_with()
        config = server.call_args.args[0]
        assert config.host == "127.0.0.1" and config.app == "backend:app"
        worker.return_value.start.assert_called_once_with()
        worker.call_args.kwargs["target"]()
        if "--no-browser" in args:
            opened.assert_not_called()
        else:
            opened.assert_called_once_with(f"http://127.0.0.1:{config.port}{path}")


def check_original(client):
    for url, file in (
        ("/classic/", "frontendStandalone/index.html"),
        ("/assets/app.js", "frontendStandalone/app.js"),
    ):
        response = client.get(url, follow_redirects=False)
        assert response.status_code == 200 and response.content == (ROOT / file).read_bytes(), url


def check_mount(client, root):
    dist = ROOT / "frontend/dist"
    index = client.get("/frontend/", follow_redirects=False)
    assert index.status_code == 200 and index.content == (dist / "index.html").read_bytes()
    assert client.get("/", follow_redirects=False).raise_for_status().content == index.content
    assert client.get("/frontend2/").raise_for_status().content == index.content
    assets = re.findall(r'(?:src|href)="(/frontend/assets/[^"]+)"', index.text)
    assert any(url.endswith(".js") for url in assets) and any(url.endswith(".css") for url in assets)
    # Vite references the lazily loaded highlighter from JavaScript, outside the HTML.
    workers = list((dist / "assets").glob("highlight.worker-*.js"))
    assert len(workers) == 1
    assets.append("/frontend/assets/" + workers[0].name)
    for url in [*assets, "/frontend/licenses.txt"]:
        response = client.get(url).raise_for_status()
        assert response.content == (dist / url.removeprefix("/frontend/")).read_bytes(), url
        assert client.get(url.replace("/frontend/", "/frontend2/")).raise_for_status().content == response.content
    # Put a real sibling of dist in the temporary copy so a mount of the
    # entire frontend directory would expose it and fail this check.
    (root / "frontend/preview.html").write_text("Private fixture", encoding="utf-8")
    assert client.get("/frontend/preview.html").status_code == 404
    assert client.get("/frontend2/preview.html").status_code == 404
    assert client.get("/assets/src/main.ts").status_code == 404


def save_conversation(client, backend, model):
    client.post("/api/model/load", json={"model_path": str(model)}).raise_for_status()
    backend.runtime.llm.reply.set()  # Release the fake model's first-response gate.
    chat = client.post("/api/chats", json={}).raise_for_status().json()
    path = f"/api/chats/{chat['id']}"
    message = "Keep this chat after rollback"
    client.post(path + "/generate", json={
        "message": message, "request_id": "rollback", "expected_model_path": str(model),
    }).raise_for_status()
    saved = client.get(path).raise_for_status().json()
    prompt, answer = saved["messages"]
    assert prompt["content"] == message and answer["status"] == "complete" and answer["content"]
    return saved


def check_saved_chat(client, saved):
    history = client.get("/api/chats").raise_for_status().json()
    assert any(row["id"] == saved["id"] and row["title"] == saved["title"] for row in history)
    assert client.get(f"/api/chats/{saved['id']}").raise_for_status().json() == saved


def check_fallback(project, saved):
    # The mount is selected at import time. Reopen the same on-disk chats.
    original = import_backend(project)
    check_launcher(original.ROOT, [], "/")
    check_launcher(original.ROOT, ["--frontend2"], "/")
    with TestClient(original.app) as client:
        check_original(client)
        assert client.get("/").raise_for_status().content == (ROOT / "frontendStandalone/index.html").read_bytes()
        assert client.get("/frontend/").status_code == 404
        assert client.get("/frontend2/").status_code == 404
        assert client.get("/frontend/licenses.txt").status_code == 404
        check_saved_chat(client, saved)


def main():
    with tempfile.TemporaryDirectory(prefix=".rollback-", dir=ROOT / "tests") as directory:
        project = Path(directory).resolve()
        backend, model = isolated_backend(project, None)
        check_launcher(backend.ROOT, [], "/frontend/")
        check_launcher(backend.ROOT, ["--frontend2"], "/frontend/")
        check_launcher(backend.ROOT, ["--classic"], "/classic/")
        check_launcher(backend.ROOT, ["--no-browser", "--port", "8200"], "/frontend/")
        with TestClient(backend.app) as client:
            check_mount(client, backend.ROOT)
            saved = save_conversation(client, backend, model)
            check_original(client)
            check_saved_chat(client, saved)
        print("PASS default launch, production assets and return to the original app with shared history")

        dist = project / ROOT.name / "frontend/dist"
        (dist / "index.html").rename(project / "disabled-index.html")
        check_fallback(project, saved)
        print("PASS missing index falls back to the original app and leaves stale assets unmounted")
        dist.rename(project / "disabled-build")
        check_fallback(project, saved)
        print("PASS default and flagged startup without a build, original assets and saved conversation")


if __name__ == "__main__":
    main()
