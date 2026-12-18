"""Exercise first-run setup without creating environments or installing packages."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import call, patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1]), *sys.path]):
    import playground_startup as startup


class StartupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent, prefix=".startup-")
        self.root = Path(self.enterContext(temp)).resolve()
        self.run_command = self.enterContext(patch.object(subprocess, "run"))
        self.enterContext(patch.object(sys, "stdout", io.StringIO()))
        self.stderr = self.enterContext(patch.object(sys, "stderr", io.StringIO()))


class RuntimeTests(StartupTests):
    def setUp(self):
        super().setUp()
        self.env = self.root / ".venv"
        self.python = self.env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        self.ready = self.enterContext(patch.object(startup, "runtime_ready", return_value=False))
        self.builder = self.enterContext(patch.object(startup.venv, "EnvBuilder"))
        self.launch = self.enterContext(patch.object(subprocess, "call", return_value=7))

    def test_working_runtime_is_untouched(self):
        self.ready.return_value = True
        startup.ensure_runtime(self.root)
        self.builder.assert_not_called()
        self.launch.assert_not_called()
        self.run_command.assert_not_called()

    def assert_relaunch(self):
        args = ["--no-browser", "--port", "8123", "--classic"]
        with patch.object(sys, "argv", ["main.py", *args]), self.assertRaises(SystemExit) as exit_status:
            startup.ensure_runtime(self.root)
        self.assertEqual(exit_status.exception.code, 7)
        self.launch.assert_called_once_with([str(self.python), str(self.root / "main.py"), *args])
        self.run_command.assert_not_called()

    def test_create_private_environment_and_forward_arguments_and_exit_code(self):
        self.assert_relaunch()
        self.builder.assert_called_once_with(with_pip=True)
        self.builder.return_value.create.assert_called_once_with(self.env)

    def test_reuse_existing_private_interpreter(self):
        self.python.parent.mkdir(parents=True)
        self.python.touch()
        self.assert_relaunch()
        self.builder.assert_not_called()

    def test_install_and_recheck_only_inside_private_environment(self):
        self.ready.side_effect = [False, True]
        with patch.object(sys, "prefix", str(self.env)), patch.object(sys, "executable", str(self.python)):
            startup.ensure_runtime(self.root)
        self.run_command.assert_called_once_with(
            [str(self.python), "-m", "pip", "install", "--disable-pip-version-check",
             "--prefer-binary", "-r", str(self.root / "requirements-runtime.txt")],
            cwd=self.root, check=True)
        self.assertEqual(self.ready.call_count, 2)
        self.builder.assert_not_called()
        self.launch.assert_not_called()


class FrontendTests(StartupTests):
    def setUp(self):
        super().setUp()
        self.source = self.root / "frontend2"
        self.source.mkdir()
        (self.source / "package.json").write_text('{"packageManager":"pnpm@9.8.7"}', encoding="utf-8")
        (self.source / "pnpm-lock.yaml").touch()
        self.assets = self.source / "dist" / "assets"
        self.which = self.enterContext(patch.object(startup.shutil, "which", return_value=None))

    def write_bundle(self):
        self.assets.mkdir(parents=True, exist_ok=True)
        (self.assets.parent / "index.html").write_text(
            '<script src="/frontend2/assets/index-ab_1.js"></script>'
            '<link rel="stylesheet" href="/frontend2/assets/style-cd_2.css">', encoding="utf-8")
        (self.assets / "index-ab_1.js").write_bytes(b"main()")
        (self.assets / "style-cd_2.css").write_bytes(b"body{}")

    def test_complete_bundle_skips_node_and_package_installation(self):
        self.write_bundle()
        self.assertTrue(startup.ensure_frontend(self.root))
        self.which.assert_not_called()
        self.run_command.assert_not_called()

    def assert_rebuild(self, command):
        def build(args, **kwargs):
            if args[-2:] == ["run", "build"]:
                self.write_bundle()

        self.run_command.side_effect = build
        self.assertTrue(startup.ensure_frontend(self.root))
        self.assertEqual(self.run_command.call_args_list, [
            call([*command, "install", "--frozen-lockfile"], cwd=self.source, check=True),
            call([*command, "run", "build"], cwd=self.source, check=True),
        ])

    def test_missing_bundle_prefers_pnpm(self):
        self.which.side_effect = {"pnpm": "tools/pnpm", "npx": "tools/npx"}.get
        self.assert_rebuild(["tools/pnpm"])

    def test_truncated_stylesheet_rebuilds_with_pinned_pnpm_via_npx(self):
        self.write_bundle()
        (self.assets / "style-cd_2.css").write_bytes(b"")
        self.which.side_effect = {"npx": "tools/npx"}.get
        self.assert_rebuild(["tools/npx", "--yes", "pnpm@9.8.7"])

    def test_missing_tools_fall_back_to_classic(self):
        self.assertFalse(startup.ensure_frontend(self.root))
        self.run_command.assert_not_called()
        self.assertIn("classic", self.stderr.getvalue())

    def test_build_that_leaves_missing_assets_falls_back_to_classic(self):
        self.write_bundle()
        (self.assets / "index-ab_1.js").unlink()
        self.which.side_effect = {"pnpm": "tools/pnpm"}.get
        self.assertFalse(startup.ensure_frontend(self.root))
        self.run_command.assert_called_with(["tools/pnpm", "run", "build"], cwd=self.source, check=True)
        self.assertIn("classic", self.stderr.getvalue())

    def test_invalid_package_manager_does_not_run_commands(self):
        (self.source / "package.json").write_text('{"packageManager":null}', encoding="utf-8")
        self.assertFalse(startup.ensure_frontend(self.root))
        self.run_command.assert_not_called()
        self.assertIn("classic", self.stderr.getvalue())

    def test_failed_install_skips_build_and_falls_back_to_classic(self):
        self.which.side_effect = {"pnpm": "tools/pnpm"}.get
        self.run_command.side_effect = subprocess.CalledProcessError(1, "pnpm install")
        self.assertFalse(startup.ensure_frontend(self.root))
        self.run_command.assert_called_once_with(
            ["tools/pnpm", "install", "--frozen-lockfile"], cwd=self.source, check=True)
        self.assertIn("classic", self.stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
