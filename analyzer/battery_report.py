"""Parse `powercfg /batteryreport /xml` output."""
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd


def _strip_namespaces(root: ET.Element) -> None:
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]


def _get(el: ET.Element, *names: str) -> str | None:
    """Read a value stored either as an attribute or as a child element."""
    for name in names:
        if name in el.attrib:
            return el.attrib[name]
        child = el.find(name)
        if child is not None and child.text:
            return child.text.strip()
    return None


def _num(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def parse_battery_xml(path: Path) -> dict:
    root = ET.parse(path).getroot()
    _strip_namespaces(root)

    batteries = []
    for b in root.iter("Battery"):
        design = _num(_get(b, "DesignCapacity"))
        full = _num(_get(b, "FullChargeCapacity"))
        batteries.append({
            "id": _get(b, "Id"),
            "manufacturer": _get(b, "Manufacturer"),
            "chemistry": _get(b, "Chemistry"),
            "design_mwh": design,
            "full_charge_mwh": full,
            "cycle_count": _num(_get(b, "CycleCount")),
            "health_percent": round(100 * full / design, 1) if design and full else None,
        })

    history = pd.DataFrame([{
        "start": _get(h, "LocalStartDate", "StartDate"),
        "end": _get(h, "LocalEndDate", "EndDate"),
        "design_mwh": _num(_get(h, "DesignCapacity")),
        "full_charge_mwh": _num(_get(h, "FullChargeCapacity")),
    } for h in root.iter("HistoryEntry")])
    if not history.empty:
        history["start"] = pd.to_datetime(history["start"], errors="coerce")
        history = history.dropna(subset=["start", "full_charge_mwh"])

    usage = pd.DataFrame([{
        "timestamp": _get(u, "LocalTimestamp", "Timestamp"),
        "on_ac": _get(u, "Ac"),
        "state": _get(u, "EntryType"),
        "charge_mwh": _num(_get(u, "ChargeCapacity")),
    } for u in root.iter("UsageEntry")])
    if not usage.empty:
        usage["timestamp"] = pd.to_datetime(usage["timestamp"], errors="coerce")
        usage["on_ac"] = usage["on_ac"].isin(["1", "true", "True"])
        usage = usage.dropna(subset=["timestamp"]).sort_values("timestamp")

    return {"batteries": batteries, "history": history, "usage": usage}


def active_discharge_rate_w(usage: pd.DataFrame) -> float | None:
    """Average power draw (W) across consecutive on-battery, active periods."""
    if usage.empty:
        return None
    rows = usage.reset_index(drop=True)
    energy_mwh, hours = 0.0, 0.0
    for prev, cur in zip(rows.itertuples(), rows.iloc[1:].itertuples()):
        if prev.on_ac or cur.on_ac or prev.state != "Active":
            continue
        if prev.charge_mwh is None or cur.charge_mwh is None:
            continue
        dt_h = (cur.timestamp - prev.timestamp).total_seconds() / 3600
        drop = prev.charge_mwh - cur.charge_mwh
        if 0 < dt_h < 12 and drop > 0:
            energy_mwh += drop
            hours += dt_h
    return round(energy_mwh / hours / 1000, 2) if hours > 0 else None
