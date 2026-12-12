# Python 3.10+ | Orbitals.exe and SDK test process | Win64 | UE5, minor version unverified
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "native_lan"))
import launch


class LaunchTests(unittest.TestCase):
    def test_shader_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / "games" / "Orbitals"
            game.mkdir(parents=True)
            live = root / "games" / "nxshader" / "nxs_live.py"
            live.parent.mkdir()
            live.touch()
            with self.assertRaisesRegex(ValueError, "dmsh_abi[.]h"):
                launch.configure_graphics(game, {})
            launch.configure_graphics(game, {"SWR_NO_NXS_LIVE": "1"})
            header = root / "runtime" / "nvn" / "gfx" / "dmsh_abi.h"
            header.parent.mkdir(parents=True)
            header.touch()
            launch.configure_graphics(game, {})
            source = root / "tools" / "nxshader"
            source.mkdir(parents=True)
            live.rename(source / live.name)
            launch.configure_graphics(game, {})

    def test_peers(self):
        for a, b in (("26.10.1.2", "26.10.1.3"), ("100.64.0.1", "100.127.255.254"),
                     ("192.168.2.3", "10.0.2.3"), ("127.0.0.1", "127.0.0.2")):
            self.assertEqual(launch.addresses(b, a, 47015), (a, b))
        for a, b in (("26.10.1.2", "8.8.8.8"), ("10.0.0.1", "26.10.1.3"),
                     ("100.63.0.1", "100.64.0.1"), ("127.0.0.1", "127.0.0.1"),
                     ("127.0.0.1", "localhost")):
            with self.assertRaises(ValueError):
                launch.addresses(b, a, 47015)

    def test_editions(self):
        launch.check_build(launch.PASS_BUILD, "host", True)
        launch.check_build(launch.FULL_BUILD, "host", False)
        with self.assertRaises(ValueError):
            launch.check_build(launch.PASS_BUILD, "host", False)
        with self.assertRaises(ValueError):
            launch.check_build("unknown", "join", False)

    def test_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            existing = data / "romfs_overlay" / launch.ENGINE
            existing.parent.mkdir(parents=True)
            existing.write_text("[SystemSettings]\nr.ScreenPercentage=80\n")
            command = data / "romfs" / "UECommandLine.txt"
            command.parent.mkdir()
            command.write_text("-project=Orbitals")
            for role in ("host", "join"):
                host = role == "host"
                root = data / role
                launch.make_overlay(root, data, host, "26.1.1.1", "26.1.1.2")
                text = (root / launch.ENGINE).read_text()
                self.assertIn("r.ScreenPercentage=80", text)
                self.assertEqual(text.count("!NetDriverDefinitions=ClearArray"), 2)
                self.assertEqual(text.count('DefName="GameNetDriver"'), 2)
                self.assertEqual("LocalMapOptions=?listen" in text, host)
                self.assertEqual("GameDefaultMap=\nLocalMapOptions=26.1.1.2:7777" in text, not host)
                self.assertEqual("GameDefaultMap=" in text, not host)
                url = (root / "UECommandLine.txt").read_text()
                self.assertTrue(url.startswith(launch.FRONTEND + "?listen" if host else "26.1.1.2:7777 "))
                self.assertIn("-project=Orbitals", url)
                self.assertIn("-MULTIHOME=26.1.1.1", url)
            self.assertEqual(command.read_text(), "-project=Orbitals")
            self.assertNotIn("NetDriver", existing.read_text())


@unittest.skipUnless(sys.platform == "win32", "Win64 SDK link")
class LinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = Path(folder.name) / "lan-test.exe"
        gcc = ROOT / "gcc" / "Library" / "bin" / "x86_64-w64-mingw32-gcc.exe"
        env = dict(os.environ, PATH=str(gcc.parent) + os.pathsep + os.environ["PATH"])
        subprocess.run([str(gcc) if gcc.exists() else "gcc", "-std=gnu17", "-Wall", "-Wextra",
                        "-Werror", "-Wno-unused-parameter", "-static", "-Iruntime",
                        "tests/native_lan/harness.c", "-o", str(cls.exe), "-lws2_32", "-lbcrypt"],
                       check=True, cwd=ROOT, env=env)

    def setUp(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.env = dict(os.environ, SWR_LAN_PORT=str(port), SWR_LAN_ROLE="host",
                        SWR_LAN_KEY=secrets.token_hex(16), SWR_LAN_BIND="127.0.0.1",
                        SWR_LAN_PEER="127.0.0.2")
        self.env.pop("SWR_NO_HLE", None)

    def run_case(self, case, **kwargs):
        result = subprocess.run([self.exe, case], env=dict(self.env, **kwargs), capture_output=True,
                                timeout=10, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(self.env["SWR_LAN_KEY"], result.stderr)

    def test_disabled(self):
        self.run_case("off", SWR_LAN_ROLE="off")
        del self.env["SWR_LAN_ROLE"]
        self.run_case("off")

    def test_atomic_binding(self):
        self.run_case("missing")

    def test_invalid_settings(self):
        for key, value in (("ROLE", "client"), ("KEY", "0" * 32), ("KEY", "z" * 32),
                           ("KEY", "ab"), ("PORT", "0"), ("PORT", "65536"), ("PORT", "bad"),
                           ("PEER", "8.8.8.8"), ("PEER", "127.0.0.1"), ("PEER", "26.1.1.1")):
            with self.subTest(key=key, value=value):
                self.run_case("invalid", **{"SWR_LAN_" + key: value})

    def test_sdk_memory_ports_packets_replay_and_timeout(self):
        self.run_case("sdk")

    def run_pair(self, case, **kwargs):
        other = dict(self.env, SWR_LAN_BIND="127.0.0.2", SWR_LAN_PEER="127.0.0.1",
                     SWR_LAN_ROLE="join")
        other.update(kwargs)
        with subprocess.Popen([self.exe, case], env=self.env, stderr=subprocess.PIPE, text=True) as p:
            try:
                result = subprocess.run([self.exe, case], env=other, capture_output=True,
                                        timeout=12, text=True)
                stderr = p.communicate(timeout=6)[1]
            finally:
                if p.poll() is None:
                    p.kill()
            self.assertEqual(p.returncode, 0, stderr)
            self.assertEqual(result.returncode, 0, result.stderr)
            for text in (stderr, result.stderr):
                self.assertEqual("peer authenticated" in text, case == "pair")
                self.assertNotIn(self.env["SWR_LAN_KEY"], text)

    def test_two_processes(self):
        self.run_pair("pair")

    def test_wrong_secret(self):
        self.run_pair("wrong", SWR_LAN_KEY=secrets.token_hex(16))

    def test_same_role(self):
        self.run_pair("wrong", SWR_LAN_ROLE="host")


if __name__ == "__main__":
    unittest.main(verbosity=2)
