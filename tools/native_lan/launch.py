# Python 3.10+ | Orbitals.exe | SwitchRecomp Win64 | UE5, minor version unverified
"""Start one experimental Orbitals LAN instance or run its SDK link check."""
import argparse
from contextlib import contextmanager
import getpass
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import struct
import subprocess
import sys
import tempfile
import time

RANGES = tuple(map(ipaddress.ip_network, (
    "127.0.0.0/8", "100.64.0.0/10", "26.0.0.0/8",
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
GAME = Path(__file__).resolve().parents[2] / "games" / "Orbitals" / "Orbitals.exe"
FULL_BUILD = "d6efcc0a51c1c792e1a83d986077ce97"
PASS_BUILD = "84dc546cd0896d09582f02293c4edbce"
ENGINE = Path("Orbitals/Saved/Config/Switch2/Engine.ini")
FRONTEND = "/Game/Orbitals/Maps/MainMenu/P_FrontEnd"
DRIVER = "/Script/OnlineSubsystemUtils.IpNetDriver"
FRAME_PROFILES = {"game": "Game settings", "60": "Native 60 FPS target",
                  "fast": "Native 60 FPS target + CPU and GPU timing options",
                  "smooth": "Native 60 FPS target + staggered memory checks"}
DISPLAY_MODES = {"game": "Game settings", "1920x1200": "1920x1200 (16:10)",
                 "1280x800": "1280x800 (16:10)", "2560x1600": "2560x1600 (16:10)"}


def scope(ip):
    for i, network in enumerate(RANGES):
        if ip in network:
            return min(i, 3)
    raise ValueError("Only LAN, Tailscale, Radmin and loopback IPv4 addresses are supported.")


def addresses(peer, bind, port):
    peer = ipaddress.IPv4Address(peer)
    network = scope(peer)
    if not 1024 <= port <= 65535:
        raise ValueError("Use a UDP port between 1024 and 65535.")
    if bind is None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((str(peer), port))  # Ask Windows for the route. Sends no datagram.
            bind = sock.getsockname()[0]
    local = ipaddress.IPv4Address(bind)
    if network != scope(local) or local == peer:
        raise ValueError("Use distinct addresses on the same LAN or VPN. Check the Windows route.")
    return str(local), str(peer)


def build_id(data):
    with (data / "exefs" / "main").open("rb") as file:
        header = file.read(0x60)
    if len(header) != 0x60 or header[:4] != b"NSO0":
        raise ValueError("Expected the extracted exefs/main from an Orbitals installation.")
    return header[0x40:0x50].hex()


def check_build(identity, role, check):
    if identity not in (FULL_BUILD, PASS_BUILD):
        raise ValueError(f"Unrecognized Orbitals build {identity}. Use a matching 1.0.5 installation.")
    if identity == PASS_BUILD and not check:
        if role == "host":
            raise ValueError("This is the Friend's Pass executable. Hosting requires the full game.")
        print("Friend's Pass client is unverified and unsupported by upstream Liftoff.")


def engine_config(host, peer):
    # The game replaces both Engine and GameEngine definitions on Switch2.
    sections = ["[OnlineSubsystem]", "DefaultPlatformService=NULL",
                "[OnlineSubsystemNull]", "bEnabled=true"]
    for section in ("Engine", "GameEngine"):
        sections += [f"[/Script/Engine.{section}]", "!NetDriverDefinitions=ClearArray"]
        for name in ("GameNetDriver", "BeaconNetDriver"):
            sections.append(f'+NetDriverDefinitions=(DefName="{name}",DriverClassName="{DRIVER}",'
                            f'DriverClassNameFallback="{DRIVER}")')
    sections += [f"[{DRIVER}]", "NetConnectionClassName=/Script/OnlineSubsystemUtils.IpConnection",
                 "MaxPortCountToTry=0", "[SystemSettings]", "net.IpNetDriverUseReceiveThread=0"]
    sections.append("[/Script/EngineSettings.GameMapsSettings]")
    if host:
        sections.append("LocalMapOptions=?listen?bIsLanMatch=1")
    else:
        # This shipping build went to the title screen with only a command-line URL.
        # UE concatenates the default map and LocalMapOptions for the initial browse.
        # Keeping the numeric URL out of the soft asset path preserves every octet.
        sections += ["GameDefaultMap=", f"LocalMapOptions={ipaddress.IPv4Address(peer)}:7777"]
    return "\n".join(sections) + "\n"


def make_overlay(root, data, host, local, peer):
    existing = data / "romfs_overlay" / ENGINE
    original = existing.read_text(encoding="utf-8-sig") if existing.is_file() else ""
    path = root / ENGINE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(original + "\n" + engine_config(host, peer), encoding="utf-8")
    url = FRONTEND + "?listen?bIsLanMatch=1" if host else f"{peer}:7777"
    project = (data / "romfs" / "UECommandLine.txt").read_text(encoding="utf-8-sig").strip()
    (root / "UECommandLine.txt").write_text(
        f"{url} {project} -port=7777 -MULTIHOME={local}\n", encoding="utf-8")


def check_shader_layout(game, env):
    # Match runtime/nvn_hook.c search order. nxs_live.py resolves junctions
    # before importing dmsh_abi.py and reads this header at run time.
    if "SWR_NO_NXS_LIVE" in env:
        return
    for root in (game, *game.parents[:3]):
        for folder in (root / "tools" / "nxshader", root / "nxshader"):
            if not (folder / "nxs_live.py").is_file():
                continue
            header = folder.resolve().parents[1] / "runtime" / "nvn" / "gfx" / "dmsh_abi.h"
            if not header.is_file():
                raise ValueError(f"Missing shader translator file {header}. "
                                 "Restore runtime/nvn/gfx/dmsh_abi.h from the matching fork "
                                 "before playing. Missing shaders can leave the screen black.")
            return folder
    print("Live shader translator not found. Only previously cached shaders can draw.",
          file=sys.stderr)


def shader_folder(game, tools, identity):
    # Hash small archive indexes and translation inputs, never the full game or each SPIR-V file.
    fingerprint = hashlib.sha256(identity.encode("ascii"))
    indexes = sorted((game / "Orbitals_data" / "romfs" / "Orbitals" / "Content" / "Paks").glob("*.utoc"))
    libs = sorted(p for p in (tools / "xlate_bin").glob("*") if p.suffix in (".dll", ".json"))
    if not indexes or not libs:
        return None
    sources = [tools / name for name in ("nxshader.py", "nxs_front.py", "nxs_cache.py", "nxs_spv.py",
                                        "nxs_refl.py", "dmsh_abi.py", "dmsh_ampere.py", "dmsh_meshstage.py")]
    sources.append(tools.resolve().parents[1] / "runtime" / "nvn" / "gfx" / "dmsh_abi.h")
    for path in indexes + libs + sources:
        data = path.read_bytes()
        if path.suffix in (".py", ".h"):
            data = data.replace(b"\r\n", b"\n")
        fingerprint.update(path.name.encode("utf-8") + b"\0" + hashlib.sha256(data).digest())
    return game / "Orbitals_nvn" / ("prepared-" + fingerprint.hexdigest()[:20])


def prepared_counts(folder):
    if not folder:
        return None
    try:
        record = json.loads((folder / "PREPARED").read_text(encoding="utf-8"))
        chain = (folder / "vk" / "CHAIN").read_text(encoding="ascii").strip()
        if (not isinstance(record, dict) or len(chain) != 16 or record.get("chain") != chain
                or (folder / "LAYOUT").read_text(encoding="ascii").strip() != "nxshader-cache 2"):
            return None
        ok, total, failed = (record[k] for k in ("validated", "discovered", "failed"))
        if (all(type(n) is int for n in (ok, total, failed)) and ok > 0 and failed >= 0
                and ok + failed == total and record.get("invalid") == 0):
            return ok, total
    except (OSError, ValueError, KeyError):
        pass
    return None


def configure_prewarm(game, tools, env):
    if not tools or not (game / "Orbitals_data" / "exefs" / "main").is_file():
        return
    identity = build_id(game / "Orbitals_data")
    seed = tools / "pipeline_seeds" / (identity + ".tsv")
    if seed.is_file():
        env.setdefault("NXRT_VK_PIPELINE_SEED", str(seed))
    if "NXRT_SHADER_CACHE" in env:
        return
    try:
        folder = shader_folder(game, tools, identity)
    except OSError as error:
        print(f"Using the default shader cache. {error}", file=sys.stderr)
        return
    counts = prepared_counts(folder)
    if counts:
        env["NXRT_SHADER_CACHE"] = str(folder)
        print(f"Using {counts[0]:,} of {counts[1]:,} pretranslated shaders.", flush=True)
    elif folder:
        print("Using the regular shader cache. Choose P before playing to prepare shaders once.")


def configure_graphics(game, env):
    translator = check_shader_layout(game, env)
    configure_prewarm(game, translator, env)
    # Same renderer and translator environment as tools/release/Play-Orbitals.ps1.
    tools = game / "toolchain"
    if not tools.is_dir():
        tools = game.parent / "toolchain"
    python = game / "python" / "python.exe"
    if not python.is_file():
        python = game.parent / "python" / "python.exe"
    env.update(SWR_GPU="nvn", NXRT_GFX="vulkan")
    env.setdefault("NXRT_VK_WB_GPU", "1")
    env.setdefault("NXRT_VK_FLIGHT", "0")
    if python.is_file():
        env["SWR_PYTHON"] = str(python)
    for var, component in (("NXSHADER_TOOLS", "vulkan-bin"), ("DOTNET_ROOT", "dotnet10")):
        folder = tools / component
        if folder.is_dir():
            env[var] = str(folder)
            env["PATH"] = str(folder) + os.pathsep + env.get("PATH", "")
    return translator


def prepare_shaders(game, env):
    tools = configure_graphics(game, env)
    if not tools or not (tools / "nxs_prepare.py").is_file():
        raise ValueError("Shader preparation requires the matching nxshader tools.")
    data = game / "Orbitals_data"
    folder = shader_folder(game, tools, build_id(data))
    if not folder:
        raise ValueError("Missing shader archives or xlate_bin. Check the game installation.")
    if prepared_counts(folder):
        print("Already prepared. The next launch will reuse this cache.")
        return 0
    if "NXRT_SHADER_CACHE" in env:
        raise ValueError("Unset NXRT_SHADER_CACHE to use automatic preparation.")
    work = game / "Orbitals_lan_cache" / "prepare"
    python = env.get("SWR_PYTHON", sys.executable)
    decoder = work / "decoder" / "ooz_kraken.dll"
    if not decoder.is_file():
        print("Building the archive decoder from pinned source. This step needs MinGW g++.", flush=True)
        result = subprocess.run([python, "-B", str(tools / "nxs_kraken.py"), "--out", str(decoder.parent)],
                                cwd=game, env=env)
        if result.returncode:
            return result.returncode
    dotnet = str(Path(env["DOTNET_ROOT"]) / "dotnet.exe") if env.get("DOTNET_ROOT") else "dotnet"
    command = [python, "-B", str(tools / "nxs_prepare.py"), "--romfs", str(data / "romfs"),
               "--cache", str(folder), "--work", str(work), "--decoder", str(decoder),
               "--dotnet", dotnet, "--workers", "4"]
    print("Preparing shaders before play. Keep this window open. Interrupted work can resume.", flush=True)
    with subprocess.Popen(command, cwd=game, env=env, stdout=subprocess.PIPE, text=True) as job:
        last = -1
        for line in job.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                print(line, end="")
                continue
            if event.get("phase") == "translate" and event.get("discovered"):
                percent = 100 * (event.get("translated", 0) + event.get("cached", 0)) // event["discovered"]
                if percent > last:
                    print(f"Translating shaders {percent}%", flush=True)
                    last = percent
            elif event.get("phase") == "error":
                print(event.get("error"), file=sys.stderr)
        code = job.wait()
    counts = prepared_counts(folder)
    if code not in (0, 2) or not counts:
        raise ValueError(f"Shader preparation did not finish (exit {code}). The original cache is intact.")
    ok, total = counts
    print(f"Prepared {ok:,} of {total:,} shaders. {total - ok:,} could not be translated.")
    return 0


class JoinProgress:
    """Distinguish the tunnel handshake from traffic on Unreal's game port."""

    def __init__(self, host):
        self.host = host
        self.sent = self.received = self.warned = False
        self.first_send = None

    def update(self, line, now):
        # These lines can arrive after both directions of game traffic have started.
        if "[vk] pipeline prewarm done:" in line:
            result = re.search(r"(\d+) of (\d+) listed made ahead .*?, (\d+) skipped", line)
            if result:
                built, listed, skipped = map(int, result.groups())
                if built + skipped <= listed:
                    return (f"Vulkan startup complete. {built:,} pipelines built ahead, "
                            f"{listed - built - skipped:,} already available, {skipped:,} skipped.")
            return "Vulkan finished warming the startup pipeline list."
        if "LAN: guest bound UDP 7777" in line and self.host:
            return "Host is listening. Start option 4 on the other PC. Stay at A Start."
        if "LAN: peer authenticated" in line:
            return "Key accepted. Waiting for game traffic. Stay at the title screen."
        if "LAN: peer disconnected" in line:
            self.sent = self.received = self.warned = False
            self.first_send = None
            return "Peer disconnected. If the game stays black, restart both copies."
        if self.sent and self.received:
            return
        if self.host and "LAN: guest bound UDP 14001" in line and not self.received:
            return ("The host switched ports before the other game joined. If the client is black, "
                    "close both with Alt+F4 and restart. Wait for A Start on BOTH screens, "
                    "then choose PLAY LOCAL on both. Skip the PLAY ONLINE menu option.")
        if "guest datagrams, latest " in line:
            ports = line.split("latest ", 1)[1].strip().split(" -> ")
            if len(ports) != 2:
                return
            src, dst = ports
            if "LAN: sent " in line and (src if self.host else dst) == "7777" and not self.sent:
                self.sent = True
                self.first_send = now
            if "LAN: received " in line and (dst if self.host else src) == "7777":
                self.received = True
            if self.sent and self.received:
                return ("Game packets exchanged. Wait until BOTH screens show A Start, "
                        "then press Space and select PLAY LOCAL on both.")
        if self.sent and not self.received and not self.warned and now - self.first_send >= 30:
            self.warned = True
            return ("No game reply for 30 seconds. Check the host is at A Start. "
                    "If it already entered a lobby, close both with Alt+F4 and restart.")


def performance_mask(records, allowed):
    """Pick one logical CPU per fast physical core on suitable hybrid x64 CPUs."""
    offset = 0
    cores = {}
    classes = set()
    while offset < len(records):
        if len(records) - offset < 8:
            return 0
        size, kind = struct.unpack_from("<II", records, offset)
        if size < 8 or size > len(records) - offset:
            return 0
        if kind == 0:
            # SYSTEM_CPU_SET_INFORMATION.CpuSet, including EfficiencyClass and AllFlags.
            if size < 32:
                return 0
            group, index, core, speed, flags = struct.unpack_from("<HBB2xBB", records, offset + 12)
            if group or index >= 64:
                return 0
            classes.add(speed)
            if allowed & (1 << index) and not (flags & 2 and not flags & 4):
                key = (speed, core)
                cores[key] = min(index, cores.get(key, index))
        offset += size
    if len(classes) < 2:
        return 0
    fastest = max(classes)
    mask = sum(1 << index for (speed, _), index in cores.items() if speed == fastest)
    return mask if mask.bit_count() >= 6 else 0


def prefer_fast_cores(pid):
    if sys.platform != "win32" or struct.calcsize("P") != 8:
        return 0
    import ctypes as c
    kernel = c.WinDLL("kernel32", use_last_error=True)
    query = getattr(kernel, "GetSystemCpuSetInformation", None)
    if query is None:
        return 0
    kernel.OpenProcess.restype = c.c_void_p
    # PROCESS_QUERY_INFORMATION | PROCESS_SET_INFORMATION on this game child only.
    child = c.c_void_p(kernel.OpenProcess(0x0600, False, pid))
    if not child:
        return 0
    try:
        count = c.c_uint32()
        query(None, 0, c.byref(count), child, 0)
        if not 32 <= count.value <= 1024 * 1024:
            return 0
        data = c.create_string_buffer(count.value)
        if not query(data, len(data), c.byref(count), child, 0):
            return 0
        allowed, system = c.c_size_t(), c.c_size_t()
        if not kernel.GetProcessAffinityMask(child, c.byref(allowed), c.byref(system)):
            return 0
        mask = performance_mask(data.raw[:count.value], allowed.value)
        if mask and kernel.SetProcessAffinityMask(child, c.c_size_t(mask)):
            return mask.bit_count()
        return 0
    finally:
        kernel.CloseHandle(child)


def prefer_interactive_timing(pid):
    """Opt only this child out of Windows execution-speed and timer throttling."""
    if sys.platform != "win32":
        return False
    import ctypes as c
    kernel = c.WinDLL("kernel32", use_last_error=True)
    request = getattr(kernel, "SetProcessInformation", None)
    if request is None:
        return False
    kernel.OpenProcess.restype = c.c_void_p
    child = c.c_void_p(kernel.OpenProcess(0x0200, False, pid))  # PROCESS_SET_INFORMATION
    if not child:
        return False
    try:
        # PROCESS_POWER_THROTTLING_STATE v1. Older Windows builds lack the timer flag.
        for mask in (0x1 | 0x4, 0x1):
            state = (c.c_uint32 * 3)(1, mask, 0)
            if request(child, 4, c.byref(state), c.sizeof(state)):  # ProcessPowerThrottling
                return True
        return False
    finally:
        kernel.CloseHandle(child)


def apply_frame_profile(env, frames):
    """Set per-launch overrides only for gameplay. Leave custom overrides intact."""
    if frames == "game":
        return
    if frames not in ("60", "fast", "smooth"):
        raise ValueError("Unknown frame profile")
    env.setdefault("SWR_PRESENT_INTERVAL", "1")
    env.setdefault("SWR_ASYNC_SUBMIT", "1")
    if frames in ("fast", "smooth"):
        env.setdefault("SWR_SYNC_TARGET_FENCE", "1")
        env.setdefault("NXRT_VK_COMPLETION_WAKE", "1")
        # Keep the emulated display clock. Avoid a second wait before presenting
        # at its native rate. Never remove pacing from a custom two-vblank setup.
        if env["SWR_PRESENT_INTERVAL"] == "1" and env["SWR_ASYNC_SUBMIT"] == "1":
            env.setdefault("SWR_PACE", "0")
            env.setdefault("NXRT_VK_PRESENT", "mailbox")
    if frames == "smooth":
        env.setdefault("NXRT_VK_STAGGER_COOLING", "1")
    if env["SWR_PRESENT_INTERVAL"] != "1" or env["SWR_ASYNC_SUBMIT"] != "1":
        print("Custom environment settings override the native 60 FPS profile.", flush=True)
    else:
        print("Native 60 FPS target, experimental. Actual FPS depends on the scene and CPU.",
              flush=True)


def select_runtime(command, exe, frames, display="game"):
    if display not in DISPLAY_MODES:
        raise ValueError("Unsupported display mode")
    if display != "game" and frames != "smooth":
        raise ValueError("Select the Smooth profile for a 16:10 display override.")
    if frames != "smooth":
        return command
    # The private add-on lives alongside the user's GCC installation. A
    # source build can instead have the updated renderer in Orbitals.exe.
    companion = exe.with_name("Orbitals-Smooth.exe")
    runtime = companion if exe.name == "Orbitals.exe" and companion.is_file() else exe
    markers = runtime.read_bytes()
    if b"NXRT_VK_STAGGER_COOLING" not in markers:
        raise ValueError("Smooth needs the updated Vulkan runtime. Choose Fast or install the full add-on.")
    result = [str(runtime), *command[1:]]
    if display != "game":
        if display.encode("ascii") not in markers:
            raise ValueError("Install the 16:10 runtime or choose Game settings.")
        # UE reads r.SetRes on the TV path. Leave both INI files untouched.
        result.extend(["--docked=1", "--display_resolution=" + display])
    return result


@contextmanager
def start_game(command, exe, env, frames):
    command = select_runtime(command, exe, frames, env.get("SWR_ORBITALS_DISPLAY", "game"))
    if env.get("SWR_AUDIO_MUTE", "").startswith("1") or env.get("SWR_AUDIO_VOLUME") == "0":
        print("Game audio is muted by the launch environment.", flush=True)
    apply_frame_profile(env, frames)
    with subprocess.Popen(command, cwd=exe.parent, env=env) as proc:
        if frames in ("fast", "smooth"):
            try:
                count = prefer_fast_cores(proc.pid)
            except OSError:
                count = 0
            print(f"Game scheduled on {count} performance cores." if count
                  else "Using Windows CPU scheduling.", flush=True)
        if frames == "smooth":
            try:
                timing = prefer_interactive_timing(proc.pid)
            except OSError:
                timing = False
            print("Requested interactive timing for this game process." if timing
                  else "Using the Windows default for game timing.", flush=True)
        yield proc


def run_game(command, exe, env, host, frames="game"):
    log = exe.with_suffix(".log")
    # The runtime truncates this file on startup. Keep one log for troubleshooting
    # and prevent a previous session from triggering the current status messages.
    if log.is_file():
        try:
            log.replace(exe.with_suffix(".previous.log"))
        except PermissionError as error:
            raise ValueError(f"Cannot save the last log. Close any running copy of {exe.name} "
                             f"and check access to {log}.") from error
    progress = JoinProgress(host)
    offset = 0
    partial = b""
    print("Wait for A Start on BOTH screens. Loading can take over 90 seconds.\n"
          "Press Space, then choose PLAY LOCAL on both PCs. Skip the PLAY ONLINE menu option.\n"
          "The lobby should say PLAY ONLINE automatically.",
          flush=True)
    with start_game(command, exe, env, frames) as proc:
        while True:
            # Poll first so the last read includes everything flushed at exit.
            code = proc.poll()
            try:
                with log.open("rb") as stream:
                    stream.seek(offset)
                    data = stream.read(1024 * 1024)
                    offset = stream.tell()
            except OSError:
                data = b""
            *lines, partial = (partial + data).split(b"\n")
            now = time.monotonic()
            for line in lines:
                if b"LAN:" in line or b"[vk] pipeline prewarm done:" in line:
                    message = progress.update(line.decode(errors="replace"), now)
                    if message:
                        print(message, flush=True)
            warning = progress.update("", now)
            if warning:
                print(warning, flush=True)
            if len(data) == 1024 * 1024:
                continue
            if code is not None:
                return code
            time.sleep(0.5)


def launch(args):
    exe = args.exe.resolve(strict=True)
    cache = exe.parent / "Orbitals_lan_cache"
    cache.mkdir(exist_ok=True)
    env = dict(os.environ, TEMP=str(cache), TMP=str(cache), TMPDIR=str(cache),
               DOTNET_CLI_HOME=str(cache), PYTHONDONTWRITEBYTECODE="1")
    if args.role == "prepare":
        return prepare_shaders(exe.parent, env)
    env["SWR_ORBITALS_DISPLAY"] = getattr(args, "display", "game")
    if args.role == "offline":
        for name in list(env):
            if name.startswith("SWR_LAN_"):
                del env[name]
        configure_graphics(exe.parent, env)
        with start_game([str(exe), "--renderer=vulkan"], exe, env, args.frames) as proc:
            return proc.wait()
    local, peer = addresses(args.peer, args.bind, args.port)
    data = exe.with_name(exe.stem + "_data")
    identity = build_id(data)
    check_build(identity, args.role, args.check)
    if b"--check-lan" not in exe.read_bytes():
        raise ValueError("This runtime lacks the LAN extension. Rebuild it from the fork first.")
    if not exe.with_name(exe.stem + "_code.dll").is_file():
        raise ValueError("Recompile your copy of the game first. The game code DLL is missing.")
    if os.environ.get("SWR_ROMFS_EXTRA_OVERLAY"):
        raise ValueError("This session already has an extra overlay. Run from a clean terminal.")
    key = os.environ.get("SWR_LAN_KEY") or getpass.getpass("Shared 32-hex-digit key (hidden): ").strip()
    if len(key) != 32 or len(bytes.fromhex(key)) != 16 or not any(bytes.fromhex(key)):
        raise ValueError("Use the same nonzero 32-hex-digit session key on both PCs.")
    env.update(SWR_LAN_ROLE=args.role, SWR_LAN_BIND=local, SWR_LAN_PEER=peer,
               SWR_LAN_PORT=str(args.port), SWR_LAN_KEY=key)
    env.setdefault("SWR_HOST_THREAD_STACK_MB", "256")
    print(f"Orbitals {identity} | {args.role} | {local} <-> {peer} | UDP {args.port}", flush=True)
    with tempfile.TemporaryDirectory(prefix="session-", dir=cache) as folder:
        command = [str(exe)]
        if args.check:
            command.append("--check-lan")
            print("Run the opposite role on your other PC within 30 seconds.", flush=True)
        else:
            command.append("--renderer=vulkan")
            configure_graphics(exe.parent, env)
            make_overlay(Path(folder), data, args.role == "host", local, peer)
            env["SWR_ROMFS_EXTRA_OVERLAY"] = folder
            return run_game(command, exe, env, args.role == "host", args.frames)
        code = subprocess.run(command, cwd=exe.parent, env=env, check=False).returncode
        print("SDK round trip passed. Gameplay was not run." if code == 0
              else f"SDK check failed ({code}). Inspect the runtime log on both PCs.")
        return code


def menu(frames="game", display="game"):
    identity = build_id(GAME.with_name("Orbitals_data"))
    edition = "Friend's Pass" if identity == PASS_BUILD else "Full" if identity == FULL_BUILD else "Unknown"
    print(f"\nOrbitals 1.0.5  |  {edition}  |  Experimental LAN\nSwitchRecomp by MZ Labs\n")
    print("1   Play offline\n2   Test connection as host\n3   Test connection as client")
    print("4   Join a game (experimental)")
    if identity == FULL_BUILD:
        print("5   Host a game (experimental)")
    else:
        print("    Hosting a game requires the full edition.")
    print("P   Prepare shaders once before playing\nK   Generate a fresh shared key\nQ   Exit")
    print(f"F   Change frame profile  |  {FRAME_PROFILES[frames]}")
    print(f"R   Change resolution     |  {DISPLAY_MODES[display]}  (16:10 uses Smooth)")
    while True:
        choice = input("\nChoose an option: ").strip().lower()
        if choice == "q":
            return 0
        if choice == "f":
            profiles = tuple(FRAME_PROFILES)
            frames = profiles[(profiles.index(frames) + 1) % len(profiles)]
            display = "game"
            print(f"For this launch only  |  {FRAME_PROFILES[frames]}  |  {DISPLAY_MODES[display]}")
            continue
        if choice == "r":
            modes = tuple(DISPLAY_MODES)
            display = modes[(modes.index(display) + 1) % len(modes)]
            if display != "game":
                frames = "smooth"
            print(f"For this launch only  |  {FRAME_PROFILES[frames]}  |  {DISPLAY_MODES[display]}")
            continue
        if choice == "k":
            print("Share this privately with the other player for this session only.")
            print(secrets.token_hex(16))
            continue
        if choice == "1":
            return launch(argparse.Namespace(role="offline", exe=GAME, frames=frames, display=display))
        if choice == "p":
            if launch(argparse.Namespace(role="prepare", exe=GAME)):
                return 1
            continue
        if choice in ("2", "3", "4") or (choice == "5" and identity == FULL_BUILD):
            role = "host" if choice in ("2", "5") else "join"
            peer = input("Other PC's LAN, Radmin or Tailscale IPv4 address: ").strip()
            return launch(argparse.Namespace(role=role, peer=peer, exe=GAME, bind=None,
                                             check=choice in ("2", "3"), port=47015, frames=frames, display=display))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="role", required=True)
    frame_args = argparse.ArgumentParser(add_help=False)
    frame_args.add_argument("--frames", choices=tuple(FRAME_PROFILES), default="game",
                            help="optional per-process frame profile for gameplay only")
    frame_args.add_argument("--display", choices=tuple(DISPLAY_MODES), default="game",
                            help="16:10 TV resolution override for the Smooth runtime")
    sub.add_parser("menu", help="interactive Windows launcher", parents=[frame_args])
    offline = sub.add_parser("offline", help="start without LAN", parents=[frame_args])
    offline.add_argument("--exe", type=Path, default=GAME)
    sub.add_parser("prepare", help="prepare shaders before launch").add_argument("--exe", type=Path, default=GAME)
    sub.add_parser("key", help="generate a fresh shared key locally")
    for role in ("host", "join"):
        p = sub.add_parser(role, parents=[frame_args])
        p.add_argument("peer", help="the other computer's LAN or VPN IPv4 address")
        p.add_argument("--bind", help="local IPv4 address (default uses the route to peer)")
        p.add_argument("--port", type=int, default=47015)
        p.add_argument("--exe", type=Path, default=GAME)
        p.add_argument("--check", action="store_true", help="test the SDK link without entering the game")
    args = parser.parse_args()
    if args.role == "key":
        print(secrets.token_hex(16))
        return 0
    try:
        if args.role == "menu":
            return menu(args.frames, args.display)
        return launch(args)
    except (OSError, ValueError, EOFError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
