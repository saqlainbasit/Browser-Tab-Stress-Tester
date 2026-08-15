# Browser Tab Stress Tester (BTST)

A cross-platform diagnostic utility that measures the impact of high-volume browser tab rendering on system resources. Unlike similar tools that target a single browser, BTST **automatically detects your system's default browser** and launches it accordingly — supporting Chrome, Firefox, Edge, Brave, and Chromium.

> **WARNING:** This tool is designed to push your system hard. Save all work before running it, or use a secondary machine.

---

## Features

- Zero external dependencies — Standard Library only.
- Auto-detects your system default browser on Windows, macOS, and Linux.
- Supports all Chromium-based browsers: Chrome, Edge, Brave, and Chromium.
- Configurable tab chunking, cooldowns, and RAM safety thresholds.
- Automatic CSV benchmark logging and log archiving.
- Private/incognito mode, hardware acceleration toggle, cache busting.

---

## Prerequisites

- Python 3.6+
- A Chromium-based browser installed (Chrome, Edge, Brave, or Chromium)

---

## How to Run

This script writes `.csv` and `.txt` log files in the same folder it runs from. **Place it in a user-owned folder** (Desktop, Documents, Downloads) — running from a protected directory like `Program Files` or `C:\` root will cause it to crash when writing logs.

### Step 1 — Install Python

- **Windows:** Download from [python.org](https://www.python.org/downloads/windows/). During install, check **"Add Python to PATH"**.
- **macOS / Linux:** Python 3 is likely already installed. If not, grab it from [python.org](https://www.python.org/downloads/) or your package manager.

### Step 2 — Open a Terminal

- **Windows:** Press `Win + R`, type `cmd`, press Enter. Then `cd` into the folder containing `browser_tab_stress.py`.
- **macOS:** Open **Terminal**, type `cd ` then drag the folder into the window and press Return.
- **Linux:** Open your terminal and `cd` into the script's directory.

### Step 3 — Run the Script

```bash
# Windows
python browser_tab_stress.py

# macOS
python3 browser_tab_stress.py

# Linux
python3 browser_tab_stress.py
# or
./browser_tab_stress.py
```

---

## Usage

On launch, BTST detects your default browser and prompts whether to open in private/incognito mode. After that, the main menu appears:

```
==========================================
   HOW MANY TABS CAN YOUR SYSTEM OPEN?
==========================================
1. Open a NEW browser window
2. Add tabs to the active window
3. Kill ALL browser processes
4. View Metrics
5. Settings
------------------------------------------
0. Exit
```

- **Option 1** — Opens a new browser window with a specified number of tabs.
- **Option 2** — Injects additional tabs into the last active window.
- **Option 3** — Force-kills all instances of the detected browser.
- **Option 4** — Displays live RAM/CPU usage and the last logged report.
- **Option 5** — Opens the settings menu.

---

## Settings Menu

```
---------- Configuration ------------------------------------------
1.  Toggle Terminal Metrics             | ON
2.  Toggle Audio Alerts                 | ON
3.  Toggle Loading Mode                 | AUTO
4.  Toggle Cache Busting                | OFF
5.  Toggle Auto-Split Windows           | ON
6.  Toggle Safety Cutoff                | OFF
7.  Toggle Private/Incognito Mode       | ON
8.  Toggle Hardware Acceleration        | ON
----------------------------------------|-------------------------
9.  Change Chunk Size                   | 1 tabs
10. Change Cooldown Between Chunks      | 0.3s
11. Change Max Tabs Per Window          | 1000 tabs
12. Change RAM Safety Threshold         | 500 MB
13. Change Thread Allocation %          | 46% | 4 Threads
14. Change Logging Granularity          | 1 interval(s) per blast
----------------------------------------|-------------------------
15. Reload Custom URLs File             |
16. Reset to Defaults                   |
-------------------------------------------------------------------
0.  Go Back
```

### Pacing and Safety

Opening hundreds of tabs at once will crash the OS before the browser renders anything. These settings manage injection flow.

- **Chunk Size** — Number of tabs opened per batch.
- **Cooldown** — Pause in seconds between batches, giving the OS scheduler time to catch up.
- **Safety Cutoff** — If enabled, halts tab injection when free RAM drops below the configured threshold.

### Browser Flags (Chromium-based only)

- **Private/Incognito Mode** — Launches the browser without your profile or extensions.
- **Hardware Acceleration** — Toggling this OFF forces the CPU to handle all rendering, shifting the nature of the test from GPU-heavy to CPU-heavy.
- **Thread Allocation** — Limits the browser's allowed renderer processes as a percentage of your logical CPU cores. Keeping this below 100% prevents the browser from monopolizing the CPU.
- **Cache Busting** — Appends a random query string to each URL so the browser treats every tab as a unique, uncached page.

> Note: All supported browsers (Chrome, Edge, Brave, Chromium) accept these flags natively.

### Window Management and Logging

- **Auto-Split Windows** — Automatically creates a new window when a tab limit is reached.
- **Loading Mode** — `AUTO` calculates a dynamic wait time before sampling RAM. `MANUAL` pauses and waits for you to press Enter once you confirm the tabs have loaded.
- **Logging Granularity** — Controls how many mid-blast CSV checkpoints are recorded. `1` = end-of-blast only. Higher values add mid-points (25%, 50%, 75%) at the cost of a small delay per interval.

---

## Custom URLs

On first run, BTST generates a `custom_urls.txt` file with a default URL list. You can edit this file to use your own URLs.

```
# One URL per line. Lines starting with '#' are ignored.
https://earth.google.com/web/
https://www.youtube.com/
https://www.reddit.com/

### Milestone Easter Eggs ###
# Format: tab_count: https://url.com
500: https://github.com/
```

After editing the file, reload it from **Settings → Option 15**.

A few things to avoid in your URL list:

- **Direct download links** (`.zip`, `.exe`, etc.) — the goal is HTML/JS/WebGL rendering stress, not file downloads.
- **Local file paths** (`file:///...`) — use `http://` or `https://` only.
- **Pages with aggressive JavaScript alerts** — these lock the browser UI and prevent accurate RAM tracking.

---

## Output Files

| File | Description |
|------|-------------|
| `btst_metrics.txt` | Human-readable RAM/CPU report from the last session |
| `btst_benchmarks.csv` | Machine-readable benchmark log with per-blast and mid-blast data points |
| `logs/YYYY-MM-DD/` | Archived copies of previous session logs |

---

## License

MIT License — see [LICENSE](LICENSE) for details.
