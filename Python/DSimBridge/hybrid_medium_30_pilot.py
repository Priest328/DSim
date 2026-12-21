"""Resume the predeclared, sequential Hybrid Medium pilot without reusing RunIds."""
import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from final_experiment_control import ROOT, active_unreal, exclusive_experiment
from shared_q_contract import validate_run

PROTOCOL = ROOT / 'Python/DSimBridge/configs/hybrid_medium_30_pilot_v1.json'
RUNNER = ROOT / 'Python/DSimBridge/cpp_smoke.py'


def plan(protocol):
    for version in protocol['state_versions']:
        for arenas in protocol['arena_counts']:
            key = f'v{version}_a{arenas}'
            for seed, run_id in zip(protocol['training_seeds'], protocol['training_run_ids'][key], strict=True):
                yield {'version': version, 'arenas': arenas, 'seed': seed, 'run_id': run_id,
                       'budgets': protocol['episode_budgets_by_arena_count'][str(arenas)]}


def command(job):
    arenas = job['arenas']
    return [sys.executable, str(RUNNER), '--run-id', str(job['run_id']),
            '--scenario-seed', str(job['seed']), '--pair-limit', str(arenas),
            '--benchmark-arenas', str(arenas), '--episodes', str(max(job['budgets'])),
            '--total-episodes', '30', '--timeout', '3600', '--difficulty', 'Medium',
            '--difficulty-pairs', ','.join(map(str, range(arenas))), '--time-scale', '1',
            '--shared-q', '--hybrid-tactical-medium-pilot', '--tactical-hybrid-v1-sharedq',
            '--tactical-hybrid-v1-30-pilot', '--sync-episodes', '1',
            '--shared-q-state-version', str(job['version']), '--shared-q-alpha', '0.3',
            '--shared-q-gamma', '0.95', '--shared-q-epsilon', '0.2',
            '--shared-q-episode-checkpoints', str(max(job['budgets'])),
            '--fixed-simulation-fps', '60', '--fixed-clock-mode', 'paced',
            '--trace-fixed-steps', '--trace-navigation', '--quantize-nav-block-detection',
            '--deterministic-bt-service', '--quantize-fixed-timers', '--seeded-training-rng',
            '--parallel-seed-interleave', '--exact-episode-limit', '--all-pairs-rl',
            '--reward-version', '2', '--observation-version', '2', '--stable-cover',
            '--drone-physical-collision', '--autonomous-hornbeam-probe',
            '--drone-local-avoidance-probe', '--autonomous-cover-attack-probe',
            '--autonomous-exposed-route-probe', '--tactical-goal-v2',
            '--tactical-goal-distance-cm', '3000', '--tactical-lateral-offset-cm', '600',
            '--tactical-bot-speed', '-1', '--attack-dive-version', '2']


def validated(job):
    run = ROOT / f"Saved/Experiments/Run_{job['run_id']}"
    if not run.exists():
        return None
    result = validate_run(run)
    summary = json.loads((run / 'run_summary.json').read_text(encoding='utf-8'))
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    if result['episodes'] != 30 or manifest['scenario_seed'] != job['seed'] or manifest['shared_q_state_version'] != job['version']:
        raise ValueError(f"Run {job['run_id']} differs from frozen protocol")
    if manifest['episode_budgets'] != job['budgets'] or summary.get('GlobalQUpdates') != result['actions']:
        raise ValueError(f"Run {job['run_id']} budget or update mismatch")
    if summary.get('UnattributedRewardTotal') != 0 or summary.get('BarrierCount') != max(job['budgets']):
        raise ValueError(f"Run {job['run_id']} reward or barrier mismatch")
    if (summary.get('SynchronizedQAcceptedActionsByPair') != summary.get('SynchronizedQCommittedUpdatesByPair') or
            summary.get('SynchronizedQAcceptedActionsByPair') != summary.get('SynchronizedQTransitionsByPair')):
        raise ValueError(f"Run {job['run_id']} per-pair action accounting mismatch")
    rows = []
    for path in run.rglob('episode_summary.csv'):
        with path.open(newline='', encoding='utf-8') as handle:
            rows.extend(csv.DictReader(handle))
    if len(rows) != 30 or any(row['FinishReason'].split('::')[-1] not in
                              ('GoalReached', 'BotKilledByDrone', 'DroneCrashed', 'Timeout') for row in rows):
        raise ValueError(f"Run {job['run_id']} contains an administrative or missing terminal")
    expected_seeds = {job['seed'] + ((episode - 1) * job['arenas'] + pair) * 7919
                      for pair, budget in enumerate(job['budgets']) for episode in range(1, budget + 1)}
    actual_seeds = {int(row['EpisodeSeed']) for row in rows}
    if len(actual_seeds) != 30 or actual_seeds != expected_seeds:
        raise ValueError(f"Run {job['run_id']} has a duplicated or unexpected EpisodeSeed")
    for path in (run / 'shared_q_rewards.csv',):
        with path.open(newline='', encoding='utf-8') as handle:
            rewards = list(csv.DictReader(handle))
        if len(rewards) != 30 or any(abs(float(row['RemainingUnattributedReward'])) > 1e-8 for row in rewards):
            raise ValueError(f"Run {job['run_id']} has an unattributed terminal reward")
    return result


