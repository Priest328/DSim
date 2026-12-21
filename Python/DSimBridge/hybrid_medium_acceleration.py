"""Run the frozen, bounded TacticalMediumHybridV1 clock comparison."""
import argparse
import csv
import hashlib
import json
import math
import subprocess
from pathlib import Path

from final_experiment_control import ROOT, active_unreal, exclusive_experiment
from hybrid_medium_30_pilot import command as pilot_command, evaluation_command
from shared_q_contract import validate_run

CONFIG = ROOT / 'Python/DSimBridge/configs/hybrid_medium_acceleration_v1.json'
OUT = ROOT / 'Saved/ThesisFinalResults/HybridMediumAcceleration'


def jobs(config):
    n = 0
    spec = config['training_probe']
    for version in spec['state_versions']:
        for arenas in spec['arena_counts']:
            for seed in spec['paired_seeds']:
                for mode in config['clock']['modes']:
                    yield dict(run_id=spec['first_run_id'] + n, version=version, arenas=arenas,
                               seed=seed, mode=mode, episodes=spec['natural_episodes_per_arena'])
                    n += 1


def command(job):
    args = pilot_command(dict(run_id=job['run_id'], version=job['version'], arenas=job['arenas'],
                              seed=job['seed'], budgets=[job['episodes']] * job['arenas']))
    args.remove('--tactical-hybrid-v1-30-pilot')
    args[args.index('--total-episodes') + 1] = str(job['arenas'] * job['episodes'])
    args[args.index('--episodes') + 1] = str(job['episodes'])
    args[args.index('--shared-q-episode-checkpoints') + 1] = '1,2'
    args[args.index('--fixed-clock-mode') + 1] = job['mode']
    return args


def run_dir(job):
    return ROOT / f"Saved/Experiments/Run_{job['run_id']}"


def evaluation_jobs(config):
    seeds = config['training_probe']['evaluation_episode_seeds']
    for ordinal, training in enumerate(jobs(config)):
        for index, seed in enumerate(seeds):
            yield dict(run_id=9900 + ordinal * len(seeds) + index, seed=seed, training=training)


def evaluation_args(job):
    training = job['training']
    checkpoint = sorted(run_dir(training).glob('shared_q_policy_v*.json'))[-1]
    return evaluation_command({'run_id': job['run_id'], 'seed': job['seed'],
                               'training': training}, checkpoint)


def validate_evaluation(job):
    root = run_dir(job)
    if not root.exists():
        return None
    result = validate_run(root)
    training = job['training']
    checkpoint = sorted(run_dir(training).glob('shared_q_policy_v*.json'))[-1]
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    summary = json.loads((root / 'run_summary.json').read_text(encoding='utf-8'))
    episodes = [row for file in root.rglob('episode_summary.csv') for row in rows(file)]
    if (not result['evaluation'] or summary['GlobalQUpdates'] != 0 or len(episodes) != 1 or
            manifest['scenario_seed'] != job['seed'] or int(episodes[0]['EpisodeSeed']) != job['seed'] or
            manifest['shared_q_evaluation_checkpoint_sha256'] != hashlib.sha256(checkpoint.read_bytes()).hexdigest()):
        raise ValueError(f"Run_{job['run_id']} violates frozen policy contract")
    return result


def rows(path):
    with path.open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def validate(job):
    run = run_dir(job)
    if not run.exists():
        return None
    contract = validate_run(run)
    summary = json.loads((run / 'run_summary.json').read_text(encoding='utf-8'))
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    if (manifest['fixed_clock_mode'] != job['mode'] or manifest['scenario_seed'] != job['seed'] or
            manifest['shared_q_state_version'] != job['version'] or
            manifest['benchmark_arenas'] != job['arenas'] or
            manifest['sha256']['Content\\Maps\\L_TestMap.umap'].lower() !=
            json.loads(CONFIG.read_text())['map_sha256']):
        raise ValueError(f"Run_{job['run_id']} violates frozen provenance")
    ep = [row for file in run.rglob('episode_summary.csv') for row in rows(file)]
    if len(ep) != job['episodes'] * job['arenas'] or any(
        sum(int(row['PairIndex']) == pair for row in ep) != job['episodes']
        for pair in range(job['arenas'])):
        raise ValueError(f"Run_{job['run_id']} has wrong natural episode allocation")
    if any(row['FinishReason'].split('::')[-1] not in
           ('GoalReached', 'BotKilledByDrone', 'DroneCrashed', 'Timeout') for row in ep):
        raise ValueError(f"Run_{job['run_id']} contains administrative termination")
    if (summary['ExecutedActions'] != summary['GlobalQUpdates'] or
            summary['UnattributedRewardTotal'] != 0 or summary['BarrierCount'] != job['episodes']):
        raise ValueError(f"Run_{job['run_id']} action/reward/barrier mismatch")
    if len({int(row['EpisodeSeed']) for row in ep}) != len(ep):
        raise ValueError(f"Run_{job['run_id']} repeats a physical episode seed")
    return contract


