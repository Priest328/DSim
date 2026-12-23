"""Repeat the stage-1 400 cm/s candidate on remaining development seeds."""
import csv
import hashlib
import json

from four_tabular_speed_sweep import CONFIG, OUT, run_one

SPEED = 400
SEEDS = (9721, 9722, 9730, 9820)
POLICIES = ("TowardGoal", "TowardCover", "CoverThenGoal")


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert SPEED in config["speeds_cm_s"] and list(POLICIES) == config["controls"]
    assert config["stage1_episode_seed"] == 9720
    protocol_hash = hashlib.sha256(CONFIG.read_bytes()).hexdigest().upper()
    rows = []
    for seed_index, seed in enumerate(SEEDS):
        for policy_index, policy in enumerate(POLICIES):
            run_id = 11100 + seed_index * 3 + policy_index
            rows.append(run_one(run_id, SPEED, policy, seed, protocol_hash, stage1=False))
            temporary = OUT / "stage2.tmp"
            with temporary.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            temporary.replace(OUT / "stage2.csv")
            print(f"PASS Run_{run_id}: {SPEED} cm/s seed={seed} {policy} -> {rows[-1]['terminal']}", flush=True)
    print(f"PASS stage 2: {len(rows)} repeated controls", flush=True)


if __name__ == "__main__":
    main()
