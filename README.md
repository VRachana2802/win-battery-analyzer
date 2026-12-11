# Windows Battery & Performance Analyzer

A Python tool that measures **battery health**, **power draw**, and **which processes drain a Windows laptop**, by combining Windows' built-in power diagnostics (`powercfg`) with live per-process telemetry.

## What it does

| Stage | Source | Output |
|---|---|---|
| **Collect** | `powercfg /batteryreport /xml` and `powercfg /energy` | Battery design vs. full-charge capacity, cycle count, capacity history, energy errors and warnings (e.g. devices blocking sleep, raised timer resolution) |
| **Log** | `psutil` + Win32 `GetLastInputInfo` | Per-process CPU and memory, battery %, AC/DC state, and user-idle time, sampled every few seconds to CSV |
| **Analyze** | Pandas + Matplotlib | Battery health %, average discharge rate (W), estimated runtime, battery drain %/hour, CPU-time share per process on battery, and **processes that stay busy while the user is idle** |

### Key metrics
- **Battery health** = full-charge capacity ÷ design capacity
- **Active discharge rate (W)** = energy lost across consecutive on-battery, active usage entries ÷ time
- **CPU-time share** = each process's CPU seconds ÷ total CPU seconds while unplugged. This is a proxy for its energy cost.
- **Idle anomalies** = processes averaging ≥ 1% of total CPU while the user has been inactive for 5+ minutes. Background activity like this keeps the CPU out of low-power idle states.

## Setup

```bash
git clone https://github.com/VRachana2802/win-battery-analyzer.git
cd win-battery-analyzer
pip install -r requirements.txt
```

## Usage (Windows)

```bash
# 1. Collect powercfg reports. Open the terminal as Administrator for the energy report.
python main.py collect

# 2. Log telemetry during normal use. Unplug the charger for at least part of it.
python main.py log --minutes 120 --interval 5

# 3. Generate the charts and output/report.md
python main.py analyze
```

## Tests

```bash
python -m pytest
```
The unit tests cover the XML parsing, the discharge-rate calculation, the energy-report parsing, the drain and CPU-share math, and idle-anomaly detection.

## Project structure
```
analyzer/
  collect.py         # runs powercfg
  telemetry.py       # psutil sampler + Win32 idle-time detection
  battery_report.py  # battery report XML parser, discharge rate
  energy_report.py   # energy report HTML parser
  analysis.py        # drain, CPU share, idle anomalies
  report.py          # charts + Markdown report
main.py              # CLI
tests/
```

## Findings on my laptop
- **Battery health:** 77.3% of design capacity after 326 charge cycles
- **Power draw:** 8.87 W average while active, about 4.7 h estimated runtime on a full charge
- **Logging run:** 704 samples over 1.2 h on battery, with the battery going from 82% to 59%
- **Top CPU consumers (share of total CPU time on battery):** Chrome about 19%, `svchost.exe` about 10%, VS Code about 7%. `python.exe` ranked first at about 22%, but that is the logger itself, so I ignored it when picking the top consumer.
- **Idle activity:** no idle period of 5+ minutes was logged in this run, so no idle anomalies were detected.

## Limitations
- CPU time is a proxy for energy use. GPU, display, and radio power are not attributed to individual processes.
- The logger's own `python.exe` process is included in the CPU share.
- The `powercfg /energy` HTML layout is undocumented, so findings are extracted heuristically.

## Next steps
- Record a trace with Windows Performance Recorder (WPR) and analyze CPU usage and wake-ups in Windows Performance Analyzer (WPA)
- Add GPU and network usage per process