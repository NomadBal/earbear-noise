# EarBear — STATE (disaster recovery)
Labels: [V] verified from repo files/output · [U] from the author or memory, not verified

## Version / release
- Current: 0.14.2.0 (`VERSION` in earbear.py) [V]. Repo: github.com/NomadBal/earbear-noise, branch main [V]
- Tag v0.14.2.0 on the initial commit; two later README-icon commits on main [V]
- GitHub release v0.14.2.0 with `EarBear-0.14.2.0-portable.zip` published [U]
- In progress: PR #2 (external contributor, Linux support). Updated with commit "ship an unpack-and-run portable bundle", not reviewed yet [V]
- PR #1 (mascot image in README): closed [U]

## What it is
Portable, fully offline ambient-noise generator for Windows: 10-band real-time spectral noise with optional layers.
Tray, media keys, sleep timer, chimes, WAV/MP3 export. License GPL-3.0-or-later [V]
Author intent: never monetized. This is an intent, not a term of the license [U]

## Architecture
- `earbear.py`: the whole program (engine, tkinter UI, tray, ducking, hotkey, config) [V]
- `smtc_helper.py`: child process that registers a Windows media session and forwards headset play/pause over stdout. Exits with the parent [V]
- `launcher/launcher.c` + `launcher.rc`: builds `EarBear.exe` [V]
  - holds the single-instance mutex and sets `EARBEAR_LAUNCHER=1` [V]
  - points PYTHONHOME/Tcl/Tk at the bundled `python/` and calls `Py_Main` (no console) [V]
- `minblas/minblas.c`: stub replacing numpy's ~20 MB OpenBLAS DLL. CBLAS as plain loops; LAPACK calls abort [V]
- `tools/make_icon.py`: regenerates `earbear.ico` [V]. `docs/earbear.png`: README icon [V]
- `docs/BUILDING.md`: full build procedure [V]. `THIRD_PARTY.md`: licenses of bundled components [V]
- `EarBear-debug.bat` / `EarBear-stop-all.bat`: run with console / kill all instances [V]
- Settings: `%LOCALAPPDATA%\EarBear` (config.json + earbear.log) [V]

## Build / release
- Procedure in docs/BUILDING.md [V]:
  - Python 3.12 Windows x64 runtime with Tcl/Tk, pruned
  - pip install requirements.txt into `python\Lib\site-packages`
  - swap OpenBLAS for minblas, under the same DLL file name
  - build the launcher, then zip `EarBear/`
- Tools: MinGW-w64 (`x86_64-w64-mingw32-gcc`, `windres`), Python, zip. Cross-compiled from Linux so far [V]
- The bundled `python/` runtime is NOT in the repo. Recovery: take it from the latest release zip [V]
- Zip name: `EarBear-<version>-portable.zip`. Built zips were kept outside the repo, in an ephemeral environment [V]
- Before each release, py_compile plus logic tests run against the bundle's own pruned stdlib [U]

## Rules that must never be broken
- Never touch other processes: ducking only reads audio peaks and process names [V], never changes other apps [U]
- Single instance: mutex `Local\EarBear.SingleInstance`, event `Local\EarBear.ShowWindow` [V]
- Volume is never sudden [V]:
  - soft fade-in
  - slower rises above 75%
  - capped at 50% at launch
  - final stage caps output RMS at 2.5x the requested level and mutes non-finite blocks
- Fluid UI: everything that expands or moves animates (sections 0.10 s, at least 6 frames) [V]; window resizes are exempt [U]
- Portable: no installer, no admin, no registry unless "start with Windows" is on [V]. Offline, no network [U]
- Changelog: only sound, code, packaging and functional changes; UI changes get at most one line "Interface: …" [V][U]
- Versioning W.X.Y.Z: W major · X code additions or big changes · Y default-behaviour or small changes · Z fixes [U]
- Code, comments, commits and public text in English [U]
- About must keep: "Designed by NomadBal. Code written with the help of AI (Claude by Anthropic), then reviewed and tested by the author." [U]

## Decisions taken (why)
- minblas instead of OpenBLAS: halves the bundle size; the program no longer calls BLAS [V]
- `boxcar()` running sums instead of np.convolve: removes the last BLAS use and stalls at high sample rates [V][U]
- Inline `hsv_rgb`, no colorsys: the pruned stdlib broke startup in 0.13.0.0–0.14.0.0 [V]
- Import guard with MessageBox: a missing module must never exit silently [V]
- Config written at most once a minute and at exit, atomically (tmp file, then os.replace): no constant disk writes [V]
- `time.monotonic()` for all durations: system time changes don't move timers, and time asleep counts [V]
- `tick()` wrapper: one exception never stops the 60 ms loop or the sleep timer [V]
- Log capped at 1 MB [V]. Presets: max 10, names max 16 chars [V]
- Ducking only for browsers/players (`DUCK_APPS`), after 0.9 s of sound, released after 4 s of silence [V]; games caused distracting pumping [U]
- Renamed Noise → EarBear and differentiated from myNoise to avoid legal overlap [U]
- Out of scope: Pomodoro, per-device volume, pause on lock, preset search, settings importer, animated window resize [U]

## Open tasks
- Review the updated PR #2 [V]. Earlier head: Linux ducking reacted to all audio, games included [V]; the author asked to keep everything portable [U]
- Real-world Windows tests: hotkey, ducking, tray, SMTC [U]
- Test scripts (logic suite, fuzz/monkey/race) are not in the repo, so they are lost; add tests to the repo
- Unknown: package versions in the 0.14.2.0 bundle (BUILDING.md lists the 0.12.0.0 ones) [V]
- Unknown: exact Python 3.12.x patch version bundled
- Social-preview image (1280x640) not in repo; it is set in GitHub repo settings [U]
