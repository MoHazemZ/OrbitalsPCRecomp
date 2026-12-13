# Python 3.10+ | Orbitals.exe and SDK test process | Win64 | UE5, minor version unverified
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "native_lan"))
import launch


class LaunchTests(unittest.TestCase):
    def test_audio_defaults_and_muted_launch_warning(self):
        for env, muted in (({}, False), ({"SWR_AUDIO_MUTE": "1"}, True), ({"SWR_AUDIO_VOLUME": "0"}, True)):
            log = io.StringIO()
            with mock.patch.object(launch.subprocess, "Popen") as run, redirect_stdout(log):
                with launch.start_game(["Orbitals.exe"], Path("Orbitals.exe"), env.copy(), "game"):
                    pass
            self.assertEqual(run.call_args.kwargs["env"], env)
            self.assertEqual("Game audio is muted" in log.getvalue(), muted)

    def test_display_override_is_explicit_and_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Orbitals.exe"
            cmd = [str(exe), "--renderer=vulkan"]
            exe.write_bytes(b"NXRT_VK_STAGGER_COOLING")
            with self.assertRaises(ValueError):
                launch.select_runtime(cmd, exe, "smooth", "1920x1200")
            exe.write_bytes(b"NXRT_VK_STAGGER_COOLING 1280x800 1920x1200 2560x1600")
            for mode in ("1280x800", "1920x1200", "2560x1600"):
                self.assertEqual(launch.select_runtime(cmd, exe, "smooth", mode),
                                 [*cmd, "--docked=1", "--display_resolution=" + mode])
            self.assertEqual(launch.select_runtime(cmd, exe, "smooth"), cmd)
            self.assertEqual(len(cmd), 2)
            for frames, display in (("fast", "1920x1200"), ("smooth", "1920x1200x")):
                with self.assertRaises(ValueError):
                    launch.select_runtime(cmd, exe, frames, display)

    def test_menu_resolution_is_local_to_each_launch(self):
        with mock.patch.object(launch, "build_id", return_value=launch.FULL_BUILD), \
                mock.patch.object(launch, "launch", return_value=0) as run, \
                mock.patch("builtins.input", side_effect=["r", "1", "r", "4", "127.0.0.2", "f", "1"]), \
                redirect_stdout(io.StringIO()):
            launch.menu()
            launch.menu("smooth", "1920x1200")
            launch.menu("smooth", "1920x1200")
        selected = [(c.args[0].role, c.args[0].frames, c.args[0].display) for c in run.call_args_list]
        self.assertEqual(selected, [("offline", "smooth", "1920x1200"),
                                    ("join", "smooth", "1280x800"), ("offline", "game", "game")])

    def test_smooth_profile_is_opt_in(self):
        fast, smooth = {}, {}
        custom = {"NXRT_VK_STAGGER_COOLING": "0"}
        with redirect_stdout(io.StringIO()):
            launch.apply_frame_profile(fast, "fast")
            launch.apply_frame_profile(smooth, "smooth")
            launch.apply_frame_profile(custom, "smooth")
        self.assertEqual(smooth, dict(fast, NXRT_VK_STAGGER_COOLING="1"))
        self.assertEqual(custom, dict(fast, NXRT_VK_STAGGER_COOLING="0"))

    def test_companion_does_not_replace_standard_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Orbitals.exe"
            other = exe.with_name("Orbitals-Smooth.exe")
            command = [str(exe), "--renderer=vulkan"]
            marker = b"NXRT_VK_STAGGER_COOLING"
            exe.write_bytes(b"old")
            with self.assertRaises(ValueError):
                launch.select_runtime(command, exe, "smooth")
            other.write_bytes(marker)
            for profile in ("fast", "game", "60"):
                self.assertEqual(launch.select_runtime(command, exe, profile), command)
            self.assertEqual(launch.select_runtime(command, exe, "smooth"),
                             [str(other), "--renderer=vulkan"])
            self.assertEqual(exe.read_bytes(), b"old")
            other.unlink()
            exe.write_bytes(marker)
            self.assertEqual(launch.select_runtime(command, exe, "smooth"), command)

    def test_smooth_process_settings_fall_back_cleanly(self):
        with mock.patch.object(launch, "prefer_interactive_timing", side_effect=OSError) as timing, \
                mock.patch.object(launch, "prefer_fast_cores", return_value=0), \
                mock.patch.object(launch, "select_runtime", side_effect=lambda cmd, *_: cmd), \
                redirect_stdout(io.StringIO()):
            for mode in ("game", "60", "fast", "smooth"):
                cmd = [sys.executable, "-B", "-c", "raise SystemExit(3)"]
                with launch.start_game(cmd, Path(sys.executable), dict(os.environ), mode) as proc:
                    self.assertEqual(proc.wait(), 3)
            timing.assert_called_once_with(proc.pid)

    def test_frame_profiles_are_opt_in_and_honor_overrides(self):
        env = {"SWR_PRESENT_INTERVAL": "2", "NXRT_VK_COMPLETION_WAKE": "0"}
        original = env.copy()
        launch.apply_frame_profile(env, "game")
        self.assertEqual(env, original)
        with redirect_stdout(io.StringIO()):
            launch.apply_frame_profile(env, "fast")
            basic = {}
            launch.apply_frame_profile(basic, "60")
        self.assertEqual(env, dict(original, SWR_ASYNC_SUBMIT="1", SWR_SYNC_TARGET_FENCE="1"))
        self.assertEqual(basic, {"SWR_PRESENT_INTERVAL": "1", "SWR_ASYNC_SUBMIT": "1"})
        with self.assertRaises(ValueError):
            launch.apply_frame_profile({}, "invalid")

    def test_hybrid_cpu_selection(self):
        def core(index, physical, speed, group=0, flags=0):
            return struct.pack("<IIIHBB2xBB12x", 32, 0, index + 256, group,
                               index, physical, speed, flags)
        fast = b"".join(core(i, i // 2, 1) for i in range(12))
        records = fast + core(12, 6, 0) + core(13, 7, 0)
        self.assertEqual(launch.performance_mask(records, 0xffff), 0x555)
        self.assertEqual(launch.performance_mask(records, 0xfffe), 0x556)
        self.assertEqual(launch.performance_mask(records, 0xfffc), 0)
        for invalid in (fast, records[:-1], b"\0" * 32, records + core(0, 0, 1, group=1)):
            self.assertEqual(launch.performance_mask(invalid, 0xffff), 0)
        reserved = core(0, 0, 1, flags=2) + records[32:]
        self.assertEqual(launch.performance_mask(reserved, 0xffff), 0x556)

    def test_fast_profile_keeps_display_clock(self):
        with redirect_stdout(io.StringIO()):
            env = {}
            launch.apply_frame_profile(env, "fast")
            custom = {"NXRT_VK_PRESENT": "fifo", "SWR_PACE": "1"}
            launch.apply_frame_profile(custom, "fast")
        self.assertEqual(env, {"SWR_PRESENT_INTERVAL": "1", "SWR_ASYNC_SUBMIT": "1",
                               "SWR_SYNC_TARGET_FENCE": "1", "NXRT_VK_COMPLETION_WAKE": "1",
                               "SWR_PACE": "0", "NXRT_VK_PRESENT": "mailbox"})
        self.assertEqual(custom["NXRT_VK_PRESENT"], "fifo")
        self.assertEqual(custom["SWR_PACE"], "1")

    def test_menu_profile_is_session_only(self):
        with mock.patch.object(launch, "build_id", return_value=launch.FULL_BUILD), \
                mock.patch.object(launch, "launch", return_value=0) as run, \
                mock.patch("builtins.input", side_effect=["f", "1", "1", "f", "5", "127.0.0.2"]), \
                redirect_stdout(io.StringIO()):
            launch.menu()
            launch.menu()
            launch.menu("60")
        choices = [(call.args[0].role, call.args[0].frames) for call in run.call_args_list]
        self.assertEqual(choices, [("offline", "60"), ("offline", "game"), ("host", "fast")])

    def test_no_affinity_change_for_basic_profile(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(launch, "prefer_fast_cores", side_effect=OSError) as prefer, \
                redirect_stdout(io.StringIO()):
            exe = Path(tmp) / "Orbitals.exe"
            for mode in ("game", "60", "fast"):
                cmd = [sys.executable, "-B", "-c", "raise SystemExit(9)"]
                with launch.start_game(cmd, exe, dict(os.environ), mode) as proc:
                    self.assertEqual(proc.wait(), 9)
            prefer.assert_called_once_with(proc.pid)

    def test_sdk_check_does_not_set_frame_options(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(launch, "build_id", return_value=launch.FULL_BUILD), \
                mock.patch.object(launch, "addresses", return_value=("127.0.0.1", "127.0.0.2")), \
                mock.patch.dict(os.environ, {"SWR_LAN_KEY": secrets.token_hex(16)}, clear=True), \
                mock.patch.object(launch, "start_game") as game, \
                mock.patch.object(subprocess, "run") as sdk, redirect_stdout(io.StringIO()):
            exe = Path(tmp) / "Orbitals.exe"
            exe.write_bytes(b"--check-lan")
            exe.with_name("Orbitals_code.dll").touch()
            sdk.return_value.returncode = 0
            args = launch.argparse.Namespace(exe=exe, role="join", peer="127.0.0.1", bind=None,
                                             port=47015, check=True, frames="fast")
            self.assertEqual(launch.launch(args), 0)
            game.assert_not_called()
            self.assertEqual(sdk.call_args.args[0], [str(exe.resolve()), "--check-lan"])
            self.assertNotIn("SWR_PRESENT_INTERVAL", sdk.call_args.kwargs["env"])

    def test_game_log_is_scoped_to_current_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Orbitals.exe"
            log = exe.with_suffix(".log")
            old = "LAN: guest bound UDP 14001\n"
            log.write_text(old)
            # Split the first packet message across two reads, then exit immediately.
            script = (
                "from pathlib import Path\n"
                "Path('Orbitals.log').write_bytes(b' ' * (1024*1024-8) + "
                "b'LAN: received 1 guest datagrams, latest 49152 -> 7777\\r\\n'"
                "b'LAN: sent 1 guest datagrams, latest 7777 -> 49152\\r\\n'"
                "b'[vk] pipeline prewarm done: 1437 of 1443 listed made ahead (8.5 s), 1 skipped\\r\\n')\n"
                "raise SystemExit(7)"
            )
            output = io.StringIO()
            with redirect_stdout(output):
                code = launch.run_game([sys.executable, "-B", "-c", script], exe, os.environ, True)
            self.assertEqual(code, 7)
            self.assertEqual(exe.with_suffix(".previous.log").read_text(), old)
            self.assertEqual(output.getvalue().count("Game packets exchanged"), 1)
            self.assertIn("1,437 pipelines built ahead, 5 already available, 1 skipped", output.getvalue())
            self.assertNotIn("switched ports", output.getvalue())

    def test_slow_client_and_one_way_traffic(self):
        progress = launch.JoinProgress(False)
        self.assertIn("Waiting", progress.update("LAN: peer authenticated", 2))
        self.assertIsNone(progress.update("", 95))
        send = "LAN: sent 1 guest datagrams, latest 49152 -> 7777"
        self.assertIsNone(progress.update(send, 96))
        self.assertIsNone(progress.update("LAN: received 1 guest datagrams, latest 14001 -> 49152", 97))
        self.assertIn("No game reply", progress.update("", 126))
        self.assertIsNone(progress.update("", 130))
        reply = "LAN: received 1000 guest datagrams, latest 7777 -> 49152"
        self.assertIn("PLAY LOCAL", progress.update(reply, 131))
        self.assertIsNone(progress.update(reply, 132))
        self.assertIn("disconnected", progress.update("LAN: peer disconnected, resetting session", 150))
        self.assertIsNone(progress.update(send, 160))

    def test_host_needs_game_traffic_in_both_directions(self):
        progress = launch.JoinProgress(True)
        self.assertIn("listening", progress.update("LAN: guest bound UDP 7777", 15))
        self.assertIn("Waiting", progress.update("LAN: peer authenticated", 39))
        self.assertIn("restart", progress.update("LAN: guest bound UDP 14001", 104))
        self.assertIsNone(progress.update("LAN: received 1 guest datagrams, latest 49152 -> 7777", 133))
        self.assertIn("PLAY LOCAL", progress.update("LAN: sent 1 guest datagrams, latest 7777 -> 49152", 134))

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

    def test_prepared_cache_is_bound_to_the_archive_and_translator(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / "games" / "Orbitals"
            data = game / "Orbitals_data"
            archive = data / "romfs" / "Orbitals" / "Content" / "Paks" / "game.utoc"
            main = data / "exefs" / "main"
            tools = root / "games" / "nxshader"
            header = root / "runtime" / "nvn" / "gfx" / "dmsh_abi.h"
            seed = tools / "pipeline_seeds" / (launch.FULL_BUILD + ".tsv")
            translator = tools / "xlate_bin" / "dmsh_xlate.dll"
            for path in (archive, main, header, seed, translator):
                path.parent.mkdir(parents=True)
                path.touch()
            main.write_bytes(b"NSO0".ljust(64, b"\0") + bytes.fromhex(launch.FULL_BUILD) + bytes(16))
            for name in ("nxs_live", "nxs_prepare", "nxshader", "nxs_front", "nxs_cache", "nxs_spv",
                         "nxs_refl", "dmsh_abi", "dmsh_ampere", "dmsh_meshstage"):
                (tools / (name + ".py")).touch()
            cache = launch.shader_folder(game, tools, launch.FULL_BUILD)
            (cache / "vk").mkdir(parents=True)
            (cache / "LAYOUT").write_text("nxshader-cache 2\n")
            chain = "abcdefff12345678"
            (cache / "vk" / "CHAIN").write_text(chain)
            (cache / "PREPARED").write_text(json.dumps(dict(chain=chain, validated=7, discovered=8,
                                                            invalid=0, failed=1)))
            with redirect_stdout(io.StringIO()):
                env = {}
                launch.configure_graphics(game, env)
                self.assertEqual(env["NXRT_SHADER_CACHE"], str(cache))
                self.assertEqual(env["NXRT_VK_PIPELINE_SEED"], str(seed))
                self.assertEqual(launch.prepare_shaders(game, {}), 0)
                custom = {"NXRT_SHADER_CACHE": "mine", "NXRT_VK_PIPELINE_SEED": "other"}
                launch.configure_graphics(game, custom)
                self.assertEqual(custom["NXRT_SHADER_CACHE"], "mine")
                self.assertEqual(custom["NXRT_VK_PIPELINE_SEED"], "other")
                for path in (archive, translator, header):
                    path.write_bytes(b"new")
                    env = {}
                    launch.configure_graphics(game, env)
                    self.assertNotIn("NXRT_SHADER_CACHE", env)
                    path.write_bytes(b"")
                (cache / "vk" / "CHAIN").write_text("0000000000000000")
                self.assertIsNone(launch.prepared_counts(cache))
                (cache / "PREPARED").write_text("{")
                self.assertIsNone(launch.prepared_counts(cache))
                main.write_bytes(b"NSO0".ljust(96, b"\0"))
                env = {}
                launch.configure_graphics(game, env)
                self.assertNotIn("NXRT_VK_PIPELINE_SEED", env)
                self.assertNotIn("NXRT_SHADER_CACHE", env)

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
