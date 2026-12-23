"""Summarize measured DSim C++ Cobertura lines without double counting classes."""

import csv
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path


source = Path(sys.argv[1])
destination = Path(sys.argv[2])
root = ET.parse(source).getroot()
by_file = defaultdict(dict)
branch_records = 0
for cls in root.findall("./packages/package/classes/class"):
    filename = cls.attrib["filename"]
    for line in cls.findall("./lines/line"):
        number = int(line.attrib["number"])
        hits = int(line.attrib["hits"])
        by_file[filename][number] = max(by_file[filename].get(number, 0), hits)
        branch_records += line.attrib.get("branch") == "true"

rows = []
for filename, lines in sorted(by_file.items()):
    total = len(lines)
    covered = sum(hit > 0 for hit in lines.values())
    is_test = "\\Tests\\" in filename or "/Tests/" in filename
    rows.append((filename, "test" if is_test else "production", covered, total,
                 f"{100 * covered / total:.2f}" if total else ""))

destination.parent.mkdir(parents=True, exist_ok=True)
with destination.open("w", newline="", encoding="utf-8") as handle:
    writer = csv.writer(handle)
    writer.writerow(("source_file", "kind", "covered_lines", "valid_lines", "line_coverage_percent"))
    writer.writerows(rows)

for kind in ("all", "production", "test"):
    selected = rows if kind == "all" else [row for row in rows if row[1] == kind]
    covered = sum(row[2] for row in selected)
    total = sum(row[3] for row in selected)
    print(f"{kind}: {len(selected)} files, {covered}/{total} lines, {100*covered/total:.2f}%")
print(f"Cobertura header: {root.attrib['lines-covered']}/{root.attrib['lines-valid']} lines")
print(f"Branch records: {branch_records}; XML branch-rate={root.attrib.get('branch-rate')}")
