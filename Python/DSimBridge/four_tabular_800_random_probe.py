"""Exploratory two-seed RNG probe; excluded from the predeclared gate."""
import csv
import hashlib

from four_tabular_800_controls import CONFIG, OUT, one


def main():
    checksum = hashlib.sha256(CONFIG.read_bytes()).hexdigest().upper()
    rows = [one(10820, "Random", 9720, checksum), one(10821, "Random", 9721, checksum)]
    path = OUT / "random_seed_probe.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"PASS exploratory RNG probe: distinct_step_traces={len({row['step_sha256'] for row in rows})}")


if __name__ == "__main__":
    main()
