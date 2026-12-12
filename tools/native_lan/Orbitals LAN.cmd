@rem Windows batch | Orbitals.exe | SwitchRecomp Win64 | UE5, minor version unverified
@echo off
setlocal
pushd "%~dp0..\.."
if not exist "games\python\python.exe" (
  echo Run Windows setup before using the LAN launcher.
  pause
  popd
  exit /b 2
)
if not exist "games\Orbitals\Orbitals_lan_cache" mkdir "games\Orbitals\Orbitals_lan_cache"
set "TEMP=%CD%\games\Orbitals\Orbitals_lan_cache"
set "TMP=%TEMP%"
set "TMPDIR=%TEMP%"
"games\python\python.exe" -B "tools\native_lan\launch.py" menu
set "rc=%ERRORLEVEL%"
popd
pause
exit /b %rc%
