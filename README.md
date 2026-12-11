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
git clone <your-repo-url>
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
<!-- Fill this in after you run it, with your real numbers. Example format:
- Battery health: 87% after 210 cycles
- Average discharge: 9.4 W while active, about 5.1 h runtime
- `SomeUpdater.exe` used 3% CPU while the laptop was idle, making it the top idle consumer. Disabling it reduced drain from X%/h to Y%/h.
-->

## Limitations
- CPU time is a proxy for energy use. GPU, display, and radio power are not attributed to individual processes.
- The `powercfg /energy` HTML layout is undocumented, so findings are extracted heuristically.

## Next steps
- Record a trace with Windows Performance Recorder (WPR) and analyze CPU usage and wake-ups in Windows Performance Analyzer (WPA)
- Add GPU and network usage per process
