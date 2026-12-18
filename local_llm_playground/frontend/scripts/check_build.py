"""Rebuild from a clean source tree and compare the complete Python-served distribution."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile

SOURCE = Path(__file__).resolve().parents[1]


def manifest(directory):
    return {p.relative_to(directory).as_posix(): sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file()}


def main():
    pnpm = shutil.which("pnpm")
    if not pnpm:
        raise SystemExit("Install pnpm before running this check.")
    expected = manifest(SOURCE / "dist")
    if "index.html" not in expected:
        raise SystemExit("Build the live client first with pnpm run build.")
    with tempfile.TemporaryDirectory(dir=SOURCE.parent / "tests", prefix=".rebuild-") as tmp:
        copy = Path(tmp) / "frontend"
        shutil.copytree(SOURCE / "src", copy / "src")
        for filename in ("package.json", "pnpm-lock.yaml", "vite.config.ts", "tsconfig.json", "index.html"):
            shutil.copyfile(SOURCE / filename, copy / filename)
        presets = SOURCE.parent / "frontendStandalone" / "presets.json"
        (copy.parent / "frontendStandalone").mkdir()
        shutil.copyfile(presets, copy.parent / "frontendStandalone" / presets.name)
        for args in (["--version"], ["install", "--frozen-lockfile", "--offline"], ["run", "build"]):
            subprocess.run([pnpm, *args], cwd=copy, check=True)
        actual = manifest(copy / "dist")
        if actual != expected:
            mismatched = sorted(p for p in set(actual) | set(expected) if actual.get(p) != expected.get(p))
            raise SystemExit("Build output differs: " + ", ".join(mismatched))
        for file, digest in actual.items():
            print(digest, file)
        print("PASS offline frozen install and byte-identical production build")


if __name__ == "__main__":
    main()