def evaluation_plan(protocol):
    seeds = protocol['evaluation']['episode_seeds']
    for ordinal, job in enumerate(plan(protocol)):
        for seed_ordinal, seed in enumerate(seeds):
            yield {'run_id': 9500 + ordinal * len(seeds) + seed_ordinal,
                   'seed': seed, 'training': job}


def evaluation_command(item, checkpoint):
    job = {'run_id': item['run_id'], 'seed': item['seed'], 'version': item['training']['version'],
           'arenas': 1, 'budgets': [1]}
    cmd = command(job)
    for key in ('--tactical-hybrid-v1-30-pilot', '--shared-q-episode-checkpoints'):
        index = cmd.index(key)
        del cmd[index:index + (2 if key == '--shared-q-episode-checkpoints' else 1)]
    cmd[cmd.index('--total-episodes') + 1] = '1'
    cmd[cmd.index('--shared-q-epsilon') + 1] = '0'
    cmd += ['--shared-q-evaluation-checkpoint', str(checkpoint)]
    return cmd


def final_checkpoint(job):
    run = ROOT / f"Saved/Experiments/Run_{job['run_id']}"
    checkpoints = sorted(run.glob('shared_q_policy_v*.json'))
    if not checkpoints:
        raise ValueError(f"Run {job['run_id']} has no Q checkpoint")
    return checkpoints[-1]


