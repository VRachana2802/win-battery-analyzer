from pathlib import Path

import pandas as pd

from analyzer import analysis
from analyzer.battery_report import active_discharge_rate_w, parse_battery_xml
from analyzer.energy_report import parse_energy_html

FIXTURES = Path(__file__).parent / "fixtures"


def test_battery_health_and_history():
    report = parse_battery_xml(FIXTURES / "battery-report.xml")
    battery = report["batteries"][0]
    assert battery["health_percent"] == 85.0
    assert battery["cycle_count"] == 210
    assert len(report["history"]) == 3


def test_discharge_rate_uses_only_active_on_battery_periods():
    report = parse_battery_xml(FIXTURES / "battery-report.xml")
    # Only 09:00 -> 10:00 counts: 10,000 mWh in 1 h = 10 W.
    assert active_discharge_rate_w(report["usage"]) == 10.0


def test_energy_report_heuristic(tmp_path):
    html = tmp_path / "energy.html"
    html.write_text('<span class="log-entry-error">USB Suspend: device not entering suspend</span>'
                    '<span class="log-entry-warning">Platform Timer Resolution raised</span>'
                    '<span class="info">Fine</span>')
    findings = parse_energy_html(html)
    assert [f["severity"] for f in findings] == ["error", "warning"]


def _telemetry():
    ts = pd.date_range("2026-12-10 09:00", periods=4, freq="5min")
    system = pd.DataFrame({
        "timestamp": ts, "battery_percent": [80, 79, 78, 77], "plugged_in": [0, 0, 0, 0],
        "system_cpu_percent": [10, 5, 5, 5], "user_idle_seconds": [0, 400, 700, 1000],
        "sample_seconds": [300] * 4,
    })
    proc = pd.DataFrame({
        "timestamp": [ts[0], ts[0], ts[1], ts[2], ts[3]],
        "pid": [1, 2, 2, 2, 2], "name": ["Code.exe", "Updater.exe", "Updater.exe", "Updater.exe", "Updater.exe"],
        "cpu_percent": [6.0, 2.0, 3.0, 3.0, 3.0], "rss_mb": [500, 80, 80, 80, 80],
        "sample_seconds": [300] * 5,
    })
    return proc, system


def test_drain_and_cpu_share():
    proc, system = _telemetry()
    # 3 % over 15 min = 12 %/h
    assert analysis.battery_drain_per_hour(system) == 12.0
    share = analysis.cpu_time_share(proc, system)
    assert share.iloc[0]["name"] == "Updater.exe"
    assert round(share["share_percent"].sum()) == 100


def test_idle_anomaly_flags_background_process():
    proc, system = _telemetry()
    anomalies = analysis.idle_anomalies(proc, system)
    assert list(anomalies["name"]) == ["Updater.exe"]
    assert anomalies.iloc[0]["avg_idle_cpu_percent"] == 3.0
