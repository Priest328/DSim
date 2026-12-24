"""Exact-action TacticalMediumHybridV1 scripted throughput measurements."""
import argparse
import csv
import hashlib
import json
import subprocess
import sys

from benchmark_contract import episode_budgets
from final_experiment_control import ROOT, active_unreal, exclusive_experiment

CONFIG = ROOT / 'Python/DSimBridge/configs/hybrid_medium_acceleration_v1.json'
RUNNER = ROOT / 'Python/DSimBridge/cpp_smoke.py'
OUT = ROOT / 'Saved/ThesisFinalResults/HybridMediumAcceleration'


def jobs(config):
    n = 0
    spec = config['scripted_fixed_workload']
    for seed in spec['paired_seeds']:
        for arenas in spec['arena_counts']:
            for mode in config['clock']['modes']:
                yield dict(run_id=spec['first_run_id'] + n, seed=seed, arenas=arenas,
                           mode=mode, actions=spec['total_accepted_actions'])
                n += 1


def command(job):
    n = job['arenas']
    return [sys.executable, str(RUNNER), '--run-id', str(job['run_id']),
            '--scenario-seed', str(job['seed']), '--pair-limit', str(n),
            '--benchmark-arenas', str(n), '--fixed-actions', str(job['actions']),
            '--episodes', '1000000', '--timeout', '900', '--difficulty', 'Medium',
            '--difficulty-pairs', ','.join(map(str, range(n))), '--time-scale', '1',
            '--scripted-policy', 'TowardGoal', '--tactical-hybrid-v1-fixed-workload',
            '--fixed-simulation-fps', '60', '--fixed-clock-mode', job['mode'],
            '--trace-fixed-steps', '--trace-navigation', '--deterministic-bt-service',
            '--quantize-fixed-timers', '--quantize-nav-block-detection',
            '--seeded-training-rng', '--parallel-seed-interleave', '--all-pairs-rl',
            '--reward-version', '2', '--observation-version', '2', '--stable-cover',
            '--drone-physical-collision', '--autonomous-hornbeam-probe',
            '--drone-local-avoidance-probe', '--autonomous-cover-attack-probe',
            '--autonomous-exposed-route-probe', '--tactical-goal-v2',
            '--tactical-goal-distance-cm', '3000', '--tactical-lateral-offset-cm', '600',
            '--tactical-bot-speed', '-1', '--attack-dive-version', '2']


def run_dir(job):
    return ROOT / f"Saved/Experiments/Run_{job['run_id']}"


def rows(path):
    with path.open(newline='', encoding='utf-8') as source:
        return list(csv.DictReader(source))


def validate(job):
    root = run_dir(job)
    if not root.exists():
        return None
    summary = json.loads((root / 'run_summary.json').read_text(encoding='utf-8'))
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    metrics = json.loads((root / 'run_metrics.json').read_text(encoding='utf-8'))
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    budgets = episode_budgets(job['actions'], job['arenas'])
    episodes = [row for file in root.rglob('episode_summary.csv') for row in rows(file)]
    per_pair = [sum(int(row['ExecutedActions']) for row in episodes if int(row['PairIndex']) == pair)
                for pair in range(job['arenas'])]
    if (not summary['Complete'] or summary['ErrorCount'] or not summary['FixedActionBudgetMode'] or
            summary['ExecutedActions'] != job['actions'] or per_pair != budgets or
            manifest['fixed_action_budgets'] != budgets or
            manifest['fixed_clock_mode'] != job['mode'] or
            manifest['scenario_seed'] != job['seed'] or
            manifest['benchmark_arenas'] != job['arenas'] or
            not manifest['tactical_hybrid_v1_fixed_workload'] or
            (manifest['git_status'] and not job.get('allow_known_untracked_export_status')) or
            manifest['sha256']['Content\\Maps\\L_TestMap.umap'].lower() != config['map_sha256']):
        raise ValueError(f"Run_{job['run_id']} violates fixed-workload contract")
    if not summary['FixedWorldSteps'] or not summary['FixedSimulatedSeconds'] or not summary['WallSeconds']:
        raise ValueError(f"Run_{job['run_id']} lacks world-step or wall-time evidence")
    if len({(row['PairIndex'], row['EpisodeId']) for row in episodes}) != len(episodes):
        raise ValueError(f"Run_{job['run_id']} repeats an episode identity")
    if any(row['FinishReason'].split('::')[-1] not in
           ('GoalReached', 'BotKilledByDrone', 'DroneCrashed', 'Timeout', 'StoppedManually') for row in episodes):
        raise ValueError(f"Run_{job['run_id']} has an unexpected terminal")
    outcomes = {name: sum(row['FinishReason'].endswith(name) for row in episodes) for name in
                ('GoalReached', 'BotKilledByDrone', 'DroneCrashed', 'Timeout', 'StoppedManually')}
    steps = rows(root / 'step_trace.csv')
    per_pair_steps = [sum(int(row['pair_index']) == pair for row in steps)
                      for pair in range(job['arenas'])]
    per_pair_sim_seconds = [sum(float(row['delta_seconds']) for row in steps
                                if int(row['pair_index']) == pair) for pair in range(job['arenas'])]
    return dict(job, git_sha=manifest['git_sha'], source_sha=manifest['source_snapshot_sha256'],
                config_sha256=hashlib.sha256(CONFIG.read_bytes()).hexdigest(),
                map_sha256=config['map_sha256'], completed_episodes=len(episodes),
                outcomes=outcomes, per_pair_actions=per_pair, world_steps=summary['FixedWorldSteps'],
                simulated_seconds=summary['FixedSimulatedSeconds'],
                active_wall_seconds=summary['WallSeconds'], end_to_end_wall_seconds=metrics['wall_seconds'],
                actions_per_active_second=job['actions'] / summary['WallSeconds'],
                actions_per_end_to_end_second=job['actions'] / metrics['wall_seconds'],
                cpu_percent_normalized=summary['AverageCpuPercent'], peak_ram_mb=summary['PeakRamMB'],
                per_pair_world_steps=per_pair_steps,
                per_pair_simulated_seconds=per_pair_sim_seconds)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('plan', 'status', 'execute', 'report'))
    parser.add_argument('--max-runs', type=int, default=30)
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    planned = list(jobs(config))
    if args.action == 'plan':
        print(json.dumps([dict(job, command=command(job)) for job in planned], indent=2))
        return
    if args.action == 'execute':
        if active_unreal():
            raise RuntimeError('Another Unreal process is active')
        with exclusive_experiment():
            executed = 0
            for job in planned:
                if validate(job):
                    continue
                if executed >= args.max_runs:
                    break
                print('starting', job, flush=True)
                subprocess.run(command(job), cwd=ROOT, check=True)
                validate(job)
                executed += 1
    records = [validate(job) for job in planned]
    if args.action == 'status':
        print(json.dumps({'complete': sum(record is not None for record in records),
                          'planned': len(records)}, indent=2))
        return
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'fixed_workload_runs.json').write_text(json.dumps([r for r in records if r], indent=2), encoding='utf-8')
    print(json.dumps({'complete': sum(record is not None for record in records),
                      'planned': len(records)}, indent=2))


if __name__ == '__main__':
    main()