def validated_evaluation(item):
    run = ROOT / f"Saved/Experiments/Run_{item['run_id']}"
    if not run.exists():
        return None
    result = validate_run(run)
    checkpoint = final_checkpoint(item['training'])
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    if (not result['evaluation'] or result['episodes'] != 1 or
            manifest['scenario_seed'] != item['seed'] or
            manifest['shared_q_evaluation_checkpoint_sha256'] != hashlib.sha256(checkpoint.read_bytes()).hexdigest()):
        raise ValueError(f"Run {item['run_id']} violates frozen evaluation contract")
    with next(run.rglob('episode_summary.csv')).open(newline='', encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 1 or int(rows[0]['EpisodeSeed']) != item['seed']:
        raise ValueError(f"Run {item['run_id']} used the wrong physical evaluation seed")
    return result


def control_plan(protocol):
    for control_ordinal, control in enumerate(protocol['evaluation']['controls']):
        for seed_ordinal, seed in enumerate(protocol['evaluation']['episode_seeds']):
            original_id = 9590 + control_ordinal * 5 + seed_ordinal
            yield {'run_id': protocol.get('control_run_id_overrides', {}).get(str(original_id), original_id),
                   'seed': seed, 'control': control}


def control_command(item):
    placeholder = {'version': 1, 'arenas': 1, 'seed': item['seed'],
                   'run_id': item['run_id'], 'budgets': [1]}
    if item['control'] == 'EmptySharedQ':
        return evaluation_command({'run_id': item['run_id'], 'seed': item['seed'], 'training': placeholder},
                                  ROOT / 'Saved/Experiments/Run_9400/shared_q_policy_v0000.json')
    cmd = evaluation_command({'run_id': item['run_id'], 'seed': item['seed'], 'training': placeholder},
                             ROOT / 'Saved/Experiments/Run_9400/shared_q_policy_v0000.json')
    for key in ('--shared-q-state-version', '--shared-q-alpha', '--shared-q-gamma',
                '--shared-q-epsilon', '--sync-episodes', '--shared-q-evaluation-checkpoint'):
        index = cmd.index(key)
        del cmd[index:index + 2]
    for key in ('--shared-q', '--hybrid-tactical-medium-pilot', '--tactical-hybrid-v1-sharedq'):
        cmd.remove(key)
    cmd += ['--tactical-hybrid-v1-qualify', '--scripted-policy', item['control']]
    return cmd


def validated_control(item):
    run = ROOT / f"Saved/Experiments/Run_{item['run_id']}"
    if not run.exists():
        return None
    if item['control'] == 'EmptySharedQ':
        result = validate_run(run)
        if not result['evaluation'] or result['episodes'] != 1:
            raise ValueError(f"Invalid empty-Q control Run_{item['run_id']}")
    else:
        summary = json.loads((run / 'run_summary.json').read_text(encoding='utf-8'))
        if not summary.get('Complete') or summary.get('ErrorCount') or summary.get('CompletedEpisodes') != 1:
            raise ValueError(f"Invalid scripted control Run_{item['run_id']}")
        result = {'episodes': 1}
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['scenario_seed'] != item['seed']:
        raise ValueError('Control seed mismatch')
    with next(run.rglob('episode_summary.csv')).open(newline='', encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 1 or int(rows[0]['EpisodeSeed']) != item['seed']:
        raise ValueError(f"Control Run_{item['run_id']} used the wrong physical evaluation seed")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('status', 'execute', 'evaluate', 'controls', 'report'))
    parser.add_argument('--max-runs', type=int, default=18)
    args = parser.parse_args()
    protocol = json.loads(PROTOCOL.read_text(encoding='utf-8'))
    jobs = list(plan(protocol))
    if args.action == 'status':
        for job in jobs:
            try:
                result = validated(job)
                print(job['run_id'], 'COMPLETE' if result else 'PENDING', result['actions'] if result else '')
            except Exception as error:
                print(job['run_id'], 'INVALID', error)
        return
    if args.action == 'report':
        complete = [validated(job) for job in jobs]
        evaluations = [validated_evaluation(item) for item in evaluation_plan(protocol)]
        controls = [validated_control(item) for item in control_plan(protocol)]
        print(json.dumps({'complete_runs': sum(item is not None for item in complete),
                          'completed_episodes': sum(item['episodes'] for item in complete if item),
                          'accepted_actions': sum(item['actions'] for item in complete if item),
                          'frozen_evaluations': sum(item is not None for item in evaluations),
                          'controls': sum(item is not None for item in controls)}, indent=2))
        return
    if not 1 <= args.max_runs <= (90 if args.action == 'evaluate' else 15 if args.action == 'controls' else 18):
        parser.error('--max-runs exceeds the predeclared matrix')
    if active_unreal():
        raise RuntimeError('Another Unreal process is active')
    with exclusive_experiment():
        count = 0
        if args.action == 'controls':
            if validated(jobs[0]) is None:
                raise RuntimeError('Initial empty Q checkpoint is unavailable')
            for item in control_plan(protocol):
                if validated_control(item):
                    continue
                print(f"Control Run_{item['run_id']} {item['control']} seed={item['seed']}", flush=True)
                subprocess.run(control_command(item), cwd=ROOT, check=True)
                print('Validated control', validated_control(item), flush=True)
                count += 1
                if count >= args.max_runs:
                    break
            return
        if args.action == 'evaluate':
            if any(validated(job) is None for job in jobs):
                raise RuntimeError('All 18 training runs must pass before frozen evaluation')
            for item in evaluation_plan(protocol):
                if validated_evaluation(item):
                    continue
                checkpoint = final_checkpoint(item['training'])
                print(f"Evaluating Run_{item['run_id']} from Run_{item['training']['run_id']} seed={item['seed']}", flush=True)
                subprocess.run(evaluation_command(item, checkpoint), cwd=ROOT, check=True)
                print('Validated frozen', validated_evaluation(item), flush=True)
                count += 1
                if count >= args.max_runs:
                    break
            return
        for job in jobs:
            if validated(job):
                continue
            print(f"Starting Run_{job['run_id']} v{job['version']} arenas={job['arenas']} seed={job['seed']}", flush=True)
            subprocess.run(command(job), cwd=ROOT, check=True)
            print('Validated', validated(job), flush=True)
            count += 1
            if count >= args.max_runs:
                break


if __name__ == '__main__':
    main()
