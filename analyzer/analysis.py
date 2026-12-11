"""Analyze telemetry logged by telemetry.py."""
from pathlib import Path

import pandas as pd

IDLE_THRESHOLD_S = 300        # user idle for 5+ minutes
IDLE_CPU_FLAG_PERCENT = 1.0   # avg % of whole machine while user idle


def load_telemetry(data_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    proc = pd.read_csv(data_dir / "process_samples.csv", parse_dates=["timestamp"])
    system = pd.read_csv(data_dir / "system_samples.csv", parse_dates=["timestamp"])
    return proc, system


def battery_drain_per_hour(system: pd.DataFrame) -> float | None:
    """Average battery % lost per hour while unplugged."""
    s = system.dropna(subset=["battery_percent", "plugged_in"]).sort_values("timestamp")
    if s.empty:
        return None
    s = s.assign(
        d_pct=s["battery_percent"].diff(),
        d_h=s["timestamp"].diff().dt.total_seconds() / 3600,
        prev_plugged=s["plugged_in"].shift(),
    )
    on_batt = s[(s["plugged_in"] == 0) & (s["prev_plugged"] == 0) & (s["d_h"] < 0.25)]
    hours = on_batt["d_h"].sum()
    if hours < 0.25:  # need at least 15 minutes on battery for a fair number
        return None
    return round(-on_batt["d_pct"].sum() / hours, 2)


def cpu_time_share(proc: pd.DataFrame, system: pd.DataFrame, on_battery_only: bool = True) -> pd.DataFrame:
    """Share of total CPU time per process name (a proxy for its energy cost)."""
    p = proc.copy()
    if on_battery_only and "plugged_in" in system:
        unplugged = set(system.loc[system["plugged_in"] == 0, "timestamp"])
        if unplugged:
            p = p[p["timestamp"].isin(unplugged)]
    if p.empty:
        return pd.DataFrame(columns=["name", "cpu_seconds", "share_percent", "peak_rss_mb"])
    p["cpu_seconds"] = p["cpu_percent"] / 100 * p["sample_seconds"]
    out = (p.groupby("name")
             .agg(cpu_seconds=("cpu_seconds", "sum"), peak_rss_mb=("rss_mb", "max"))
             .sort_values("cpu_seconds", ascending=False)
             .reset_index())
    out["share_percent"] = (100 * out["cpu_seconds"] / out["cpu_seconds"].sum()).round(1)
    out["cpu_seconds"] = out["cpu_seconds"].round(1)
    return out


def idle_anomalies(proc: pd.DataFrame, system: pd.DataFrame) -> pd.DataFrame:
    """Processes that keep the CPU busy while the user is away (blocks deep idle, drains battery)."""
    idle = system[pd.to_numeric(system["user_idle_seconds"], errors="coerce") >= IDLE_THRESHOLD_S]
    if idle.empty:
        return pd.DataFrame(columns=["name", "avg_idle_cpu_percent", "active_in_percent_of_idle_samples"])
    idle_ts = set(idle["timestamp"])
    n_idle = len(idle_ts)
    p = proc[proc["timestamp"].isin(idle_ts)]
    out = (p.groupby("name")
             .agg(total_cpu=("cpu_percent", "sum"), samples=("timestamp", "nunique"))
             .reset_index())
    out["avg_idle_cpu_percent"] = (out["total_cpu"] / n_idle).round(2)
    out["active_in_percent_of_idle_samples"] = (100 * out["samples"] / n_idle).round(0)
    out = out[out["avg_idle_cpu_percent"] >= IDLE_CPU_FLAG_PERCENT]
    return (out.sort_values("avg_idle_cpu_percent", ascending=False)
               [["name", "avg_idle_cpu_percent", "active_in_percent_of_idle_samples"]]
               .reset_index(drop=True))
