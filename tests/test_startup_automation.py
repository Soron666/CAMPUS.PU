"""Windows launcher and sign-in automation safety checks."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestStartupAutomation(unittest.TestCase):
    def setUp(self) -> None:
        self.launcher = (ROOT / "run_campus_pu.bat").read_text(encoding="utf-8")
        self.setup = (ROOT / "setup_campus_pu_startup.ps1").read_text(encoding="utf-8")

    def test_launcher_repairs_all_locked_python_dependencies_in_the_project_venv(self):
        self.assertIn(r'set "VENV_PY=%~dp0.venv\Scripts\python.exe"', self.launcher)
        self.assertIn(
            '"%PY%" -m pip install --disable-pip-version-check -r "%~dp0requirements.lock"',
            self.launcher,
        )
        self.assertNotIn('python -m pip install', self.launcher.lower())
        self.assertNotIn('pip install -g', self.launcher.lower())

    def test_pip_cache_and_temp_stay_on_the_project_drive(self):
        self.assertIn('set "PIP_CACHE_DIR=%~dp0.cache\\pip"', self.launcher)
        self.assertIn('set "TEMP=%~dp0.cache\\tmp"', self.launcher)
        self.assertIn('set "TMP=%~dp0.cache\\tmp"', self.launcher)

    def test_bridge_dependencies_are_repaired_when_node_and_npm_exist(self):
        self.assertIn("where node", self.launcher)
        self.assertIn("where npm", self.launcher)
        self.assertIn('pushd "%~dp0campus_pu\\whatsapp_bridge"', self.launcher)
        self.assertIn("call npm ls --depth=0", self.launcher)
        self.assertIn("call npm ci --no-audit --no-fund", self.launcher)
        self.assertIn("Never install Node.js system-wide", self.launcher)
        self.assertNotIn("npm install -g", self.launcher.lower())

    def test_startup_is_per_user_reuses_the_launcher_and_can_be_removed(self):
        self.assertIn("GetFolderPath('Startup')", self.setup)
        self.assertIn("'run_campus_pu.bat'", self.setup)
        self.assertIn("-f $launcher", self.setup)
        self.assertIn('if /i "%CMD%"=="serve"  goto :serve', self.launcher)
        self.assertIn("from campus_pu.lifecycle import running_pid", self.launcher)
        self.assertIn("running_pid(Settings.from_env())", self.launcher)
        self.assertIn(" serve\"' -f $launcher", self.setup)
        self.assertIn('[switch]$Remove', self.setup)
        self.assertIn('Remove-Item -LiteralPath $shortcutPath', self.setup)
        self.assertNotIn('Register-ScheduledTask', self.setup)
        self.assertNotIn('HKLM:', self.setup)

    def test_server_start_shortcut_installs_dependencies_and_reuses_the_launcher(self):
        server_start = (ROOT / "start_server.bat").read_text(encoding="utf-8")

        self.assertIn('call "%~dp0run_campus_pu.bat" serve', server_start)
        self.assertIn('if /i "%CMD%"=="server" goto :serve', self.launcher)
        self.assertIn(r'set "VENV_PY=%~dp0.venv\Scripts\python.exe"', self.launcher)
        self.assertIn(
            '"%PY%" -m pip install --disable-pip-version-check -r "%~dp0requirements.lock"',
            self.launcher,
        )
        self.assertIn('if /i "%CMD%"=="serve"  goto :serve', self.launcher)


if __name__ == "__main__":
    unittest.main()
