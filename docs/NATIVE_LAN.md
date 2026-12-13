# Experimental native LAN on Windows

This branch builds on Liftoff v0.1.7.5 and **SwitchRecomp by MZ Labs**. It runs a separate copy on each PC. It does not stream a screen, forward a controller or contact Nintendo matchmaking. LAN is off on ordinary startup.

**Status** — The [earlier TCC build](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/67) reached Repair the Ship on a desktop and laptop over a home LAN. The GCC performance build reached the same level in two separate processes on one Windows laptop with isolated saves and loopback addresses. The host moved Maki and the client moved Omura. Both copies showed each movement. One offline instance also reached split-screen gameplay with two scripted controllers. Two physical PCs with the new build, shared puzzles, progression and VPN play still need testing.

**Split screen is expected.** [Orbitals uses it in online co-op](https://www.gaming.net/reviews/orbitals-review/). Both PCs show Maki on the left and Omura on the right during the opening gameplay. Each player controls one character.

## What you need

- Two Windows x64 PCs with a working Vulkan installation and a copy of the game on each. Use a private LAN or a VPN network shared only with trusted players. Both sides need this branch's runtime.
- Use the [upstream supported full-game build](../BUILDING.md) `d6efcc0a51c1c792e1a83d986077ce97` for hosting. The best first comparison uses this same build on both machines.
- The 1.0.5 client seen during development has main build `84dc546cd0896d09582f02293c4edbce`, title ID `040004F027560000`. Its manifest and executable identify it as Global Friend's Pass. The upstream GUI rejects that build. It can run this branch's diagnostic in either role and attempt a client join. Normal invitation or session requirements may prevent joining. No entitlement checks are changed.
- No ROM, extracted files, keys, shader captures or game DLLs belong in this repository. Each PC builds locally.
- The portable shader translator needs `runtime/nvn/gfx/dmsh_abi.h` beside the installed tool tree. The launcher checks for it before starting the game. A missing header caused an all-black screen during an early test.

## Build on each PC

From a PowerShell terminal in a fresh directory on a writable NTFS drive, use the fork and your own extracted folder containing `exefs\main`, `exefs\main.npdm` and `romfs`. Change the data path below to the local directory. The optional temporary paths keep compiler output on the same drive as the repository.

```powershell
git clone --branch feature/native-lan https://github.com/MoHazemZ/OrbitalsPCRecomp.git
Set-Location OrbitalsPCRecomp
$env:TEMP = (New-Item -ItemType Directory -Force -Path .\build\temp).FullName
$env:TMP = $env:TEMP
$env:TMPDIR = $env:TEMP
$env:DOTNET_CLI_HOME = $env:TEMP
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\release\setup-windows.ps1 -GameData 'D:\Games\Orbitals\Extracted' -RebuildRuntime -RebuildCode -Jobs 4
.\games\python\python.exe -B .\tests\native_lan\test_native_lan.py
```

Setup installs build tools locally. It normally links game data to the installation. Keep the extracted directory in place. The upstream [build guide](../BUILDING.md) covers other options. This performance revision changes the build fingerprint. Rebuild the runtime and game module together. For a patch instead of a clone, check out upstream commit `511e6b4c3977db604384c25955910b91132b4df7`, run `git apply --check <patch>` and `git apply <patch>`, then use the same build steps.

## Native frame rate options

Press **F** before choosing **1**, **4** or **5**. The selection lasts one launch. The same profiles are available as `--frames game`, `--frames 60`, `--frames fast` and `--frames smooth` on the menu, offline, host and join commands. The standard launcher starts with game settings. Connection checks and shader preparation ignore the selection.

| Choice | What it changes |
| --- | --- |
| Game settings | Leaves the frame rate and scheduling to the port and your INI. |
| Native 60 FPS target | Requests one vblank per frame and moves NVN translation to a separate thread, as in the port's experimental `ue_fps=60` mode. |
| Native 60 FPS target + CPU and GPU timing options | Waits on the requested GPU fence, wakes the completion thread on submission and requests Vulkan mailbox presentation. It removes the extra pacing wait while keeping the 60 Hz emulated display. On supported hybrid Windows x64 CPUs it selects one logical processor on each fast core for the game process. |
| Native 60 FPS target + staggered memory checks | Uses Fast and spreads Vulkan page checks across 240 frames. It requests interactive timing only for the new game process. |

Start the interactive menu with Fast selected.

```powershell
.\games\python\python.exe -B .\tools\native_lan\launch.py menu --frames fast
```

The fast profile requests `SWR_SYNC_TARGET_FENCE=1`, `NXRT_VK_COMPLETION_WAKE=1`, `SWR_PACE=0` and `NXRT_VK_PRESENT=mailbox` in addition to `SWR_PRESENT_INTERVAL=1` and `SWR_ASYNC_SUBMIT=1`. Vulkan falls back to FIFO where mailbox is unavailable. The CPU selection requires a single processor group, distinct efficiency classes and at least six available performance cores. Other PCs keep Windows scheduling. The launcher respects inherited affinity limits and explicit environment overrides. It changes no power plan, save or INI file, and enables no frame generation. The profiles are experimental. If you see visual glitches, poor pacing or gameplay issues, restart with **Game settings**. Keep identical settings on both PCs while comparing runs.

## Prepare shaders before playing

Close the game first. On each PC, run `tools\native_lan\Orbitals LAN.cmd` and press **P** once before hosting or joining. From the checkout, `.\games\python\python.exe -B .\tools\native_lan\launch.py prepare` runs the same step. A first run may take a while and needs room for temporary files. Keep both PCs out of the lobby until preparation finishes.

This uses the upstream archive reader, pinned decoder source and translator. The decoder build requires MinGW g++ and may download its verified source the first time. The script reads local game archives and validates the translated modules. Keep the working files and caches private. If interrupted, select **P** again. A partial result shows the exact count. Unsupported instructions can still cause missing effects or stalls.

Options **1**, **4** and **5** reuse the matching prepared cache automatically. The launcher checks the game build, archive indexes and translator files. It leaves the previous cache and saves alone. Explicit `NXRT_SHADER_CACHE` and `NXRT_VK_PIPELINE_SEED` settings take precedence. Remove overrides before preparing.

Vulkan still needs GPU-specific pipelines. During startup, the renderer warms the pipeline list for this game build and the states previously recorded on that PC. For the first run, leave both copies at **A Start** while this finishes. The LAN console reports the number built, already available and skipped when a list is processed. New combinations may still take time. Keep each PC's driver cache local. Compare the same scene and settings, and check the runtime log for `pipeline prewarm done` and shader waits on each PC.

## 16:10 display and audio

These options require the Smooth patch or the companion runtime. For a new source build, apply the patch to the upstream commit listed above before running setup. Launch the menu with the panel resolution selected.

```powershell
.\games\python\python.exe -B .\tools\native_lan\launch.py menu --frames smooth --display 1920x1200
```

On an existing GCC LAN installation, extract the companion ZIP next to `Start Orbitals.cmd` and open **Start Orbitals Smooth.cmd**. Select **1** offline, **5** to host or **4** to join. If a firewall rule is tied to the old executable, the game now uses `games\Orbitals\Orbitals-Smooth.exe`. The connection tests still use the original runtime. Keep any allow rule limited to the other PC.

Press **R** to cycle 1920×1200, 1280×800, 2560×1600 and Game settings. **F** resets the resolution to Game settings when changing profiles. A 16:10 selection enables TV mode for this launch, changes the Unreal viewport and leaves the configured internal 3D quality alone. Use **F1 → Display → TV resolution** to preview another size while TV mode is active. Movies use a centered 16:9 canvas for the picture and subtitles. Some menu artwork also has black bars. In a source build the graphics page offers **16:10** under **Aspect ratio**.

The launcher leaves Windows volume unchanged. Check **F1 → Audio → Master volume** and the Orbitals entry in the Windows volume mixer if sound is missing. A launch warning indicates an inherited `SWR_AUDIO_MUTE=1` or `SWR_AUDIO_VOLUME=0`. Clear that override in the terminal you use to launch the game. The companion shares the normal installation's saves, shader caches and game module. To return to the previous build, close the game and use the original shortcut.

## Connect

1. Join the same Radmin network or Tailscale network. Use each PC's IPv4 address on that network. Normal private LAN addresses work too. Each player enters the **other PC's IP**. Direct pairing avoids a dependency on broadcast discovery. No router port forwarding is needed.
2. Allow inbound UDP 47015 from the other PC for the game executable on each machine if Windows Firewall or a VPN policy blocks it. Keep the rule specific to the peer and interface. Leave the firewall enabled.
3. Open `tools\native_lan\Orbitals LAN.cmd` on both PCs. Press K on one PC to generate a random key. Share it privately. Use the same key on both machines for that session. The key prompt hides typing.
4. Run option 2 on the host and option 3 on the other PC within 30 seconds. Both should report an SDK round trip. This diagnostic loads the game module and exchanges test messages via the SDK. It never starts a level.
5. Close the diagnostic. Reopen the launcher and select **5** on the full-game host. When the launcher says **Host is listening**, select **4** on the joining PC. The host option is hidden for Friend's Pass.
6. **Leave the host at A Start until both PCs show A Start.** A black screen during loading can last over 90 seconds. The launcher shows **Key accepted** first and **Game packets exchanged** when traffic has flowed both ways on the game port. Keep waiting for both title screens.

### Enter the lobby

These steps worked with two full-game copies on the same network.

1. Press **A** (default keyboard **Space**) on each title screen. Select **Play Local** on both. Skip the **Play Online** main menu option. When the games are connected, the red lobby should show **Play Online** automatically.
2. Press **A** on each copy to join. Each player can use their own keyboard with **Keyboard player** set to **1**. Once both players show **Ready**, only the host sees **Start**. The host selects it while the client waits.
3. In the test, the host chose **Continue** with an existing save. At character selection the host pressed left for Maki, the client pressed right for Omura, and each confirmed with **A**.
4. To skip the opening cutscene, wait for the prompt and hold **B** (default keyboard **Z**) on both copies. If you started holding B during loading, release it and hold it again.

### If the joining screen stays black

In a test on two PCs, both keys were accepted. The host entered **Play Online** before the joining PC sent its first game packet. The client sent 19 packets to port 7777 and got no reply. Repeating that menu choice in a separate host test closed the socket on 7777 and opened port 14001. Waiting longer on the client cannot restore the original listener.

If the launcher reports that the host switched ports before joining, close both games with **Alt+F4** and start again at step 5. If the client reports no reply and the host is still at **A Start**, save both logs before restarting. Option 1 or the original launcher starts offline without the temporary LAN settings.

In a second test on one PC, the client launched 113 seconds after the host. The host stayed at **A Start** and answered the first game packet 135 seconds after launch. Following the steps above brought both copies to the online lobby. Both players could mark themselves ready.

### Command line

These example addresses belong to the two players. Substitute your addresses. Use the same optional `--port` on both sides. Omit `--bind` to follow the Windows route to the peer.

```powershell
.\games\python\python.exe -B .\tools\native_lan\launch.py key
# PC A
.\games\python\python.exe -B .\tools\native_lan\launch.py host 26.20.30.42 --bind 26.20.30.41 --check
# PC B
.\games\python\python.exe -B .\tools\native_lan\launch.py join 26.20.30.41 --bind 26.20.30.42 --check
```

Remove `--check` on both sides when testing the game. An existing installed build can be selected with `--exe 'D:\path\to\Orbitals.exe'`. For Tailscale use the addresses assigned to the devices in the 100.64.0.0/10 range. The outer socket alone listens on the Windows network. Port 7777 belongs to the virtual guest network.

## How to tell what worked

Save each PC's `games\Orbitals\Orbitals.log` before restarting. Options 4 and 5 keep the previous log beside it as `Orbitals.previous.log`. Diagnostics and offline launches can overwrite the current log. For extra socket call logging set `$env:SWR_LAN_TRACE = '1'` in the current terminal before launching. Keep keys and personal paths out of reports.

| Observation | What it establishes |
|---|---|
| 43 SDK bindings installed | The runtime found all requested symbols within SDK text. |
| Peer authenticated | Both clients share the session key and exchanged challenges. |
| SDK datagram check passed | The diagnostic received the other side's response through guest sockets. |
| Game run shows guest bound UDP 7777 on host | A candidate listener exists. |
| Game run shows sent and received guest datagrams | Bytes crossed the bridge. Handshake or lobby rejection is still possible. |
| Both displays show Maki and Omura | The normal co-op layout. Check control and movement separately. |
| Only the host moves, then only the client moves, and both copies show each action | Movement replicated in each direction during that test. |
| Both PCs control distinct characters and agree on shared world changes | Evidence for the scenarios actually tested. |

### Frame rate and network delay

Two copies of full 1.0.5 ran on one Windows laptop with an i7-13620H, 16 GB of RAM and an RTX 5060 Laptop GPU. Each ran in a 720×405 window with the same opening split-screen area and scripted movement. The average is the change in Vulkan present count divided by elapsed time between gameplay captures. Shader waits are the accumulated translation waits reported in each runtime log through the last capture.

| Build | Sample | Host FPS | Client FPS | Host / client shader waits |
| --- | ---: | ---: | ---: | ---: |
| Earlier TCC | 72 s | 12.94 | 14.15 | 3.4 s / 5.8 s |
| GCC 16.2.0, `-O1`, RC1 changes and prepared shaders | 74 s | 19.68 | 22.14 | None logged |

This is one sample per build on loopback. The test changed several things at once and the input timing and background load varied. It cannot isolate GCC's contribution or predict two-PC performance. Some gameplay frame intervals still exceeded 150 ms. The setup script normally uses `-O2`.

Of 23,427 shaders in the local archives, 23,417 passed SPIR-V validation. Ten encountered unsupported Ampere instructions. Both processes built all 1,437 startup pipeline entries before entering the lobby and skipped zero. The first warmup took 38.5 and 39.2 seconds in parallel with startup. An offline repeat with the local driver cache took 1.3 seconds for 1,438 entries.

One offline process averaged 29.18 FPS across a separate 75.67-second sample of the opening area with two scripted players, with no logged shader translation waits. Both offline players moved independently. The LAN test ran two copies on the same CPU and GPU, so these samples cannot be used to estimate network overhead.

On each Windows PC, press **F10**, open **Graphics** and turn on **FPS counter**. Compare frame rates in the same area of the opening level. Have one player move and stop while the other watches. Note whether the entire picture stutters, or whether only the remote character moves late or jumps back. Save both logs and the time of the first discrepancy.

Test with separate local saves. On both PCs check role assignment, simultaneous movement in different directions, turning, jumping, landing on moving objects, and mutual visibility after a delay. Interact with one shared puzzle, release and reactivate it, trigger a checkpoint, respawn and change chapters. Compare both screens after each action. Disconnect one peer, confirm the other can leave, and test offline split-screen after a fresh normal launch. Record the build IDs, exact action and first divergence. Do not count seeing the same opening movie or a successful tunnel check as co-op.

## Offline frame profile measurements

We measured one full 1.0.5 GCC process in offline split-screen on the same i7-13620H and RTX 5060 Laptop GPU as the loopback test. Two scripted pads moved through the opening of Repair the Ship and stopped near the door. The window was 720×405, captures were 1920×1080 and the audio was muted. The screen shows both players throughout. One run per configuration, with varying warmup and background load.

| Profile | Sample | Average FPS | Typical p95 | Longest frame in full windows |
| --- | ---: | ---: | ---: | ---: |
| Previous GCC settings | 75.67 s | 29.18 | 41.81 ms | 149.92 ms |
| Native 60 target | 75.23 s | 39.76 | 39.71 ms | 99.10 ms |
| Target plus CPU selection and GPU wait options | 74.45 s | 38.98 | 37.28 ms | 83.21 ms |
| Same options with a 720p scene | 74.56 s | 39.83 | 36.39 ms | 154.66 ms |
| Fast profile, original scene resolution and mailbox presentation | 74.67 s | 44.86 | 28.08 ms | 90.40 ms |

Average FPS uses the change in the Vulkan present counter divided by elapsed time between two gameplay captures. Typical p95 is the median of the 95th-percentile frame intervals from complete 300-frame reporting windows within the sample. The last column uses the largest maximum from those windows. Partial windows at the endpoints are excluded from both latency columns. All tests reused the prepared shader cache. No shader translation waits were logged in these runs. Slow frames remained, including texture uploads and GPU waits. These short samples do not establish sustained 60 FPS or two-PC performance.

In the Fast run the complete windows ranged from 37.16 to 57.20 FPS. The 36.5-second input script took 36.5 seconds on the log clock.

### Smooth and 16:10 follow-up

These samples also used one offline process. The two windowed runs used 1920×1080 captures. For the last two samples we verified 1920×1200 source, viewport and window with both players visible. The first three rows follow the same route. The last row uses repeated movement in the same session.

| Profile and sample | Seconds | Average FPS | p95 frame time | Longest interval | Over 50 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fast, 720×405 window, muted | 74.67 | 44.86 | 32.61 ms | 123.14 ms | 18 |
| Smooth, 720×405 window, muted | 74.54 | 45.77 | 31.24 ms | 68.43 ms | 4 |
| Smooth, 1920×1200, sound on, opening walk | 74.31 | 47.73 | 26.87 ms | 54.42 ms | 3 |
| Smooth, 1920×1200, sound on, repeated movement | 62.64 | 45.50 | 29.35 ms | 185.22 ms | 1 |

The average uses Vulkan presents. The three frame-time columns use the game’s `frames.csv` submission intervals. Match the `n` column to the screenshot present numbers because the log and CSV start at different times. Discard the first second after the initial capture and stop before the final capture. Counting by raw log seconds would incorrectly include capture stalls. The p95 here uses individual intervals across the sample.

Windows reported sound in the game session at the title and in split-screen. The runtime reported zero audio underrun frames. In the repeated movement test the renderer logged 100 ms of texture uploads on frame 11755 and 64 ms of GPU waits on frame 11757. Both reported 0 ms of pipeline creation. Preparing shaders alone cannot address this stall. CPU speed and memory pressure varied across the runs. None reached sustained 60 FPS. Two-PC behavior with this profile remains untested.

## Implementation and limits

The original experimental ZIP sampled controller reports in the video loop. This replacement preserves its opt-in roles, peer and bind settings, shared key format and default port. It removes the controller protocol. Game datagrams travel through the socket entry points already imported by the recompiled game.

- Upstream `runtime/svc_core.c` has incomplete BSD, NIFM and LDN services. This patch resolves exported SDK symbols at launch, checks the guest text bounds, then installs the Windows-only callbacks. No fixed guest addresses are used for dispatch. It implements the IPv4 UDP operations needed for this path, numeric address lookup for the two peers, local event counters, polling, selection, and NIFM address and availability. It does not implement full console networking, internet access, DNS, LDN scanning or NPLN authentication.
- The Switch2 platform config in the examined client selects NPLN for gameplay and beacon traffic. A process-local RomFS overlay requests Unreal's IP driver, IP connection and Null online subsystem. The host requests a listen server on the original front-end map. A client URL on the command line alone did not produce packets. Putting the numeric destination in `LocalMapOptions` with an empty default map triggered a real connection attempt. The overlay is discarded after exit. No edits are made to the game's packages or original user settings.
- The executable contains Unreal movement and correction functions, rigid-state replication and game-specific RPC names including `UpdateLobbyReadyState_Server`, `SetTriggerCount_Server`, `SetCheckpoint_Multicast`, `InitiateCheckpointLoad_Multicast` and `OnSelectedChapter_Multicast`. The design relies on the original game for ownership, movement, physics, interactions, world events, travel and progression. These symbols alone prove neither successful session creation nor replication coverage. There is no parallel state serializer or guessed write to actor memory.
- One connected Windows UDP socket carries authenticated virtual-port datagrams. Both roles retry the initial handshake, verify HMAC-SHA256 and session nonces, reject replays with a 64-packet window, and expire a silent peer after 10 seconds. Only the configured peer can receive guest broadcasts. Use a fresh random key each time. The tunnel authenticates data and relies on the VPN for encryption. Unreal handles gameplay reliability. There is no extra replay of lost game packets. Limits include 4096-byte datagrams, 64 queued per socket, nonblocking reads and waits capped at 10 ms.
- A level-load crash reported `c00000fd` on a host thread in the TCC-built game module. Raising the host thread stack reserve from 64 MB to 256 MB allowed both processes to load the level. The launcher requests 256 MB for LAN sessions. The scripted input test now connects a second virtual controller only when a second script is present. The LAN launcher leaves the game's camera layout alone.
- Pressing **A** once near a door had no visible effect. The next gameplay check needs a working interaction with an on-screen prompt and a checkpoint that both copies can reach.

## Attribution

The CPU code generator, helper optimizations, Vulkan changes and their reference tests come from Dimi-Sama's [Liftoff 0.1.7.6-rc1 test archive](https://github.com/Dimi-Sama/OrbitalsPCRecomp/issues/11#issuecomment-7644546140) built on SwitchRecomp by MZ Labs. The archive identifies commit `823c4b828074`. Its local SHA-256 was `69617c83c104b0e080f1426375c279ed68514265028a0627c7a8e1e9964f56fb`. This fork integrates selected source changes into the 0.1.7.5 LAN branch. It is an unofficial build. The LAN prototype and integration were developed with ChatGPT and Codex, with gameplay testing by the fork owner.

SwitchRecomp by MZ Labs, with the original [license](../LICENSE.txt), [notice](../NOTICE.txt) and startup credit preserved. Address handling, guest socket constants, poll conventions and local range checks adapt [Adrià's mkw-recomp socket layer](https://github.com/adriadam10/mkw-recomp/blob/a9bd77294a0e316f4a2cf608fc0ad2ddd3997211/runtime/sdk/ov/ov_socket.c) under its [MIT license](LICENSE-mkw-recomp.txt). The network status and route helpers in `ov_net.c` and `ov_lanaddr.c` informed the design. Mario Kart's game protocol is not used.
