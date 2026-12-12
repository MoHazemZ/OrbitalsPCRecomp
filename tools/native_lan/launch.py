# Python 3.10+ | Orbitals.exe | SwitchRecomp Win64 | UE5, minor version unverified
"""Start one experimental Orbitals LAN instance or run its SDK link check."""
import argparse
import getpass
import ipaddress
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile

RANGES = tuple(map(ipaddress.ip_network, (
    "127.0.0.0/8", "100.64.0.0/10", "26.0.0.0/8",
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
GAME = Path(__file__).resolve().parents[2] / "games" / "Orbitals" / "Orbitals.exe"
FULL_BUILD = "d6efcc0a51c1c792e1a83d986077ce97"
PASS_BUILD = "84dc546cd0896d09582f02293c4edbce"
ENGINE = Path("Orbitals/Saved/Config/Switch2/Engine.ini")
FRONTEND = "/Game/Orbitals/Maps/MainMenu/P_FrontEnd"
DRIVER = "/Script/OnlineSubsystemUtils.IpNetDriver"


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
            return
    print("Live shader translator not found. Only previously cached shaders can draw.",
          file=sys.stderr)


def configure_graphics(game, env):
    check_shader_layout(game, env)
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


def launch(args):
    exe = args.exe.resolve(strict=True)
    cache = exe.parent / "Orbitals_lan_cache"
    cache.mkdir(exist_ok=True)
    env = dict(os.environ, TEMP=str(cache), TMP=str(cache), TMPDIR=str(cache),
               DOTNET_CLI_HOME=str(cache), PYTHONDONTWRITEBYTECODE="1")
    if args.role == "offline":
        for name in list(env):
            if name.startswith("SWR_LAN_"):
                del env[name]
        configure_graphics(exe.parent, env)
        return subprocess.run([str(exe), "--renderer=vulkan"], cwd=exe.parent, env=env,
                              check=False).returncode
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
            print("Experimental IP driver. Verify game state on both screens.", flush=True)
            if args.role == "join":
                print("A missing or incompatible host can leave a black loading screen. "
                      "Close the game with Alt+F4 to retry.", flush=True)
        code = subprocess.run(command, cwd=exe.parent, env=env, check=False).returncode
        if args.check:
            print("SDK round trip passed. Gameplay was not run." if code == 0
                  else f"SDK check failed ({code}). Inspect the runtime log on both PCs.")
        return code


def menu():
    identity = build_id(GAME.with_name("Orbitals_data"))
    edition = "Friend's Pass" if identity == PASS_BUILD else "Full" if identity == FULL_BUILD else "Unknown"
    print(f"\nOrbitals 1.0.5  |  {edition}  |  Experimental LAN\nSwitchRecomp by MZ Labs\n")
    print("1   Play offline\n2   Test connection as host\n3   Test connection as client")
    print("4   Join a game (experimental)")
    if identity == FULL_BUILD:
        print("5   Host a game (experimental)")
    else:
        print("    Hosting a game requires the full edition.")
    print("K   Generate a fresh shared key\nQ   Exit")
    while True:
        choice = input("\nChoose an option: ").strip().lower()
        if choice == "q":
            return 0
        if choice == "k":
            print("Share this privately with the other player for this session only.")
            print(secrets.token_hex(16))
            continue
        if choice == "1":
            return launch(argparse.Namespace(role="offline", exe=GAME))
        if choice in ("2", "3", "4") or (choice == "5" and identity == FULL_BUILD):
            role = "host" if choice in ("2", "5") else "join"
            peer = input("Other PC's LAN, Radmin or Tailscale IPv4 address: ").strip()
            return launch(argparse.Namespace(role=role, peer=peer, exe=GAME, bind=None,
                                             check=choice in ("2", "3"), port=47015))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="role", required=True)
    sub.add_parser("menu", help="interactive Windows launcher")
    sub.add_parser("offline", help="start without LAN").add_argument("--exe", type=Path, default=GAME)
    sub.add_parser("key", help="generate a fresh shared key locally")
    for role in ("host", "join"):
        p = sub.add_parser(role)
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
            return menu()
        return launch(args)
    except (OSError, ValueError, EOFError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
