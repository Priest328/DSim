"""Summarize measured Python coverage without changing source or raw results."""

import json
from pathlib import Path, PureWindowsPath

report = Path(__file__).resolve().parents[1] / "COVERAGE_CURRENT.json"
files = json.loads(report.read_text(encoding="utf-8"))["files"]

for label, selected in (
    ("all_python", files.items()),
    ("production_python", ((name, value) for name, value in files.items() if not PureWindowsPath(name).name.startswith("test_"))),
    ("test_files", ((name, value) for name, value in files.items() if PureWindowsPath(name).name.startswith("test_"))),
):
    selected = list(selected)
    lines = sum(v["summary"]["num_statements"] for _, v in selected)
    covered = sum(v["summary"]["covered_lines"] for _, v in selected)
    branches = sum(v["summary"]["num_branches"] for _, v in selected)
    covered_branches = sum(v["summary"]["covered_branches"] for _, v in selected)
    print(f"{label}: files={len(selected)}, lines={covered}/{lines} ({100 * covered / lines:.2f}%), "
          f"branches={covered_branches}/{branches} ({100 * covered_branches / branches:.2f}%), "
          f"combined={100 * (covered + covered_branches) / (lines + branches):.2f}%")
