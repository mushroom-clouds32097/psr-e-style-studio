<p align="center">
  <img src="assets/app_icon.png" width="110" alt="PSR-E Style Studio icon" />
</p>

# PSR-E Style Studio

An OLED-black desktop suite for Windows and Linux for **composing**, **converting (SFF2 / 4-main → PSR-E 2-main SFF1)**, and **previewing** Yamaha PSR-E accompaniment styles (targeting models such as the **PSR-E353**, **PSR-E373**, and **PSR-E473**).

## Download

### Windows Installer
Download **`PSR-E_Style_Studio_Setup.exe`** from the [Releases](https://github.com/mushroom-clouds32097/psr-e-style-studio/releases) page—no Python required. The installer includes:
- Native Windows **`.sty`** file association (double-click any `.sty` to launch directly into **Preview Mode**)
- Native **Open With** entries (with custom app icon) for `.sty`, `.prs`, `.pst`, `.sst`, `.bcs`, and `.fps`
- Optional Desktop shortcut and clean uninstaller

### Linux (x86_64) — AppImage (recommended)
Download **`PSR-E_Style_Studio_v1.1.1-x86_64.AppImage`** from the [Releases](https://github.com/mushroom-clouds32097/psr-e-style-studio/releases) page:

```bash
chmod +x PSR-E_Style_Studio_v1.1.1-x86_64.AppImage
./PSR-E_Style_Studio_v1.1.1-x86_64.AppImage
```
*(Or right-click the file → **Properties → Executable as Program**, then double-click it. If your distro supports Gear Lever / AppImageLauncher, you can also integrate it into your app menu with one click.)*

Alternatively, download **`PSR-E_Style_Studio_v1.1.1_Linux_x86_64.tar.gz`**:

```bash
tar -xzf PSR-E_Style_Studio_v1.1.1_Linux_x86_64.tar.gz
cd "PSR-E Style Studio"
./PSR-E\ Style\ Studio
```

Optional (tarball): run `./install-desktop.sh` to add an app-menu launcher, icon, and `.sty` / `.prs` / `.pst` **Open With** association (`./install-desktop.sh --uninstall` removes it). On minimal Linux systems (e.g. Fedora), you may need Qt/XCB and ALSA runtime libraries.

## Three Modes in One App

1. **Style Composer** (`Ctrl+1`)
   - 16-step-per-bar **Drum Sequencer** (Ch 9–10) & **Piano Roll** with source-chord guide (Ch 11–16)
   - Searchable **Voice Picker & 8-Channel Mixer** (`CC 7/10/91/93`, Mute/Solo) backed by external JSON/CSV Voice Lists
   - Per-section **CASM / 27-byte `Ctab`** editor
   - One-click **Random Pattern Generate** (`Ctrl+R`) across 8 musical templates (`3/4` & `4/4`)
   - Live **MIDI Out** playback + **MIDI In** keyboard chord-audition simulator
   - Strict PSR-E `.sty` export (`Ctrl+E`) with pre-export validation dialog

2. **Style Converter (SFF2 → PSR-E)** (`Ctrl+2`)
   - Parses both **SFF1** (27-byte `Ctab`) and **SFF2 / SFF GE** (47-byte `Ctb2` with LOW/MID/HIGH range rules & `NTR = Guitar`)
   - Flags **MegaVoices (`Bank MSB=8`)**, S-Series banks, high drum kits, Guitar NTR, `OTSc` size, and `>50 KB` files
   - Interactive **Section Mapping** (`Intro A/B/C`, `Main A/B/C/D`, `Fill In AA–DD/BA`, `Break`, `Ending A/B/C` → 6 PSR-E slots), **Voice Remapper**, and **Track Mute** (completely strips muted tracks from the exported `.sty`)
   - **Live Preview** updates immediately as you tweak mappings, voices, mute, or MegaVoice velocity cleanup (`Normalize` / `Drop fret-noise <32` / `Keep`) + live Yamaha **MIDI In** chord input
   - **Reset to Default**, **Open in Composer**, and **Unattended Batch Folder Converter** with automatic previous-section fallback (`Main D → C → B → A`, `Intro C → B → A`, `Ending C → B → A`) and `batch_report.txt`

3. **Preview Mode** (`Ctrl+3`, or double-click any `.sty` file)
   - Automated **Preview Tour**: Intro once → Main A (2 bars) → Fill In AA → Main B (2 bars) → Fill In BB *(+ Main C/D if present)* → Ending once → Stop
   - Instant section jump buttons, preset chord buttons (`Raw`, `C`, `Dm`, `F`, `G7`, `Am`), live **MIDI In** keyboard input, auto-remapping of MegaVoices/Ctb2 for playback, **Open in Studio**, and **Open in Converter**

- **Interactive Guided Tour (`F1` / Help → Start Guided Tour):** First-run spotlight walkthrough pointing directly at every major button across Composer, Converter, and Preview Mode.

## Run from Source & Tests

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install PySide6 python-rtmidi pytest
.\.venv\Scripts\python.exe run_studio.py
.\.venv\Scripts\python.exe -m pytest -v
```

## License

[MIT](LICENSE)
