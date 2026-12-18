"""First-run setup. This module must work with the Python standard library alone."""
from importlib.util import find_spec
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import sys
import venv


def runtime_ready():
    modules = ("fastapi", "httpx", "llama_cpp", "psutil", "pypdf", "uvicorn", "pydantic")
    if any(find_spec(name) is None for name in modules):
        return False
    from pydantic import BaseModel
    return hasattr(BaseModel, "model_dump")


def ensure_runtime(root: Path) -> None:
    """Keep working installations (including custom GPU builds) untouched."""
    if runtime_ready():
        return

    directory = root / ".venv"
    executable = directory / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if Path(sys.prefix).resolve() != directory.resolve():
        if not executable.is_file():
            print(f"Creating a private playground environment in {directory}...", flush=True)
            venv.EnvBuilder(with_pip=True).create(directory)
        # Recheck in the private interpreter before installing. A second launch
        # with no network connection should never need pip.
        raise SystemExit(subprocess.call([str(executable), str(root / "main.py"), *sys.argv[1:]]))

    requirements = root / "requirements-runtime.txt"
    print("Installing the playground runtime and GGUF engine in the private environment...", flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                    "--prefer-binary", "-r", str(requirements)], cwd=root, check=True)
    if not runtime_ready():
        raise RuntimeError("Python packages are still missing after installation.")


def frontend_ready(root: Path) -> bool:
    """Check the production entry point and its actual Vite output names."""
    dist = root / "frontend2" / "dist"
    try:
        html = (dist / "index.html").read_text(encoding="utf-8")
        files = re.findall(r'(?:src|href)="/frontend2/assets/([A-Za-z0-9_.-]+)"', html)
        return (any(name.endswith(".js") for name in files)
                and any(name.endswith(".css") for name in files)
                and all((dist / "assets" / name).is_file() and (dist / "assets" / name).stat().st_size
                        for name in files))
    except (OSError, UnicodeError):
        return False


def ensure_frontend(root: Path) -> bool:
    # Normal checkouts already include the runtime JS, CSS and fonts. Only a
    # source-only or incomplete checkout needs the Node toolchain.
    if frontend_ready(root):
        return True
    source = root / "frontend2"
    manifest = source / "package.json"
    if manifest.is_file() and (source / "pnpm-lock.yaml").is_file():
        try:
            package_manager = json.loads(manifest.read_text(encoding="utf-8"))["packageManager"]
            if not re.fullmatch(r"pnpm@\d+\.\d+\.\d+", package_manager):
                raise ValueError("Expected a pinned pnpm version.")
            pnpm, npx = shutil.which("pnpm"), shutil.which("npx")
            command = [pnpm] if pnpm else [npx, "--yes", package_manager] if npx else []
            if command:
                print("Restoring Fieldwork from source with the locked frontend dependencies...", flush=True)
                subprocess.run([*command, "install", "--frozen-lockfile"], cwd=source, check=True)
                subprocess.run([*command, "run", "build"], cwd=source, check=True)
                if frontend_ready(root):
                    return True
        except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
            print(f"Could not rebuild Fieldwork. {error}", file=sys.stderr)
    print("Fieldwork assets are incomplete. Opening the classic playground instead. "
          "Restore frontend2/dist from the repository or install Node.js 24 and retry.", file=sys.stderr)
    return False