def first_difference(left, right, fields, key_fields):
    a = {tuple(row[key] for key in key_fields): row for row in rows(left)}
    b = {tuple(row[key] for key in key_fields): row for row in rows(right)}
    for key in sorted(set(a) | set(b)):
        if key not in a or key not in b:
            return dict(key=key, field='missing_row', paced=key in a, uncapped=key in b)
        for field in fields:
            x, y = a[key][field], b[key][field]
            try:
                mismatch = not math.isclose(float(x), float(y), abs_tol=1e-8, rel_tol=0)
            except ValueError:
                mismatch = x != y
            if mismatch:
                return dict(key=key, field=field, paced=x, uncapped=y)
    return None


def compare(pair):
    paced, uncapped = pair
    a, b = run_dir(paced), run_dir(uncapped)
    ma, mb = (json.loads((root / 'manifest.json').read_text(encoding='utf-8')) for root in (a, b))
    sa, sb = (json.loads((root / 'run_summary.json').read_text(encoding='utf-8')) for root in (a, b))
    t = first_difference(a / 'shared_q_transitions.csv', b / 'shared_q_transitions.csv',
                         ('State', 'Action', 'Reward', 'NextState', 'Terminal', 'PolicyVersion'),
                         ('PairIndex', 'EpisodeId', 'StepIndex'))
    s = first_difference(a / 'step_trace.csv', b / 'step_trace.csv',
                         ('bot_x', 'bot_y', 'bot_z', 'drone_x', 'drone_y', 'drone_z',
                          'drone_states', 'bt_node', 'current_action'),
                         ('pair_index', 'episode_id', 'world_step'))
    return dict(paced_run=paced['run_id'], uncapped_run=uncapped['run_id'],
                state_version=paced['version'], arenas=paced['arenas'], seed=paced['seed'],
                source_equal=ma['git_sha'] == mb['git_sha'] and ma['sha256'] == mb['sha256'],
                actions=[sa['ExecutedActions'], sb['ExecutedActions']],
                updates=[sa['GlobalQUpdates'], sb['GlobalQUpdates']],
                episodes=[sa['CompletedEpisodes'], sb['CompletedEpisodes']],
                q_hashes=[sa['FinalQHashSHA1'], sb['FinalQHashSHA1']],
                active_wall_seconds=[sa['WallSeconds'], sb['WallSeconds']],
                first_transition_difference=t, first_step_difference=s)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('plan', 'status', 'execute', 'evaluate', 'report'))
    parser.add_argument('--max-runs', type=int, default=72)
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    planned = list(jobs(config))
    if args.action == 'plan':
        print(json.dumps([dict(job, command=command(job)) for job in planned], indent=2))
        return
    if args.action in ('execute', 'evaluate'):
        if active_unreal():
            raise RuntimeError('Another Unreal process is active')
        with exclusive_experiment():
            completed = 0
            for job in (planned if args.action == 'execute' else list(evaluation_jobs(config))):
                check = validate if args.action == 'execute' else validate_evaluation
                if check(job):
                    continue
                if completed >= args.max_runs:
                    break
                print('starting', job, flush=True)
                subprocess.run(command(job) if args.action == 'execute' else evaluation_args(job), cwd=ROOT, check=True)
                check(job)
                completed += 1
    state = [(job, validate(job)) for job in planned]
    if args.action == 'status':
        print(json.dumps({'complete': sum(result is not None for _, result in state),
                          'planned': len(state)}, indent=2))
        return
    comparisons = [compare(planned[i:i+2]) for i in range(0, len(planned), 2)
                   if state[i][1] and state[i+1][1]]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'paired_training_comparisons.json').write_text(json.dumps(comparisons, indent=2), encoding='utf-8')
    print(json.dumps({'complete': sum(result is not None for _, result in state),
                      'paired_comparisons': len(comparisons)}, indent=2))


if __name__ == '__main__':
    main()
