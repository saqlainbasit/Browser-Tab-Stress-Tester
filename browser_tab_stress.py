"""
Browser Tab Stress Tester (BTST)
---------------------------------
A cross-platform diagnostic utility that measures the impact of
high-volume browser tab rendering on system resources.

Auto-detects the system default browser (Chromium-based: Chrome, Edge, Brave, Chromium).

Author: Saqlain
License: MIT
Version: 1.0.0
"""

import sys
import os
import re
import math
import time
import ctypes
import shutil
import random
import subprocess
from enum import Enum
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse, urlunparse

# ==========================================
# CONSTANTS & DEFAULTS
# ==========================================

DEFAULT_URLS = [
    "https://earth.google.com/web/",
    "https://www.twitch.tv/",
    "https://www.youtube.com/",
    "https://x.com/",
    "https://www.reddit.com/",
    "https://maps.google.com/",
    "https://www.pinterest.com/",
    "https://www.github.com/",
]

DEFAULT_MILESTONE_URLS = {
    500: "https://github.com/",
}

BASE_DIR       = Path(__file__).parent.resolve()
CUSTOM_URL_FILE = BASE_DIR / "custom_urls.txt"

DEFAULT_COOLDOWN        = 0.3
DEFAULT_RAM_THRESHOLD   = 500
DEFAULT_CHUNK_SIZE      = 1
DEFAULT_AUTO_SPLIT      = True
DEFAULT_MAX_TABS        = 1000
DEFAULT_CACHE_BUST      = False
DEFAULT_THREAD_PCT      = 46
DEFAULT_LOG_GRANULARITY = 1

# ==========================================
# ANSI COLORS
# ==========================================

CYAN        = "\033[38;2;0;200;220m"
GRAY        = "\033[90m"
RED         = "\033[91m"
GREEN       = "\033[92m"
YELLOW      = "\033[93m"
RESET       = "\033[0m"
INDENT      = "    "
INFO        = f"{YELLOW}[i]{RESET}"
OK          = f"{GREEN}[+]{RESET}"
WARN        = f"{INDENT}{CYAN}[!]{RESET}"
NOTE        = "[*]"

# ==========================================
# PLATFORM ENUM
# ==========================================

class Platform(Enum):
    WIN   = "Windows"
    LINUX = "Linux"
    MAC   = "macOS"

# ==========================================
# WINDOWS RAM STRUCT
# ==========================================

class _MEMSTATEX(ctypes.Structure):
    _fields_ = [
        ("dwLength",                ctypes.c_ulong),
        ("dwMemoryLoad",            ctypes.c_ulong),
        ("ullTotalPhys",            ctypes.c_ulonglong),
        ("ullAvailPhys",            ctypes.c_ulonglong),
        ("ullTotalPageFile",        ctypes.c_ulonglong),
        ("ullAvailPageFile",        ctypes.c_ulonglong),
        ("ullTotalVirtual",         ctypes.c_ulonglong),
        ("ullAvailVirtual",         ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]

# ==========================================
# SYSTEM UTILITIES
# ==========================================

def get_total_ram():
    """Returns total installed physical RAM in MB."""
    try:
        if sys.platform.startswith("win"):
            s = _MEMSTATEX()
            s.dwLength = ctypes.sizeof(s)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))  # type: ignore
            return s.ullTotalPhys // (1024 * 1024)
        elif sys.platform.startswith("linux"):
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        return int(line.split()[1]) // 1024
        elif sys.platform.startswith("darwin"):
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
            return int(out) // (1024 * 1024)
    except Exception as e:
        print(f"{WARN} Could not read total RAM: {e}")
    return None


def get_available_ram():
    """Returns currently available RAM in MB."""
    try:
        if sys.platform.startswith("win"):
            s = _MEMSTATEX()
            s.dwLength = ctypes.sizeof(s)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))  # type: ignore
            return s.ullAvailPhys // (1024 * 1024)
        elif sys.platform.startswith("linux"):
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemAvailable:"):
                        return int(line.split()[1]) // 1024
        elif sys.platform.startswith("darwin"):
            page_size = int(subprocess.check_output(["sysctl", "-n", "hw.pagesize"], text=True).strip())
            vm = subprocess.check_output(["vm_stat"], text=True)
            targets = ["Pages free:", "Pages inactive:", "Pages speculative:", "Pages purgeable:"]
            pages = 0
            for line in vm.splitlines():
                if any(t in line for t in targets):
                    m = re.search(r"\d+", line)
                    if m:
                        pages += int(m.group())
            return (pages * page_size) // (1024 * 1024)
    except Exception as e:
        print(f"{WARN} Could not read available RAM: {e}")
    return None


