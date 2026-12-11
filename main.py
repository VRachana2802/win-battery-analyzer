"""Windows Battery & Performance Analyzer.

Usage:
    python main.py collect               # powercfg reports (run as Administrator for energy report)
    python main.py log --minutes 120     # sample per-process CPU + battery
    python main.py analyze               # build charts + output/report.md
"""
import argparse
from pathlib import Path

from analyzer.collect import collect
from analyzer.report import build


def main() -> None:
    parser = argparse.ArgumentParser(description="Windows Battery & Performance Analyzer")
    parser.add_argument("--data", type=Path, default=Path("data"), help="folder for raw data")
    sub = parser.add_subparsers(dest="command", required=True)

    c = sub.add_parser("collect", help="run powercfg battery and energy reports")
    c.add_argument("--energy-seconds", type=int, default=60)

    l = sub.add_parser("log", help="log per-process CPU/memory and battery state")
    l.add_argument("--minutes", type=float, default=60)
    l.add_argument("--interval", type=float, default=5, help="seconds between samples")

    a = sub.add_parser("analyze", help="generate charts and report")
    a.add_argument("--out", type=Path, default=Path("output"))

    args = parser.parse_args()
    if args.command == "collect":
        collect(args.data, args.energy_seconds)
    elif args.command == "log":
        from analyzer.telemetry import log
        log(args.data, args.minutes, args.interval)
    else:
        report = build(args.data, args.out)
        print(f"Report written to {report}")


if __name__ == "__main__":
    main()
