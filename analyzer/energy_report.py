"""Extract errors and warnings from `powercfg /energy` HTML output.

The energy report's HTML layout is not a documented format, so this uses a
tolerant heuristic: any element whose CSS class mentions "error" or "warning"
is treated as a finding title.
"""
from pathlib import Path

from bs4 import BeautifulSoup


def parse_energy_html(path: Path) -> list[dict]:
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
    findings, seen = [], set()
    for el in soup.find_all(class_=True):
        classes = " ".join(el.get("class", [])).lower()
        severity = "error" if "error" in classes else "warning" if "warning" in classes else None
        if not severity:
            continue
        text = " ".join(el.get_text(" ", strip=True).split())
        if not text or len(text) > 160 or text in seen:
            continue
        seen.add(text)
        findings.append({"severity": severity, "title": text})
    return findings