def get_browser_ram(browser_proc_name):
    """Returns RAM used by browser processes (in MB)."""
    try:
        if sys.platform.startswith("win"):
            cmd = [
                "powershell", "-NoProfile", "-Command",
                f"(Get-Process {browser_proc_name} -ErrorAction SilentlyContinue | Measure-Object WorkingSet -Sum).Sum"
            ]
            result = subprocess.check_output(cmd, text=True).strip()
            return int(result) // (1024 * 1024) if result else 0
        else:
            output = subprocess.check_output(["ps", "-A", "-o", "rss,comm"], text=True)
            total_kb = 0
            for line in output.splitlines():
                parts = line.split(maxsplit=1)
                if len(parts) < 2:
                    continue
                rss, cmd_name = parts[0], parts[1].lower()
                if browser_proc_name.lower() in cmd_name:
                    try:
                        total_kb += int(rss)
                    except ValueError:
                        pass
            return total_kb // 1024
    except Exception as e:
        print(f"{WARN} Could not read browser RAM: {e}")
    return 0


def get_cpu_usage():
    """Returns current CPU load as a percentage."""
    try:
        if sys.platform.startswith("win"):
            cmd = [
                "powershell", "-NoProfile", "-Command",
                "Get-CimInstance Win32_Processor | Measure-Object -property LoadPercentage -Average | Select-Object -ExpandProperty Average"
            ]
            result = subprocess.check_output(cmd, text=True).strip()
            return float(result) if result else 0.0
        elif sys.platform.startswith("darwin"):
            out = subprocess.check_output(["top", "-l", "2", "-n", "0"], text=True)
            for line in out.splitlines():
                if line.startswith("CPU usage:"):
                    parts = line.split()
                    for i, p in enumerate(parts):
                        if "idle" in p:
                            return round(100.0 - float(parts[i - 1].replace("%", "")), 1)
        elif sys.platform.startswith("linux"):
            def _read():
                with open("/proc/stat") as f:
                    p = f.readline().split()
                vals = list(map(int, p[1:]))
                idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
                return sum(vals), idle
            t1, i1 = _read()
            time.sleep(0.1)
            t2, i2 = _read()
            dt = t2 - t1
            return round(100.0 * (1 - (i2 - i1) / dt), 1) if dt else 0.0
    except Exception as e:
        print(f"{WARN} Could not read CPU usage: {e}")
    return 0.0


def animated_bar(duration):
    """Displays a simple animated progress bar for a given duration."""
    steps = max(1, int(duration * 10))
    bar_len = 30
    for i in range(steps + 1):
        pct = i / steps
        filled = int(bar_len * pct)
        bar = "█" * filled + "-" * (bar_len - filled)
        print(f"\r{INDENT}-> Waiting for tabs to render: [{bar}] {int(pct * 100)}%", end="", flush=True)
        time.sleep(0.1)
    print()


def archive_log(path):
    """Moves a log file into a dated archive subfolder."""
    p = Path(path)
    if not p.exists():
        return
    log_dir = BASE_DIR / "logs" / datetime.now().strftime("%Y-%m-%d")
    log_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%H%M%S")
    shutil.move(p, log_dir / f"{p.stem}_{ts}{p.suffix}")


def validate_url(url):
    """Returns True if the URL has a valid http/https scheme and netloc."""
    try:
        r = urlparse(url.strip())
        return r.scheme in ("http", "https") and bool(r.netloc)
    except ValueError:
        return False


def bust_cache(url):
    """Appends a random query param to prevent browser caching."""
    parsed = urlparse(url)
    q = parsed.query
    param = f"nocache={random.randint(1, 999999)}"
    new_q = f"{q}&{param}" if q else param
    parts = list(parsed)
    parts[4] = new_q
    return urlunparse(parts)


def color_bool(state):
    return f"{GREEN}ON{RESET}" if state else f"{RED}OFF{RESET}"


def get_valid_int(prompt, current, lo, hi):
    print(f"\n{YELLOW}[Current: {current}]{RESET}")
    raw = input(f"{prompt} (ENTER to keep): ").strip()
    if not raw:
        return current
    try:
        v = int(raw)
        if lo <= v <= hi:
            return v
        print(f"{WARN} Must be between {lo} and {hi}.")
    except ValueError:
        print(f"{WARN} Invalid input.")
    return current


def get_valid_float(prompt, current, lo, hi):
    print(f"\n{YELLOW}[Current: {current}]{RESET}")
    raw = input(f"{prompt} (ENTER to keep): ").strip()
    if not raw:
        return current
    try:
        v = float(raw)
        if lo <= v <= hi:
            return v
        print(f"{WARN} Must be between {lo} and {hi}.")
    except ValueError:
        print(f"{WARN} Invalid input.")
    return current

# ==========================================
# BROWSER DETECTION
# ==========================================

