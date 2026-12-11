"""Collect Windows power diagnostics using the built-in powercfg tool."""
import subprocess
import sys
from pathlib import Path


def is_admin() -> bool:
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _run(cmd: list[str]) -> None:
    print(">", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    # powercfg /energy exits non-zero when it finds problems, so we check
    # for the output file instead of trusting the exit code.
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.stderr.strip():
        print(result.stderr.strip())


def collect(out_dir: Path, energy_seconds: int = 60) -> None:
    if sys.platform != "win32":
        raise SystemExit("'collect' must be run on Windows (it uses powercfg).")

    out_dir.mkdir(parents=True, exist_ok=True)

    battery_xml = out_dir / "battery-report.xml"
    _run(["powercfg", "/batteryreport", "/xml", "/output", str(battery_xml)])
    _run(["powercfg", "/batteryreport", "/output", str(out_dir / "battery-report.html")])

    if is_admin():
        print(f"Running energy trace for {energy_seconds}s - keep the laptop idle...")
        _run(["powercfg", "/energy", "/duration", str(energy_seconds),
              "/output", str(out_dir / "energy-report.html")])
    else:
        print("Skipping energy report: re-run this command in an Administrator terminal.")

    for name in ["battery-report.xml", "battery-report.html", "energy-report.html"]:
        path = out_dir / name
        print(f"  {'OK     ' if path.exists() else 'MISSING'} {path}")
