# Liftoff — Orbitals PC Recomp

**Experimental Windows fork** · [Native LAN setup and verification](docs/NATIVE_LAN.md)

This branch adds an opt-in path for Unreal UDP traffic between two PCs. Two full-game instances on one PC showed movement in both directions. A later session on a desktop and laptop reached the opening level over a home LAN. Both screens show both characters. Shared interactions, progression and VPN play still need testing. See the [two-PC report](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/67) for the tested revision.

**Performance experiment** — This branch also incorporates CPU and Vulkan changes from the upstream 0.1.7.6-rc1 test build. Rebuild both the runtime and game code. Select **P** in the LAN launcher to prepare shaders before you play. Offline startup keeps networking disabled.

**Joining a LAN game** — Leave the host at **A Start** until both PCs show that prompt. Then choose **Play Local** on both. The lobby should say **Play Online** automatically. Picking **Play Online** in the main menu before the client has joined can leave the client on a black screen.

**Liftoff is a native PC port of *Orbitals* for Windows and Linux / Steam Deck, made by static recompilation.**
Co-op space adventure, split screen, controllers, the game's own rendering — running natively on Vulkan, built on your PC from your own copy.

**[v0.1.7.5 hotfix](https://github.com/Dimi-Sama/OrbitalsPCRecomp/releases/tag/v0.1.7.5)** · [Getting started](#getting-started) · [Release notes](docs/RELEASE_NOTES_v0.1.7.md) · [RecompLauncher and Quiver](#recomplauncher-and-quiver) · [Public releases](https://github.com/Dimi-Sama/OrbitalsPCRecomp/releases)

[![Get it on RecompLauncher](https://recomplauncher.com/assets/press/launcher/badge-dark.svg)](https://recomplauncher.com/game/orbitalspcrecomp)
[![Verified developer on RecompStore](https://recompstore.com/assets/press/verified-dark.svg)](https://recompstore.com/dev/dimi-sama)

[![Windows setup](https://img.shields.io/badge/Windows-Setup-0078D4?style=for-the-badge)](#windows)
[![Linux setup](https://img.shields.io/badge/Linux-Setup-1A9FFF?style=for-the-badge&logo=linux&logoColor=white)](#linux)

Built on [SwitchRecomp by MZ Labs](docs/SWITCH2RECOMP.md).

**Hotfix v0.1.7.5.** The game no longer closes itself after its window stays minimized for a few minutes (#64). Esc no longer closes the game. Quick Update is enough from v0.1.7. [Changelog](CHANGELOG.md#v0175)

**Hotfix v0.1.7.4.** Fixes for AMD graphics cards on Windows (light lines and speckles, #49 and #57), ultrawide movies with squeezed
subtitles (#8) and audio that stays seconds behind after the output device stalls (#36). Quick Update is enough from v0.1.7. [Changelog](CHANGELOG.md#v0174)

**Hotfix v0.1.7.3.** The water gun no longer drops the frame rate, a Windows installation is no longer left locked after Liftoff ran as
administrator, and "optimize for this processor" works with Clang. Quick Update is enough from v0.1.7. [Changelog](CHANGELOG.md#v0173)

**Hotfix v0.1.7.2.** Complete standalone NUP packages are accepted, a locked staged installation is waited for up to about 10 s before
Windows setup gives up, and game update 1.0.5 ships its Vulkan pipeline seed so a fresh install builds its known pipelines while the game
boots. [Changelog](CHANGELOG.md#v0172)

**Linux hotfix v0.1.7.1.** Easy Setup and Liftoff install .NET 10 and SPIRV-Tools locally without `sudo`. If GCC is unavailable,
setup downloads Zig. The Linux archive and AppImage support Quick Update from v0.1.7 with compatible game code, saves and shader caches.
[Download the Linux hotfix](https://github.com/Dimi-Sama/OrbitalsPCRecomp/releases/tag/v0.1.7.1).

**Windows hotfix v0.1.7.1.** Setup checks write access, renames and junction support before recompiling. If finalization fails,
retry with the same source, destination and compiler to reuse the compiled game. [Changelog](CHANGELOG.md#v0171)

> [!IMPORTANT]
> **v0.1.7 requires game update 1.0.5.** To keep playing the base game 1.0.0, use v0.1.6.
>
> **Upgrading from v0.1.6 or earlier requires one recompilation.** In the new kit, open **Game Files**, select your existing installation
> if prompted, and choose **Check installed code**. Liftoff keeps your saves, profiles and compatible shader translations. A compatible
> module from a v0.1.7 test build can qualify for **Quick update**. A full rebuild usually takes 20–60 minutes, or up to 90 minutes on Steam Deck.

![Two players in split screen outside the ship, the rainbow curtain behind the bay](docs/images/game-space-coop.jpg)

> This project is independent. It is not affiliated with, endorsed or sponsored by Nintendo or by the developers or publishers of
> *Orbitals*. It contains **no game files, no game code, no keys and no firmware**, and downloads none. You need your own legally
> obtained copy of the game; everything specific to it is generated on your PC from your copy. "Nintendo Switch 2" and "Orbitals" are
> trademarks of their respective owners, used here only to say what this software is compatible with. The screenshots below show the
> game running with this project; the game's art belongs to its owners.

## What's new in 0.1.7

- **The Deep Matter Caves door opens.** The laser now draws the cut trail around the door. The fix was checked on the reported checkpoint.
  [Issue #31](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/31)
- **Faster out of the box.** The Vulkan validation layer, which v0.1.6 shipped enabled, is off by default (it used about three quarters of the
  translation thread's time in a heavy scene). Setup also finds about 66,000 game functions the analysis misses, from your own executable.
  [Issue #45](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/45)
- **Floating-point accuracy.** Fused multiply-add rounds once as on the console, and the helpers follow the console's flush-to-zero and NaN rules.
- **Display settings while playing.** F10 lists window, TV and 3D resolutions on Windows and Linux. **Keep** and **Revert** are shown during display
  previews. The menu works in Steam Deck Desktop Mode. Gameplay supports a 70–150% field of view and a wider view at 21:9 and 32:9.
- **Live upscaling.** Switch between Standard, Sharp and FSR 1 in F10 on Windows and Linux. FSR 1 applies when the window enlarges the game's picture.
- **Choose GCC or Clang before setup.** GCC is the default. Clang also works on Steam Deck with the prebuilt runtime. **Optimize compiled game**
  in Liftoff's Tools can rebuild using code paths recorded on your PC and target x86-64-v3 where supported.
- **Controllers.** A silent device gives up its player slot. With the Xbox layout, A confirms and B goes back. With PlayStation, Cross confirms and Circle goes back.
  [Issue #34](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/34)
- **RecompLauncher and Quiver.** Choose Nintendo, Xbox or PlayStation controls for a session. RecompLauncher can reuse compatible game code during setup.
  [External launcher setup](#recomplauncher-and-quiver)
- **Installation and saves.** Liftoff previews NUP contents, accepts metadata between the contents table and the file data, and shows the real save date.
  [Release notes and credits](docs/RELEASE_NOTES_v0.1.7.md)

Temporal FSR, DLSS and frame generation are planned for a future version.

## What was new in 0.1.6

- **Quick updates.** Liftoff checks the installed module before updating and shows **Quick update** or **Recompilation required**.
  Compatible updates keep `Orbitals_code.dll` or `Orbitals_code.so` in place. When a new module is needed, GCC can reuse matching
  object files from the build cache. **Restore previous version** brings back the previous runtime and module after an update.
  [Updating an installation](launcher/README.md#updating-an-installation)
- **Liftoff launcher.** Navigate with a controller, change settings that save automatically, stop supported background tasks, and
  add Liftoff to Steam. The refreshed interface scales on high-DPI displays.
- **Install from your `.nup`.** Liftoff and RecompLauncher Easy Setup accept NUP v1 archives that contain the base game with the 1.0.5
  update (from v0.1.7 the only supported version), including archives with DLC. Setup extracts the base game's ExeFS and RomFS. You can also install from an extracted folder.
  [External launcher setup](#recomplauncher-and-quiver)
- **Portable and moved installations.** Create `portable.txt` next to Liftoff or its AppImage to store profiles, saves and the shader
  cache in `portable-data/`. When a move breaks the links to your extracted game, Liftoff can reconnect the original files and keep a
  compatible module. [Launcher guide](launcher/README.md#install-and-play)
- **Windows setup.** The installer verifies the downloaded Python package and extracts it with .NET's ZIP support. Build-tool downloads
  with pinned checksums can retry with Windows curl if Python rejects the TLS certificate.
- **Windows launches from deep folders.** The runtime can open long RomFS paths in the session folders created when launching through
  RecompLauncher and Quiver. Both Windows launchers reached the title screen with the fix, with Quiver launching through Liftoff.
- **TV resolution and ultrawide.** The default output is 1080p. TV mode offers up to 2160p at 16:9, experimental 2560×1080 and 3440×1440
  at 21:9, and experimental 3840×1080 and 5120×1440 at 32:9. Use **Settings → Graphics → Display → TV aspect ratio** to select a group.
  Some menus and videos retain their original framing. Internal 3D resolution has its own setting.
  [Graphics settings](GRAPHICS_SETTINGS.md) · [Issue #8](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/8)
- **Controller layouts and gyro.** Xbox and PlayStation layouts show their own prompts. Bottom-button accept requires the generated
  configuration overlay to load from directory-backed RomFS. Nintendo controls remain the default. Windows supports opt-in gyro aiming
  per player with a motion-capable SDL3 controller. [PlayStation screenshot](#playstation-button-prompts) · [Button layouts](docs/BUTTON_LAYOUT.md) · [Gyro guide](docs/gyro.md)
- **Vulkan rendering and diagnostics.** The runtime includes fixes for NVIDIA cockpit flashes and hull outlines, expanded shader
  precision handling, and targeted buffer robustness on RADV GFX10. It keeps GPU write-back snapshots alive until completion and offers
  device-local snapshots on qualifying NVIDIA cards on Windows. Linux uses host snapshots by default. Reports include the driver,
  Mesa version when available, subgroup sizes and renderer options. [Vulkan write-backs](docs/vulkan-writeback.md) · [NVN replay comparison](TEST-ISSUE11.md)
- **RDNA1 support.** On RADV NAVI10 and NAVI14, the runtime requests 32-lane subgroups for fragment shaders and the three particle-sort compute
  passes. **Settings → General → Diagnostics** offers a **GPU write-back comparison** switch (`wb_gpu`) that applies on the next launch.

## Issue status

| Issue | GitHub status | In v0.1.7 |
|---|---|---|
| [#4 · Startup logo colours](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/4) | Closed | The required game update 1.0.5 supplies the corrected startup movie. |
| [#8 · Ultrawide support](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/8) | Closed | Native 21:9 and 32:9 gameplay with a Hor+ camera, centred menus and live F10 display settings. |
| [#22 · Shader decoder download](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/22) | Closed | Shader preparation retries interrupted downloads and caches the verified decoder source. |
| [#23 · Optional FPS counter](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/23) | Closed | F10 toggles the counter and changes its corner on Windows and Linux. |
| [#24 · NUP and extracted-folder differences](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/24) | Closed | Closure cites fixes for startup colours, the tether and PlayStation prompts. A same-profile comparison of shader counts is still pending. |
| [#28 · NUP metadata](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/28) | Closed | Setup accepts metadata between the table of contents and the file data. |
| [#31 · Deep Matter Caves door](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/31) | Closed | The door opens on the reporter's checkpoint. |
| [#32 · Missing grappling hook tether](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/32) | Closed | Reported fixed at closure. The original scene still needs a matched retest. |
| [#34 · Controllers do nothing](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/34) | Closed | The reporter confirmed detection with six controllers. The final build also fixes Xbox and PlayStation menu buttons. |
| [#45 · Validation layer on by default](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/45) | Closed | Vulkan validation is off by default on Windows and Linux. |
| [#11 · Low frame rate](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/11) | Open | Follow-up reports on AMD and NVIDIA performance go here. |
| [#35 · Co-op freeze on RX 9070 XT](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/35) | Open | New diagnostics record where the GPU stops. The affected scene still needs a retest. |
| [#36 · Audio gaps and distortion](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/36) | Open | Audio output can reopen a stalled device, and v0.1.7.4 works off the delay it left. Gaps and distortion are still under investigation. |
| [#47 · Reactor cassette glitches](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/47) | Open | The shader now preserves the bits written to the integer target. The reported mission still needs a retest. |
| [#48 · Steam Deck launch report](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/48) | Open | Awaiting a retest on v0.1.7 with game update 1.0.5. |

The campaign opening reached playable co-op on an RTX 5070 Laptop and on Steam Deck. The successful Deck session used VSync off.
The Debian launcher and native runtime checks used synthetic game data. [Known issues from earlier builds](KNOWN_ISSUES.md)

## Community credits

- **Vinicius Stanula (`ViniciusStanula`)** contributed the launcher refresh, controller navigation, high-DPI support and settings improvements.
  [PR #3](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/3)
- **Leonardo Zerpa (`leonardozerpa2497`)** contributed the TV resolution hook and launcher setting that underpin native ultrawide, the
  gyro implementation, Vulkan write-back lifetime fixes and device-local snapshots, and the controller layout and menu button support.
  [PR #5](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/5) · [PR #6](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/6) ·
  [PR #12](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/12) · [PR #16](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/16) ·
  [PR #17](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/17)
- **Xarishark** contributed the RecompLauncher setup and play integration. [PR #10](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/10)
- **KingsmanZer0** diagnosed the NVIDIA cockpit flashes and hull outlines, shared the shader patch and tested it on RTX 4090. The shader
  precision work for AMD builds on that patch. KingsmanZer0 also reported the startup logo colours. **`youdeend3`** reported the ship
  rendering glitches, **`rodrigeoBR`** confirmed the original patch on RTX 4060, and **`gabriel26101995-art`** reported the remaining glitch on RTX 4080.
  **`slimx`** pointed to **`pete842`**'s shared-memory work in Lichii.
  [Lichii PR #2082](https://github.com/zortos293/Lichii/pull/2082) · [Issue #4](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/4)
- **`justifun`** reported the Python setup failure. **`asdad3mgg-boop`** requested ultrawide and explained how recurring rebuilds made
  updates impractical. **Trasterin** reported the broken links after moving an installation and proposed portable data.
  [Update feedback](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/8#issuecomment-7210859167)
- **`lustrousdragon`** offered to test 32:9 at 5120×1440 and suggested 3840×1080 as a lower-resolution option.
  [Issue #8 · Testing offer](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/8#issuecomment-7214740602) ·
  [Issue #8 · 3840×1080 suggestion](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/8#issuecomment-7215991143)
- **`xTuniKx`** tested every RDNA1 build and validated the fix on an RX 5700 XT. They shared the crash and validation logs.
  **Grazorus** provided diagnostics for the low-frame-rate report, and **`mayacaalahussle-cmd`** reported the RX 9070 XT contours and missing prompts.
  [Issue #11](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/11)

- **`pherrymason`** fixed the installation folder picker, added the NUP preview and the launcher checks, kept command pool memory at reset on AMD's
  Windows driver and fixed the save dates, and **`mario841859784`** fixed the NUP metadata offsets.
  [PR #25](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/25) · [PR #26](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/26) · [PR #27](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/27) ·
  [PR #30](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/30) · [PR #37](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/37) · [PR #46](https://github.com/Dimi-Sama/OrbitalsPCRecomp/pull/46)
- **`KingsmanZer0`** added the in-game FPS counter with a corner choice and made it visible in borderless fullscreen.
  [Issue #23](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/23)
- **`overling`** found and measured the validation layer that v0.1.6 shipped enabled. **`Gertjan777`** reported the Deep Matter Caves door with a
  checkpoint and a detailed reproduction. **`ViniciusStanula`** gathered diagnostics for the RX 9070 XT freeze.
  [Issue #45](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/45) · [Issue #31](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/31) · [Issue #35](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/35)
- **`Gustavoxmv`**, **`ShayneVi`**, **`Kendoismebutmaybenot`**, **`gsorrelm`**, **`slimx`**, **`rodrigeoBR`**, **`xxpenetratorxx12-source55`** and **`nyle1910`** reported problems
  with the reactor cassette mission, controllers, performance, the grappling hook, shader preparation, NUP installations and audio. The full list is in the
  [v0.1.7 release notes](docs/RELEASE_NOTES_v0.1.7.md#credits).

[Release notes for v0.1.7](docs/RELEASE_NOTES_v0.1.7.md) · [v0.1.6](docs/RELEASE_NOTES_v0.1.6.md) · [v0.1.5](docs/RELEASE_NOTES_v0.1.5.md).

## Screenshots

| | |
|---|---|
| ![The main menu with the crew](docs/images/game-main-menu.jpg) | ![The burning ship seen from the cockpit after the opening film](docs/images/game-burning-ship.jpg) |
| Main menu | The burning ship, right after the opening film: fire, smoke and the curtain |
| ![Split-screen co-op in the colony corridor](docs/images/game-corridor-coop.jpg) | ![Thrusters in front of the rainbow curtain](docs/images/game-space-curtain.jpg) |
| Local co-op in the colony | Space: thruster trails and the rainbow curtain |

<p align="center"><img src="docs/images/game-character-select-deck.jpg" width="49%" alt="Character select on the Steam Deck"><br>Character select, on the Steam Deck</p>

All captured on an RTX 5070 Laptop at 1080p, except the character select (Steam Deck OLED).

### PlayStation button prompts

![Both players see a PlayStation Triangle prompt in split-screen co-op](docs/images/game-playstation-prompts.png)

## The launcher

<table>
<tr>
<td width="50%"><img src="docs/images/launcher-title.png" alt="The launcher's title screen: PLAY, SETTINGS, SAVES, GAME FILES, TOOLS, QUIT"></td>
<td width="50%"><img src="docs/images/launcher-settings.png" alt="The launcher's settings, graphics tab"></td>
</tr>
<tr>
<td>The title screen shows the next step for your installation. Navigate with a mouse, keyboard or controller.</td>
<td>Settings: graphics, controls and the launcher, each change explained.</td>
</tr>
<tr>
<td><img src="docs/images/demo-recompile.png" alt="The recompile demo: an ARM64 to C listing and a vector wireframe"></td>
<td><img src="docs/images/demo-shaders.png" alt="The shader demo: a plasma under a ball of dots"></td>
</tr>
<tr>
<td><b>Recompiling the game</b> (20–60 minutes for a full build): an ARM64-to-C listing scrolls beside a vector wireframe, with the real
progress of the compile.</td>
<td><b>Preparing the shaders</b> (about 15 minutes, once): a plasma under a ball of lit dots, with the real count of shaders.</td>
</tr>
</table>

The demos are drawn by the launcher itself, in the spirit of the 90s demoscene — copper bars, sine scrollers and all.

## Getting started

From v0.1.7 the supported game version is **update 1.0.5**: a NUP v1 archive with the base game and the 1.0.5 update, or a folder with
`exefs/` and `romfs/` with the update applied. The base game 1.0.0 alone is refused at setup; to keep playing 1.0.0, stay on v0.1.6. Saves
belong to the Liftoff profile, so installing 1.0.5 keeps them. You also need 16 GB of RAM, a Vulkan 1.3 GPU,
and an internet connection for the initial tool downloads. Allow about 5 GB for the build, plus room for the extracted game when
installing from a `.nup`. Liftoff lets you choose the installation folder. [Launcher guide](launcher/README.md#install-and-play)

To update an installation you already have, open the new kit and follow [Updating an installation](launcher/README.md#updating-an-installation).

### Windows

1. Extract the Windows x64 ZIP for your version into an empty folder. [Public releases](https://github.com/Dimi-Sama/OrbitalsPCRecomp/releases)
2. Double-click **`Orbitals-Launcher.bat`** (it needs Python 3.12+ with Tk and offers to install it with winget if it is missing).
3. Open **SET UP ORBITALS** and choose your `.nup` containing the base game and its 1.0.5 update, or your updated `exefs/` and `romfs/` folder.
   Choose **GCC** or **Clang** under **Game-code compiler**, then select **INSTALL**. Liftoff verifies the build tools and compiles your copy locally.
4. **Prepare now** on the card about the shaders (recommended), then **PLAY**. Plug in a second controller for co-op.

To install from an extracted game folder without the launcher, run these commands from the kit directory.

```powershell
powershell -ExecutionPolicy Bypass -File tools\release\setup-windows.ps1 -GameData D:\path\to\your\Orbitals -Jobs 4
powershell -ExecutionPolicy Bypass -File games\Orbitals\Play-Orbitals.ps1
```

### Linux

Extract the Linux x64 archive for your version and open **`Orbitals-Launcher.sh`**. If your release includes an AppImage, make that
file executable and open it. The AppImage copies the kit to `~/.local/share/OrbitalsPCRecomp/` on its first start.

Setup downloads verified local copies of **SPIRV-Tools** and the **.NET 10 runtime**. It uses Zig's Clang automatically
when GCC is unavailable. Downloads are reused across launcher updates. [Linux build guide](BUILDING.md#on-linux)

### Steam Deck

Open the Linux kit in Desktop Mode. Setup uses the included runtime and downloads Zig when needed to compile your copy. You can also reuse
a compatible module. The **Performance** preset uses 720p internal 3D, and **3D resolution** can be changed in F10. Demanding co-op scenes can run below 30 FPS.
[Steam Deck build guide](BUILDING.md#linux--steam-deck)

## RecompLauncher and Quiver

**RecompLauncher.** In **Easy Setup**, choose your game files with update 1.0.5 and optionally enable **Compile with Clang** and
**Prepare the shaders**. Easy Setup reuses an installed module when it is compatible. [RecompLauncher setup](launcher/README.md#external-launchers)

**Quiver.** With a version that reads the kit's play manifest, **Play** opens Liftoff when setup is needed. Pick your compiler there.
After setup, **Play** starts the selected installation. Both frontends can pass a controller layout for that session.
[Quiver setup](launcher/README.md#external-launchers)

## Status

| | Windows 10/11 x64 | Linux x64 | Steam Deck (SteamOS) |
|---|---|---|---|
| Menus, opening film, cutscenes, saves | yes | yes | yes |
| Local co-op (2 players, split screen) | yes | yes | yes |
| Controllers (XInput / SDL), keyboard and mouse | yes | yes | yes (Steam Deck controls) |
| 30 FPS, the game's own pacing | yes | yes | below 30 in co-op |
| 60 FPS mode | **experimental** | **experimental** | not recommended |
| Online / LAN play | no | no | no |

Performance varies by scene, hardware and settings. In a scripted 1080p co-op test on an RTX 5070 Laptop GPU, the median increased from
54.7 to 58.8 FPS. On Steam Deck, demanding co-op in Desktop Mode can dip below 30 FPS and still have audio gaps.

[Rendering checks by GPU](GRAPHICS_ACCURACY.md)

## How it works

The game's ARM64 code (ExeFS) is translated to C and compiled with GCC or Clang into a native module (`Orbitals_code.dll` / `.so`). A C
runtime emulates the console's operating system services; the game's graphics API calls (NVN2) are replayed with **Vulkan**, and its
GPU shaders are translated to SPIR-V (a Ryujinx-derived translator on .NET), ahead of time with **Prepare shaders** or as the game first
uses them. The game's data (RomFS) is read as it is from your copy. Unreal Engine, its audio (Wwise) and its movies (Bink) run as the
game's own recompiled code.

## Settings

The launcher's **SETTINGS** set the graphics (preset, frame rate, 3D resolution, display, output size, upscaling, VSync), the controls
and the launcher. On Windows, the game's own **Settings** screen (main and pause menus) also opens **PC settings** in the game window:
window mode, 3D resolution, volume, keyboard player, mouse camera and vibration apply during play.

| Setting | Where | Values |
|---|---|---|
| Frame pacing | SETTINGS → GRAPHICS, `Orbitals.ini` `ue_fps` | `0` reference (30 FPS, default), `30` async replay, `60` experimental |
| Internal 3D resolution | presets High / Performance / Low / Custom, F1 during play on Windows | TV 1080p, handheld 900p, 720p, custom ([GRAPHICS_SETTINGS.md](GRAPHICS_SETTINGS.md)) |
| TV aspect ratio and resolution | SETTINGS → GRAPHICS → Display, `Orbitals.ini` `display_resolution` | 1080p by default, up to 2160p in 16:9, experimental 21:9 and 32:9 |
| Output size, window / borderless | SETTINGS → GRAPHICS, `SWR_WINDOW_SIZE=WxH`, `--fullscreen` | the picture scaled to the window, never a change of 3D resolution |
| Ultrawide stretch | SETTINGS → GRAPHICS → Display, `NXRT_VK_STRETCH_WIDE=1` | experimental horizontal stretch to fill a wider window, off by default |
| VSync | SETTINGS → GRAPHICS, `NXRT_VK_PRESENT=fifo|immediate` | |
| Upscale filter | SETTINGS → GRAPHICS or F10 → Upscaling filter | Standard, Sharp, or FSR 1 EASU when the picture is enlarged |
| Keyboard player, volume | `keyboard_player=1|2`, `SWR_AUDIO_VOLUME=0..100` | |
| GPU write-back comparison | SETTINGS → GENERAL → Diagnostics | On compares write-backs on the GPU. Off compares them on the CPU. |

For native ultrawide, select the matching **Window size** or use **Borderless** on an ultrawide display. Some menus and videos retain
their 16:9 framing. [Graphics settings](GRAPHICS_SETTINGS.md)

Renderer switches for troubleshooting (all off unless stated): `NXRT_VK_DEVICE=<index or name>` picks the GPU,
`NXRT_VK_QUAD_SHUFFLE=0|1` (default on for Intel only), `NXRT_VK_SUBGROUP32=0`, `NXRT_VK_SHARED_VOLATILE=0|1` (default on except on
NVIDIA's driver), `NXRT_VK_TBUF_TYPED=0|1|2`, `NXRT_VK_SHADOW_LAZY=0`, `NXRT_VK_WB_GPU=0`, `NXRT_VK_VALIDATION=1` (Vulkan validation
layers, slow). The runtime writes everything it does to `Orbitals.log` beside the executable.

## Reporting a problem

Use the issue templates (graphics bug, crash, build problem, performance regression). Attach a report made with the launcher's
**TOOLS → Report a problem**. The ZIP can include logs with local paths masked, system and GPU information, and settings. Saves are
included only when you select them explicitly. Preview the contents before posting. The command-line report tool is
`python -B tools/release/bugreport.py --game-dir games/Orbitals`.

## Contributing

Pull requests are welcome. Keep changes small and measurable: a graphics fix comes with before/after captures of the visual suite
(`tools/visual_suite`), a performance change with an A/B of the same scripted path (`tools/claude_laptop/ab_stats.py`). Never commit game
data, shader caches, saves, logs or recompiled code (`tools/release/make_public_tree.py --dry-run` audits a tree).

## License

The code is GNU AGPL v3 ([LICENSE.txt](LICENSE.txt)) with the additional terms of [NOTICE.txt](NOTICE.txt): forks and derived works
keep the credit "SwitchRecomp by MZ Labs", `NOTICE.txt` and the SwitchRECOMP startup screen. Third-party components keep their own
licenses (Ryujinx's shader translator: MIT; Vulkan headers: Apache 2.0/MIT; Opus, OpenH264, SDL, FidelityFX FSR 1 and the others listed
in [README.txt](README.txt) and NOTICE.txt). The game itself, its code, its data and its art are not covered by any of this and remain
the property of their owners.

## Star history

<a href="https://www.star-history.com/?repos=Dimi-Sama%2FOrbitalsPCRecomp&amp;type=date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=Dimi-Sama/OrbitalsPCRecomp&amp;type=Date&amp;theme=dark">
    <img alt="GitHub star history for Orbitals PC Recomp" src="https://api.star-history.com/svg?repos=Dimi-Sama/OrbitalsPCRecomp&amp;type=Date">
  </picture>
</a>