def detect_default_browser():
    """
    Detects the system default browser (Chromium-based only).
    Returns (exec_path, proc_name, private_flag, Platform).
    Supported: Chrome, Chromium, Edge, Brave.
    """

    # Chromium-based browser registry: (identifier_keyword, exe_paths, proc_name, private_flag)
    WIN_BROWSERS = [
        ("chrome", [
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        ], "chrome", "--incognito"),
        ("msedge", [
            os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        ], "msedge", "--inprivate"),
        ("brave", [
            os.path.expandvars(r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe"),
            os.path.expandvars(r"%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe"),
        ], "brave", "--incognito"),
    ]

    LINUX_BROWSERS = [
        ("chrome",   ["google-chrome", "google-chrome-stable"], "chrome",   "--incognito"),
        ("chromium", ["chromium", "chromium-browser"],          "chromium", "--incognito"),
        ("brave",    ["brave", "brave-browser"],                "brave",    "--incognito"),
        ("edge",     ["microsoft-edge", "microsoft-edge-stable"], "msedge", "--inprivate"),
        ("msedge",   ["microsoft-edge", "microsoft-edge-stable"], "msedge", "--inprivate"),
    ]

    MAC_BROWSERS = [
        ("com.google.chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",       "chrome",   "--incognito"),
        ("com.brave.browser", "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",       "brave",    "--incognito"),
        ("com.microsoft.edgemac", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge", "msedge",   "--inprivate"),
        ("org.chromium.chromium", "/Applications/Chromium.app/Contents/MacOS/Chromium",             "chromium", "--incognito"),
    ]

    # ------------------------------------------------------------------
    if sys.platform.startswith("win"):
        platform = Platform.WIN
        try:
            import winreg  # type: ignore
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
            ) as key:
                prog_id = winreg.QueryValueEx(key, "ProgId")[0].lower()
        except Exception:
            prog_id = ""

        # Match registry ProgId against known Chromium browsers
        for keyword, paths, proc, flag in WIN_BROWSERS:
            if keyword in prog_id:
                exe = next((p for p in paths if Path(p).exists()), shutil.which(keyword))
                if exe:
                    return exe, proc, flag, platform

        # Fallback: probe PATH for any Chromium browser
        for _, _, proc, flag in WIN_BROWSERS:
            found = shutil.which(proc)
            if found:
                return found, proc, flag, platform

        print(f"{WARN} No supported Chromium-based browser found. Please install Chrome, Edge, or Brave.")
        sys.exit(1)

    # ------------------------------------------------------------------
    elif sys.platform.startswith("linux"):
        platform = Platform.LINUX
        try:
            desktop_file = subprocess.check_output(
                ["xdg-settings", "get", "default-web-browser"], text=True
            ).strip().lower()
        except Exception:
            desktop_file = ""

        for keyword, bins, proc, flag in LINUX_BROWSERS:
            if keyword in desktop_file:
                exe = next((shutil.which(b) for b in bins if shutil.which(b)), None)
                if exe:
                    return exe, proc, flag, platform

        # Fallback: probe PATH
        for _, bins, proc, flag in LINUX_BROWSERS:
            exe = next((shutil.which(b) for b in bins if shutil.which(b)), None)
            if exe:
                return exe, proc, flag, platform

        print(f"{WARN} No supported Chromium-based browser found in PATH.")
        sys.exit(1)

    # ------------------------------------------------------------------
    elif sys.platform.startswith("darwin"):
        platform = Platform.MAC

        # Use lsappinfo to get the bundle ID of the default https handler —
        # this is the correct macOS API, far more reliable than parsing plist dumps.
        bundle_id = ""
        try:
            # Step 1: get the default handler app name for https
            handler = subprocess.check_output(
                ["lsappinfo", "find", "--default", "--role=viewer", "--url=https://example.com"],
                text=True, stderr=subprocess.DEVNULL
            ).strip()
            # Step 2: extract the bundle ID from its info block
            if handler:
                info = subprocess.check_output(
                    ["lsappinfo", "info", "-only", "bundleid", handler],
                    text=True, stderr=subprocess.DEVNULL
                )
                # Output looks like: "bundleid" = "com.google.Chrome"
                m = re.search(r'"bundleid"\s*=\s*"([^"]+)"', info, re.IGNORECASE)
                if m:
                    bundle_id = m.group(1).lower()
        except Exception:
            pass

        # Match bundle ID against known Chromium browsers
        for b_id, app_path, proc, flag in MAC_BROWSERS:
            if b_id in bundle_id:
                if Path(app_path).exists():
                    return app_path, proc, flag, platform
                # App moved or renamed — try shutil
                found = shutil.which(proc)
                if found:
                    return found, proc, flag, platform

        # Fallback: check which .app bundles are physically installed
        for _, app_path, proc, flag in MAC_BROWSERS:
            if Path(app_path).exists():
                return app_path, proc, flag, platform

        print(f"{WARN} No supported Chromium-based browser found. Please install Chrome, Edge, or Brave.")
        sys.exit(1)

    # ------------------------------------------------------------------
    else:
        print(f"{WARN} Unsupported OS. Exiting.")
        sys.exit(1)

# ==========================================
# BROWSER MANAGER
# ==========================================

class BrowserManager:
    def __init__(self, use_private=True):
        self.windows  = []
        self.blasts   = []
        self.log_file = BASE_DIR / "btst_metrics.txt"
        self.csv_file = BASE_DIR / "btst_benchmarks.csv"

        archive_log(self.log_file)
        archive_log(self.csv_file)

        # Detect default browser
        self.browser_bin, self.browser_proc, self.private_flag, self.current_os = detect_default_browser()
        print(f"{OK} Detected browser: {CYAN}{Path(self.browser_bin).name}{RESET} ({self.current_os.value})")

        # Settings
        self.use_private       = use_private
        self.disable_gpu       = False
        self.show_metrics      = True
        self.play_alerts       = True
        self.wait_mode         = "auto"
        self.use_safety_cutoff = False
        self.thread_pct        = DEFAULT_THREAD_PCT
        self.log_granularity   = DEFAULT_LOG_GRANULARITY
        self.auto_split        = DEFAULT_AUTO_SPLIT
        self.max_tabs          = DEFAULT_MAX_TABS
        self.min_ram_mb        = DEFAULT_RAM_THRESHOLD
        self.chunk_size        = DEFAULT_CHUNK_SIZE
        self.cooldown          = DEFAULT_COOLDOWN
        self.cache_bust        = DEFAULT_CACHE_BUST

        self.peak_browser_ram     = 0
        self.milestone_urls       = {}
        self.triggered_milestones = set()
        self.active_urls          = []

        print(self._load_presets())

        self.total_ram    = get_total_ram()
        self.logical_cores = os.cpu_count() or 4
        self._build_cmd()

    # ------------------------------------------
    def _build_cmd(self):
        """Build the base Chromium launch command."""
        self.cmd_base = [
            self.browser_bin,
            "--test-type",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=HighEfficiencyMode",
            "--disable-site-isolation-trials",
            "--disable-backgrounding-occluded-windows",
            "--disable-background-timer-throttling",
            f"--renderer-process-limit={self.allocated_renderers}",
        ]
        if self.disable_gpu:
            self.cmd_base.append("--disable-gpu")
        if self.use_private:
            self.cmd_base.append(self.private_flag)

    @property
    def allocated_renderers(self):
        return max(1, int(self.logical_cores * (self.thread_pct / 100)))

    # ------------------------------------------
    def _load_presets(self):
        self.milestone_urls = dict(DEFAULT_MILESTONE_URLS)

        if CUSTOM_URL_FILE.exists():
            try:
                with open(CUSTOM_URL_FILE, encoding="utf-8") as f:
                    urls = []
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        # Milestone format: "500: https://..."
                        if ":" in line and line.split(":", 1)[0].strip().isdigit():
                            parts = line.split(":", 1)
                            num = int(parts[0].strip())
                            url = parts[1].strip().strip('"\'')
                            if validate_url(url):
                                self.milestone_urls[num] = url
                            continue
                        if validate_url(line):
                            urls.append(line)
                        else:
                            print(f"{WARN} Skipped invalid URL: {line}")
                if urls:
                    self.active_urls = urls
                    return f"{OK} Loaded {len(urls)} URLs from '{CUSTOM_URL_FILE}'."
                else:
                    self.active_urls = DEFAULT_URLS
                    return f"{WARN} File found but no valid URLs. Using defaults."
            except Exception as e:
                return f"{WARN} Could not read URL file: {e}"

        self.active_urls = DEFAULT_URLS
        try:
            with open(CUSTOM_URL_FILE, "w", encoding="utf-8") as f:
                f.write("# ==========================================\n")
                f.write("# BTST - CUSTOM URLs\n")
                f.write("# ==========================================\n")
                f.write("# One URL per line. Lines starting with '#' are ignored.\n\n")
                for url in DEFAULT_URLS:
                    f.write(f"{url}\n")
                f.write("\n### Milestone Easter Eggs ###\n")
                f.write("# Format: tab_count: https://url.com\n")
            return f"{NOTE} Generated '{CUSTOM_URL_FILE}'. Using default URLs."
        except Exception as e:
            return f"{NOTE} Using default URLs. (Could not write file: {e})"

    # ------------------------------------------
    def _run_cmd(self, args):
        try:
            subprocess.Popen(self.cmd_base + args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            print(f"{WARN} Failed to launch browser: {e}")

    # ------------------------------------------
    def _is_safe_to_open(self):
        if not self.use_safety_cutoff:
            return True
        free = get_available_ram()
        if free is None:
            return True
        if free < self.min_ram_mb:
            if self.play_alerts:
                print("\a")
            print(f"\n{WARN} Safety cutoff: only {free:,} MB free (threshold: {self.min_ram_mb} MB).")
            return False
        return True

    # ------------------------------------------
    def _dispatch_tabs(self, num_tabs, force_new_window=False):
        if self.cache_bust:
            tab_queue = [bust_cache(random.choice(self.active_urls)) for _ in range(num_tabs)]
        else:
            tab_queue = random.choices(self.active_urls, k=num_tabs)

        initial_tabs = sum(len(w["urls"]) for w in self.windows)
        end_tabs     = initial_tabs + num_tabs

        # Inject milestone URLs
        pending_milestones = {}
        for ms, ms_url in sorted(self.milestone_urls.items()):
            if initial_tabs < ms <= end_tabs and ms not in self.triggered_milestones:
                idx = ms - initial_tabs - 1
                tab_queue[idx] = ms_url
                pending_milestones[idx] = ms

        action = "blast" if force_new_window else "inject"
        print(f"\n{NOTE} Preparing to {action} {num_tabs} tabs...")

        original_ram = get_browser_ram(self.browser_proc)
        tabs_opened  = 0
        is_first     = force_new_window

        granularity_points = [round(i / self.log_granularity, 2) for i in range(1, self.log_granularity)]
        next_point_idx     = 0

        try:
            while tab_queue:
                if not self._is_safe_to_open():
                    print(f"\n{WARN} Stopping. {tabs_opened} tabs were opened.")
                    if tabs_opened > 0:
                        self._log_csv(tabs_opened / num_tabs)
                    break

                if is_first:
                    space = self.max_tabs if self.auto_split else float("inf")
                elif self.auto_split and self.windows:
                    space = self.max_tabs - len(self.windows[-1]["urls"])
                    if space <= 0:
                        space = self.max_tabs
                else:
                    space = len(tab_queue)

                take = min(self.chunk_size, space, len(tab_queue))
                chunk    = tab_queue[:take]
                tab_queue = tab_queue[take:]

                needs_new = is_first or (
                    self.auto_split and (not self.windows or len(self.windows[-1]["urls"]) >= self.max_tabs)
                )

                if needs_new:
                    self._run_cmd(["--new-window"] + chunk)
                    self.windows.append({"urls": chunk})
                else:
                    self._run_cmd(chunk)
                    self.windows[-1]["urls"].extend(chunk)

                is_first = False
                time.sleep(self.cooldown)
                tabs_opened += len(chunk)

                progress = tabs_opened / num_tabs
                while next_point_idx < len(granularity_points) and progress >= granularity_points[next_point_idx]:
                    self._log_csv(granularity_points[next_point_idx])
                    next_point_idx += 1

                if self.show_metrics:
                    print(f"\r{INDENT}-> Opened: [ {tabs_opened} / {num_tabs} ]...", end="", flush=True)

        except KeyboardInterrupt:
            print(f"\n{WARN} Aborted by user. {tabs_opened} tabs opened.")
            if tabs_opened > 0:
                print(f"{INDENT}-> Skipping render wait.")
        else:
            if tabs_opened > 0:
                self._wait_for_render(tabs_opened)
        finally:
            for idx, ms in pending_milestones.items():
                if idx < tabs_opened:
                    self.triggered_milestones.add(ms)

        if tabs_opened > 0:
            self._print_metrics(original_ram, tabs_opened, force_new_window)
        else:
            print(f"\n{WARN} No tabs opened. Nothing to log.")

    # ------------------------------------------
    def create_window(self, num_tabs):
        self._dispatch_tabs(num_tabs, force_new_window=True)

    def add_tabs(self, num_tabs):
        if not self.windows:
            print(f"\n{WARN} No active window tracked. Creating a new one.")
            self.create_window(num_tabs)
            return
        self._dispatch_tabs(num_tabs, force_new_window=False)

    # ------------------------------------------
    def kill_browser(self):
        print(f"\n{WARN} Killing all browser processes...")
        try:
            if self.current_os == Platform.WIN:
                subprocess.run(
                    ["taskkill", "/F", "/IM", f"{self.browser_proc}.exe", "/T"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
            else:
                subprocess.run(
                    ["killall", self.browser_proc],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
        except Exception as e:
            print(f"{WARN} Kill failed: {e}")
        self.windows = []
        self.blasts  = []
        self.peak_browser_ram     = 0
        self.triggered_milestones = set()
        print(f"{INDENT}{OK} Browser killed.\n")

    # ------------------------------------------
    def _wait_for_render(self, num_tabs):
        if self.wait_mode == "auto":
            duration = max(0.5, 1.5 * math.sqrt(min(num_tabs, self.chunk_size)))
            animated_bar(duration)
        else:
            print()
            input(f"{INDENT}-> Press ENTER once all tabs have finished loading...")

    # ------------------------------------------
    def _log_csv(self, progress_pct):
        b_ram   = get_browser_ram(self.browser_proc)
        a_ram   = get_available_ram()
        cpu_val = get_cpu_usage()

        if b_ram > self.peak_browser_ram:
            self.peak_browser_ram = b_ram

        total_tabs      = sum(len(w["urls"]) for w in self.windows)
        blast_id        = len(self.blasts) + 1
        file_exists     = self.csv_file.is_file()

        try:
            with open(self.csv_file, "a", encoding="utf-8") as f:
                if not file_exists:
                    f.write("Timestamp,Blast_ID,Phase,Total_Tabs,Browser_RAM_MB,Available_RAM_MB,CPU_Pct\n")
                ts    = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                phase = f"{int(progress_pct * 100)}%"
                f.write(f"{ts},{blast_id},{phase},{total_tabs},{b_ram},{a_ram if a_ram is not None else 'NaN'},{cpu_val}\n")
        except IOError:
            pass

    # ------------------------------------------
    def _update_log(self, avail_ram=None, b_ram=None):
        total_tabs    = sum(len(w["urls"]) for w in self.windows)
        total_windows = len(self.windows)
        cpu_val       = get_cpu_usage()
        avail         = avail_ram if avail_ram is not None else get_available_ram()
        browser_ram   = b_ram if b_ram is not None else get_browser_ram(self.browser_proc)

        if browser_ram > self.peak_browser_ram:
            self.peak_browser_ram = browser_ram

        def fmt(v):
            if v is None:
                return "N/A"
            return f"{v:,}" if v > 0 else "Error"

        try:
            with open(self.log_file, "w") as f:
                f.write("========================================\n")
                f.write(" BTST - BROWSER RAM USAGE REPORT\n")
                f.write("========================================\n")
                f.write(f"Updated       : {datetime.now().strftime('%Y-%m-%d %I:%M:%S %p')}\n")
                f.write(f"System RAM    : {fmt(avail)} MB free / {fmt(self.total_ram)} MB total\n")
                f.write(f"Browser RAM   : {fmt(browser_ram)} MB\n")
                f.write(f"Total Blasts  : {len(self.blasts)}\n")
                f.write(f"Total Windows : {total_windows}\n")
                f.write(f"Total Tabs    : {total_tabs}\n")
                f.write("----------------------------------------\n")
                for i, blast in enumerate(self.blasts):
                    kind = "NEW WINDOW" if blast["type"] == "new" else "INJECT"
                    f.write(f"Blast {i+1} [{kind}]: {blast['tabs']} tabs [Δ RAM: {blast['ram_delta']:,} MB]\n")
        except IOError as e:
            print(f"\n{WARN} Log write error: {e}")

        return cpu_val

    # ------------------------------------------
    def _print_metrics(self, original_ram, num_tabs, is_new_window):
        b_ram   = get_browser_ram(self.browser_proc)
        a_ram   = get_available_ram()
        delta   = b_ram - original_ram
        trend   = "grew by" if delta >= 0 else "reclaimed"

        self.blasts.append({
            "type":      "new" if is_new_window else "inject",
            "tabs":      num_tabs,
            "ram_delta": delta,
        })

        cpu_val = self._update_log(a_ram, b_ram)

        if self.play_alerts:
            print("\a")

        if is_new_window:
            print(f"{OK} New window opened with {num_tabs} tabs.")
        else:
            print(f"{OK} Injected {num_tabs} tabs into the active window.")

        self._log_csv(1.0)

        if self.show_metrics:
            def fmt(v):
                return f"{v:,}" if v is not None and v > 0 else "N/A"
            print(f"{INDENT}-> Browser RAM {trend} {abs(delta):,} MB.")
            print(f"{INDENT}-> Total browser RAM: {fmt(b_ram)} MB.")
            print(f"{INDENT}-> System Memory: {fmt(a_ram)} MB free / {fmt(self.total_ram)} MB total.")
            print(f"{INDENT}-> CPU Load: {cpu_val}%")
        else:
            print(f"{INDENT}-> Metrics hidden. Use option 4 to view.")

    # ------------------------------------------
    def reset_to_defaults(self):
        needs_restart = (
            self.disable_gpu is not False or
            self.thread_pct != DEFAULT_THREAD_PCT
        )
        if needs_restart:
            confirm = input(f"\n{WARN} Resetting will restart the browser. Proceed? (y/N): ")
            if confirm.strip().lower() != "y":
                return f"{OK} Reset cancelled."
            self.kill_browser()
            self.disable_gpu = False
            self.thread_pct  = DEFAULT_THREAD_PCT
            self._build_cmd()

        self.show_metrics    = True
        self.play_alerts     = True
        self.wait_mode       = "auto"
        self.use_safety_cutoff = False
        self.chunk_size      = DEFAULT_CHUNK_SIZE
        self.cooldown        = DEFAULT_COOLDOWN
        self.min_ram_mb      = DEFAULT_RAM_THRESHOLD
        self.log_granularity = DEFAULT_LOG_GRANULARITY
        self.auto_split      = DEFAULT_AUTO_SPLIT
        self.max_tabs        = DEFAULT_MAX_TABS
        self.cache_bust      = DEFAULT_CACHE_BUST

        return f"{OK} Reset to defaults."

# ==========================================
# DISPLAY HELPERS
# ==========================================

def show_metrics(manager):
    cur_ram = get_browser_ram(manager.browser_proc)
    cur_cpu = get_cpu_usage()

    if cur_ram > manager.peak_browser_ram:
        manager.peak_browser_ram = cur_ram

    peak_str = f"{manager.peak_browser_ram:,} MB" if manager.peak_browser_ram > 0 else "No data yet."

    print(f"\n--- SYSTEM SNAPSHOT [{datetime.now().strftime('%I:%M:%S %p')}] ---")
    print(f"Peak Browser RAM : {peak_str}")
    print(f"Current RAM Use  : {cur_ram:,} MB")
    print(f"CPU Load         : {cur_cpu}%")

    if manager.log_file.exists():
        print("\n--- LAST LOGGED REPORT ---")
        try:
            print(manager.log_file.read_text())
        except IOError as e:
            print(f"{WARN} Could not read log: {e}")
    else:
        print(f"\n{WARN} No log file found yet.")


def settings_menu(manager):
    feedback = ""

    while True:
        metrics_s = color_bool(manager.show_metrics)
        alerts_s  = color_bool(manager.play_alerts)
        mode_s    = f"{GREEN}AUTO{RESET}" if manager.wait_mode == "auto" else f"{RED}MANUAL{RESET}"
        cutoff_s  = color_bool(manager.use_safety_cutoff)
        split_s   = color_bool(manager.auto_split)
        private_s = color_bool(manager.use_private)
        gpu_s     = color_bool(not manager.disable_gpu)
        cache_s   = color_bool(manager.cache_bust)

        split_c  = RESET if manager.auto_split else GRAY
        cutoff_c = RESET if manager.use_safety_cutoff else GRAY

        print("\n" + "-" * 10 + " Configuration " + "-" * 33)
        print(f"1.  Toggle Terminal Metrics             | {metrics_s}")
        print(f"2.  Toggle Audio Alerts                 | {alerts_s}")
        print(f"3.  Toggle Loading Mode                 | {mode_s}")
        print(f"4.  Toggle Cache Busting                | {cache_s}")
        print(f"5.  Toggle Auto-Split Windows           | {split_s}")
        print(f"6.  Toggle Safety Cutoff                | {cutoff_s}")
        print(f"7.  Toggle Private/Incognito Mode       | {private_s}")
        print(f"8.  Toggle Hardware Acceleration        | {gpu_s}")
        print("-" * 40 + "|" + "-" * 17)
        print(f"9.  Change Chunk Size                   | {manager.chunk_size} tabs")
        print(f"10. Change Cooldown Between Chunks      | {manager.cooldown}s")
        print(f"{split_c}11. Change Max Tabs Per Window          | {manager.max_tabs} tabs{RESET}")
        print(f"{cutoff_c}12. Change RAM Safety Threshold         | {manager.min_ram_mb} MB{RESET}")
        print(f"13. Change Thread Allocation %          | {manager.thread_pct}% | {manager.allocated_renderers} threads")
        print(f"14. Change Logging Granularity          | {manager.log_granularity} interval(s) per blast")
        print("-" * 40 + "|" + "-" * 17)
        print("15. Reload Custom URLs File             |")
        print("16. Reset to Defaults                   |")
        print("-" * 58)
        print("0.  Go Back\n")

        if feedback:
            print(feedback)
            feedback = ""

        choice = input("Select (1-16) or 0 to go back: ").strip()

        if   choice == "1":
            manager.show_metrics = not manager.show_metrics
            feedback = f"{OK} Terminal metrics {color_bool(manager.show_metrics)}."
        elif choice == "2":
            manager.play_alerts = not manager.play_alerts
            feedback = f"{OK} Audio alerts {color_bool(manager.play_alerts)}."
        elif choice == "3":
            manager.wait_mode = "manual" if manager.wait_mode == "auto" else "auto"
            feedback = f"{OK} Loading mode set to {f'{GREEN}AUTO{RESET}' if manager.wait_mode == 'auto' else f'{RED}MANUAL{RESET}'}."
        elif choice == "4":
            manager.cache_bust = not manager.cache_bust
            feedback = f"{OK} Cache busting {color_bool(manager.cache_bust)}."
        elif choice == "5":
            manager.auto_split = not manager.auto_split
            feedback = f"{OK} Auto-split windows {color_bool(manager.auto_split)}."
        elif choice == "6":
            manager.use_safety_cutoff = not manager.use_safety_cutoff
            feedback = f"{OK} Safety cutoff {color_bool(manager.use_safety_cutoff)}."
        elif choice == "7":
            c = input(f"{WARN} Toggling private mode will restart the browser. Proceed? (y/N): ")
            if c.lower() == "y":
                manager.kill_browser()
                manager.use_private = not manager.use_private
                manager._build_cmd()
                feedback = f"{OK} Private mode {color_bool(manager.use_private)}."
            else:
                feedback = f"{OK} No change."
        elif choice == "8":
            c = input(f"{WARN} Toggling GPU acceleration will restart the browser. Proceed? (y/N): ")
            if c.lower() == "y":
                manager.kill_browser()
                manager.disable_gpu = not manager.disable_gpu
                manager._build_cmd()
                feedback = f"{OK} Hardware acceleration {color_bool(not manager.disable_gpu)}."
            else:
                feedback = f"{OK} No change."
        elif choice == "9":
            manager.chunk_size = get_valid_int("Chunk size (1-1000 tabs)", manager.chunk_size, 1, 1000)
            feedback = f"{OK} Chunk size set to {manager.chunk_size}."
        elif choice == "10":
            manager.cooldown = get_valid_float("Cooldown (0.0-60.0s)", manager.cooldown, 0.0, 60.0)
            feedback = f"{OK} Cooldown set to {manager.cooldown}s."
        elif choice == "11":
            manager.max_tabs = get_valid_int("Max tabs per window (5-5000)", manager.max_tabs, 5, 5000)
            feedback = f"{OK} Max tabs per window set to {manager.max_tabs}."
        elif choice == "12":
            manager.min_ram_mb = get_valid_int("RAM threshold in MB (100-5000)", manager.min_ram_mb, 100, 5000)
            feedback = f"{OK} RAM threshold set to {manager.min_ram_mb} MB."
        elif choice == "13":
            c = input(f"{WARN} Adjusting threads will restart the browser. Proceed? (y/N): ")
            if c.lower() == "y":
                manager.kill_browser()
                manager.thread_pct = get_valid_int("Thread allocation % (1-100)", manager.thread_pct, 1, 100)
                manager._build_cmd()
                feedback = f"{OK} Thread allocation set to {manager.thread_pct}% ({manager.allocated_renderers} threads)."
            else:
                feedback = f"{OK} No change."
        elif choice == "14":
            manager.log_granularity = get_valid_int("Logging granularity (1-5)", manager.log_granularity, 1, 5)
            feedback = f"{OK} Logging granularity set to {manager.log_granularity}."
        elif choice == "15":
            feedback = manager._load_presets()
        elif choice == "16":
            feedback = manager.reset_to_defaults()
        elif choice == "0":
            break
        else:
            feedback = f"{WARN} Invalid choice."

# ==========================================
# MAIN
# ==========================================

def main():
    print(f"\n{CYAN}" + "=" * 42 + f"{RESET}")
    print(f"{CYAN}    BROWSER TAB STRESS TESTER (BTST)    {RESET}")
    print(f"{CYAN}" + "=" * 42 + f"{RESET}")
    print("It is recommended to run in private/incognito mode.\n")

    ans = input(f"{WARN} Open in private/incognito mode? (Y/n): ").strip().lower()
    use_private = ans != "n"
    mode_str = "private/incognito" if use_private else "normal profile"
    print(f"{INDENT}-> Browser will open in {mode_str} mode.")
    time.sleep(1)

    manager = BrowserManager(use_private)

    try:
        while True:
            print(f"\n{CYAN}" + "=" * 42 + f"{RESET}")
            print(f"{CYAN}   HOW MANY TABS CAN YOUR SYSTEM OPEN?  {RESET}")
            print(f"{CYAN}" + "=" * 42 + f"{RESET}")
            print("1. Open a NEW browser window")
            print("2. Add tabs to the active window")
            print("3. Kill ALL browser processes")
            print("4. View Metrics")
            print("5. Settings")
            print("-" * 42)
            print("0. Exit")

            choice = input("\nSelect (1-5) or 0 to exit: ").strip()

            if choice in ("1", "2"):
                try:
                    num = int(input("How many tabs? "))
                    if num > 500:
                        confirm = input(f"{WARN} Open {num} tabs? This may stress your system. (y/N): ")
                        if confirm.strip().lower() != "y":
                            print(f"{INDENT}{OK} Cancelled.")
                            continue
                    if num > 0:
                        if choice == "1":
                            manager.create_window(num)
                        else:
                            manager.add_tabs(num)
                    else:
                        print("Enter a number greater than 0.")
                except ValueError:
                    print(f"{WARN} Invalid input. Enter a number.")

            elif choice == "3":
                confirm = input(f"{WARN} Kill ALL browser windows? (y/N): ")
                if confirm.lower() == "y":
                    manager.kill_browser()
                else:
                    print(f"{INDENT}{OK} Cancelled.")

            elif choice == "4":
                show_metrics(manager)

            elif choice == "5":
                settings_menu(manager)

            elif choice == "0":
                print("\nExiting.")
                break

            else:
                print(f"\n{WARN} Invalid choice.")

    except KeyboardInterrupt:
        print(f"\n{WARN} Interrupted by user.")
    finally:
        print("Archiving session logs...")
        archive_log(manager.log_file)
        archive_log(manager.csv_file)
        kill = input(f"{WARN} Kill all browser processes before exit? (y/N): ")
        if kill.lower() == "y":
            manager.kill_browser()
        else:
            print("Browser left open. Goodbye.")


if __name__ == "__main__":
    os.system("cls" if os.name == "nt" else "clear")
    main()
