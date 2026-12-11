"""Build charts and a Markdown summary from collected data."""
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from . import analysis
from .battery_report import active_discharge_rate_w, parse_battery_xml
from .energy_report import parse_energy_html

BLUE, GREY = "#2a6fdb", "#9aa4b2"


def _style(ax, title, ylabel):
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.25)


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def build(data_dir: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [f"# Battery & Performance Report", f"_Generated {datetime.now():%Y-%m-%d %H:%M}_", ""]

    # ---- Battery health (powercfg /batteryreport) ----
    xml_path = data_dir / "battery-report.xml"
    if xml_path.exists():
        br = parse_battery_xml(xml_path)
        lines.append("## Battery health")
        for b in br["batteries"]:
            lines.append(f"- **{b['manufacturer'] or 'Battery'} {b['id'] or ''}**: "
                         f"design {b['design_mwh']:,.0f} mWh, full charge {b['full_charge_mwh']:,.0f} mWh "
                         f"-> **{b['health_percent']}% health**"
                         + (f", {b['cycle_count']:.0f} cycles" if b["cycle_count"] else ""))
        rate = active_discharge_rate_w(br["usage"])
        if rate:
            lines.append(f"- Average active discharge rate: **{rate} W**")
            total = sum(b["full_charge_mwh"] or 0 for b in br["batteries"])
            if total:
                lines.append(f"- Estimated active runtime on a full charge: **{total / 1000 / rate:.1f} h**")
        hist = br["history"]
        if len(hist) > 1:
            fig, ax = plt.subplots(figsize=(8, 3.5))
            ax.plot(hist["start"], hist["full_charge_mwh"], color=BLUE, label="Full charge capacity")
            ax.plot(hist["start"], hist["design_mwh"], color=GREY, linestyle="--", label="Design capacity")
            _style(ax, "Battery capacity over time", "mWh")
            ax.legend(frameon=False)
            fig.autofmt_xdate()
            _save(fig, out_dir / "capacity_history.png")
            lines.append("\n![Capacity history](capacity_history.png)")
        lines.append("")
    else:
        lines += ["## Battery health", "_No battery-report.xml found - run `python main.py collect`._", ""]

    # ---- Energy report (powercfg /energy) ----
    energy_path = data_dir / "energy-report.html"
    if energy_path.exists():
        findings = parse_energy_html(energy_path)
        errors = [f for f in findings if f["severity"] == "error"]
        warnings = [f for f in findings if f["severity"] == "warning"]
        lines.append(f"## Energy diagnostics: {len(errors)} errors, {len(warnings)} warnings")
        for f in (errors + warnings)[:15]:
            lines.append(f"- **{f['severity'].upper()}**: {f['title']}")
        lines.append("")

    # ---- Live telemetry (psutil logger) ----
    if (data_dir / "process_samples.csv").exists():
        proc, system = analysis.load_telemetry(data_dir)
        hours = system["sample_seconds"].sum() / 3600
        lines.append(f"## Live telemetry ({hours:.1f} h, {len(system)} samples)")

        drain = analysis.battery_drain_per_hour(system)
        if drain is not None:
            lines.append(f"- Battery drain while unplugged: **{drain}% per hour** "
                         f"(about {100 / drain:.1f} h from full)" if drain > 0 else
                         f"- Battery drain while unplugged: {drain}% per hour")

        share = analysis.cpu_time_share(proc, system, on_battery_only=True)
        scope = "on battery" if (system["plugged_in"] == 0).any() else "all samples"
        if not share.empty:
            top = share.head(10)
            lines.append(f"\n### Top CPU consumers ({scope}) - CPU time is a proxy for energy use")
            lines.append("| Process | CPU seconds | Share | Peak memory (MB) |\n|---|---:|---:|---:|")
            for r in top.itertuples():
                lines.append(f"| {r.name} | {r.cpu_seconds} | {r.share_percent}% | {r.peak_rss_mb:,.0f} |")
            fig, ax = plt.subplots(figsize=(8, 4))
            t = top.iloc[::-1]
            ax.barh(t["name"], t["share_percent"], color=BLUE)
            _style(ax, f"Share of CPU time by process ({scope})", "")
            ax.set_xlabel("% of total CPU time")
            ax.grid(axis="x", alpha=0.25)
            ax.grid(axis="y", visible=False)
            _save(fig, out_dir / "top_processes.png")
            lines.append("\n![Top processes](top_processes.png)")

        anomalies = analysis.idle_anomalies(proc, system)
        lines.append("\n### Background activity while user was idle (5+ min)")
        if anomalies.empty:
            lines.append("No process averaged above "
                         f"{analysis.IDLE_CPU_FLAG_PERCENT}% CPU while idle (or no idle periods were logged).")
        else:
            lines.append("| Process | Avg CPU while idle | Active in % of idle samples |\n|---|---:|---:|")
            for r in anomalies.itertuples():
                lines.append(f"| {r.name} | {r.avg_idle_cpu_percent}% | {r.active_in_percent_of_idle_samples:.0f}% |")

        batt = system.dropna(subset=["battery_percent"])
        if len(batt) > 1:
            fig, ax = plt.subplots(figsize=(8, 3.5))
            ax.plot(batt["timestamp"], batt["battery_percent"], color=BLUE)
            plugged = batt[batt["plugged_in"] == 1]
            ax.scatter(plugged["timestamp"], plugged["battery_percent"], s=4, color=GREY, label="Plugged in")
            _style(ax, "Battery level during logging", "%")
            if not plugged.empty:
                ax.legend(frameon=False)
            fig.autofmt_xdate()
            _save(fig, out_dir / "battery_level.png")
            lines.append("\n![Battery level](battery_level.png)")
        lines.append("")
    else:
        lines += ["## Live telemetry", "_No telemetry found - run `python main.py log`._", ""]

    report = out_dir / "report.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    return report
