import asyncio
import os
import signal
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from aiohttp import web

from backend import main as backend_main
from backend.settings import Settings
from backend.web import Services

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "backend" / "main.py"
SECRET = "a-proxy-secret-for-tests"

# main.py as it runs for real, with a stand-in for the desk.
WITH_FAKE_DESK = """
import runpy, sys, types
sys.path.insert(0, {root!r})
desk = types.SimpleNamespace(start=lambda: {start}, close=lambda: None, briefing=None)
sys.modules["backend.orchestrator"] = types.SimpleNamespace(Orchestrator=lambda *_a, **_k: desk)
sys.path[0] = {folder!r}
runpy.run_path({main!r}, run_name="__main__")
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Refusals(unittest.TestCase):
    def start(self, **env):
        with tempfile.TemporaryDirectory() as folder:
            return subprocess.run([sys.executable, str(MAIN)], env={"KIRO_VOICE_DATA_DIR": folder, **env}, cwd=folder,
                                  capture_output=True, text=True, timeout=30)

    def test_missing_port_or_secret(self):
        for env, named in (({}, ("PORT", "KIROCREW_PROXY_SECRET")), ({"PORT": "8000"}, ("KIROCREW_PROXY_SECRET",)),
                           ({"KIROCREW_PROXY_SECRET": SECRET}, ("PORT",)),
                           ({"KIROCREW_PROXY_SECRET": SECRET, "PORT": "99999"}, ("PORT",)),
                           ({"KIROCREW_PROXY_SECRET": SECRET, "PORT": "0"}, ("PORT",)),
                           ({"KIROCREW_PROXY_SECRET": SECRET, "PORT": "eighty"}, ("PORT",)),
                           ({"KIROCREW_PROXY_SECRET": "", "PORT": "8000"}, ("KIROCREW_PROXY_SECRET",))):
            with self.subTest(env=env):
                result = self.start(**env)
                self.assertEqual(result.returncode, 2, result.stderr)
                for name in named:
                    self.assertIn(name, result.stderr)
                self.assertIn("exit code=2", result.stderr.splitlines()[-1])
                self.assertNotIn(SECRET, result.stderr)


class WholeProcess(unittest.IsolatedAsyncioTestCase):
    async def run_it(self, start="None", stop=None):
        port = free_port()
        script = WITH_FAKE_DESK.format(root=str(ROOT), folder=str(MAIN.parent), main=str(MAIN), start=start)
        with tempfile.TemporaryDirectory() as folder:
            process = await asyncio.create_subprocess_exec(
                sys.executable, "-c", script, stderr=subprocess.PIPE, cwd=folder,
                env={"KIRO_VOICE_DATA_DIR": folder, "KIROCREW_PROXY_SECRET": SECRET, "PORT": str(port)})
            try:
                if stop:
                    async with asyncio.timeout(20):
                        while True:
                            try:
                                _, writer = await asyncio.open_connection("127.0.0.1", port)
                                break
                            except OSError:
                                await asyncio.sleep(0.02)
                    writer.close()
                    process.send_signal(stop)
                _, log = await asyncio.wait_for(process.communicate(), 20)
            finally:
                if process.returncode is None:
                    process.kill()
        return process.returncode, log.decode().splitlines()

    async def test_the_last_line_names_the_signal(self):
        for stop in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(signal=stop.name):
                code, lines = await self.run_it(stop=stop)
                self.assertEqual(code, 0, lines)
                self.assertTrue(any("lifecycle: started pid=" in line for line in lines), lines)
                self.assertTrue(any(f"lifecycle: stopped ({stop.name})" in line for line in lines), lines)
                self.assertIn(stop.name, lines[-1])

    async def test_a_crash_is_one_line_and_the_exit_is_logged(self):
        code, lines = await self.run_it(start="[][0:1].index('" + "x " * 200 + "')")
        self.assertEqual(code, 1, lines)
        crash, = (line for line in lines if "crash" in line and "ValueError" in line)
        self.assertLess(len(crash), 320)
        self.assertIn("exit code=1", lines[-1])


class Binding(unittest.IsolatedAsyncioTestCase):
    async def test_only_this_machine_can_connect(self):
        runners = []

        class Runner(web.AppRunner):
            def __init__(self, *args, **options):
                super().__init__(*args, **options)
                runners.append((self, options))

        async def nothing():
            pass

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(web, "AppRunner", Runner):
            services = Services(settings=Settings(folder), secret=SECRET, gateway_origin="", port=1,
                                crew=SimpleNamespace(), desk=SimpleNamespace(start=nothing, close=nothing))
            port = free_port()
            serving = asyncio.create_task(backend_main.serve(services, port))
            async with asyncio.timeout(5):
                while not (runners and runners[0][0].addresses):
                    await asyncio.sleep(0.005)
            runner, options = runners[0]
            self.assertEqual(runner.addresses, [("127.0.0.1", port)])
            self.assertIsNone(options["access_log"])
            os.kill(os.getpid(), signal.SIGTERM)
            self.assertEqual(await asyncio.wait_for(serving, 5), "SIGTERM")
        self.assertEqual(services.stop_reason, "SIGTERM")


class AppFolder(unittest.TestCase):
    def test_the_backend_folder_is_not_searched(self):
        with mock.patch.object(sys, "path", [str(MAIN.parent), "/elsewhere"]):
            backend_main.use_app_folder()
            self.assertEqual(sys.path, [str(ROOT), "/elsewhere"])


if __name__ == "__main__":
    unittest.main()
