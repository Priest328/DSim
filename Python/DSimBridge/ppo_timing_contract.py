"""Read-only active-timer versus world-time ledger audit for fixed-step Gym runs."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def audit(ledger: Path, summary: Path, fixed_fps: int = 60, timeout: float = 65.0):
    with ledger.open(newline='', encoding='utf-8') as file:
        rows = list(csv.DictReader(file))
    with summary.open(newline='', encoding='utf-8') as file:
        episodes = list(csv.DictReader(file))
    counts = Counter(row['event'] for row in rows)
    if len(episodes) != 1 or counts['terminal'] != 1 or counts['pause'] != counts['resume']:
        raise ValueError('Missing episode or unmatched decision pauses')
    elapsed = [float(row['timer_elapsed_seconds']) for row in rows]
    if any(b + 1e-4 < a for a, b in zip(elapsed, elapsed[1:])):
        raise ValueError('Timer elapsed time decreased')
    terminal = rows[-1]
    if terminal['event'] != 'terminal' or episodes[0]['FinishReason'].split('::')[-1] != 'Timeout':
        raise ValueError('Expected a natural timeout terminal')
    active_timer = float(terminal['timer_elapsed_seconds']) + 1/fixed_fps
    reported = float(episodes[0]['EpisodeDuration'])
    if abs(active_timer-timeout) > 1/fixed_fps + 1e-3 or abs(reported-active_timer) > 1e-3:
        raise ValueError('Reported duration differs from active timeout timer')
    return dict(pass_contract=True,run_id=int(episodes[0]['RunId']),
        pauses=counts['pause'],resumes=counts['resume'],
        timer_elapsed_at_terminal=float(terminal['timer_elapsed_seconds']),
        active_timer_seconds=active_timer,reported_episode_seconds=reported,
        old_world_minus_pause_seconds=float(terminal['active_world_seconds']),
        old_clock_excess_seconds=float(terminal['active_world_seconds'])-active_timer)


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('ledger',type=Path);p.add_argument('summary',type=Path)
    a=p.parse_args();print(json.dumps(audit(a.ledger,a.summary),indent=2))
