"""Sample per-process CPU/memory and battery state into CSV files."""
import csv
import sys
import time
from datetime import datetime
from pathlib import Path

import psutil

PROCESS_FIELDS = ["timestamp", "pid", "name", "cpu_percent", "rss_mb", "sample_seconds"]
SYSTEM_FIELDS = ["timestamp", "battery_percent", "plugged_in", "system_cpu_percent",
                 "user_idle_seconds", "sample_seconds"]
SKIP_NAMES = {"System Idle Process", "Idle"}


def user_idle_seconds() -> float | None:
    """Seconds since the last keyboard/mouse input (Windows only, via GetLastInputInfo)."""
    if sys.platform != "win32":
        return None
    import ctypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    ctypes.windll.kernel32.GetTickCount.restype = ctypes.c_uint
    now = ctypes.windll.kernel32.GetTickCount()
    return ((now - info.dwTime) & 0xFFFFFFFF) / 1000.0


def log(out_dir: Path, minutes: float, interval: float) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    n_cpu = psutil.cpu_count() or 1

    # Prime the CPU counters: the first cpu_percent() call always returns 0.
    psutil.cpu_percent(None)
    for p in psutil.process_iter():
        try:
            p.cpu_percent(None)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    proc_path = out_dir / "process_samples.csv"
    sys_path = out_dir / "system_samples.csv"
    new_files = not proc_path.exists()

    with open(proc_path, "a", newline="") as pf, open(sys_path, "a", newline="") as sf:
        pw = csv.DictWriter(pf, PROCESS_FIELDS)
        sw = csv.DictWriter(sf, SYSTEM_FIELDS)
        if new_files:
            pw.writeheader()
            sw.writeheader()

        end = time.time() + minutes * 60
        last = time.time()
        samples = 0
        print(f"Logging every {interval}s for {minutes} min. Press Ctrl+C to stop early.")
        try:
            while time.time() < end:
                time.sleep(interval)
                now = time.time()
                elapsed = now - last
                last = now
                ts = datetime.now().isoformat(timespec="seconds")

                battery = psutil.sensors_battery()
                sw.writerow({
                    "timestamp": ts,
                    "battery_percent": battery.percent if battery else "",
                    "plugged_in": int(battery.power_plugged) if battery else "",
                    "system_cpu_percent": psutil.cpu_percent(None),
                    "user_idle_seconds": user_idle_seconds() or "",
                    "sample_seconds": round(elapsed, 2),
                })

                for p in psutil.process_iter():
                    try:
                        if p.pid == 0:
                            continue
                        name = p.name()
                        if name in SKIP_NAMES:
                            continue
                        cpu = p.cpu_percent(None) / n_cpu  # % of whole machine
                        if cpu <= 0:
                            continue  # keep files small; zero rows add nothing
                        pw.writerow({
                            "timestamp": ts, "pid": p.pid, "name": name,
                            "cpu_percent": round(cpu, 2),
                            "rss_mb": round(p.memory_info().rss / 1e6, 1),
                            "sample_seconds": round(elapsed, 2),
                        })
                    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                        continue

                pf.flush()
                sf.flush()
                samples += 1
                if samples % 60 == 0:
                    print(f"  {samples} samples logged")
        except KeyboardInterrupt:
            print("\nStopped early.")

    print(f"Done: {samples} samples -> {proc_path}, {sys_path}")
