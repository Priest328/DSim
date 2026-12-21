"""Sequential, restart-aware executor for the frozen bounded PPO pilot."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import psutil

from ppo_natural_contract import validate as validate_training
from ppo_natural_episodes import MAP_SHA, ROOT, SCENARIO_SHA, ensure_idle, sha, write_json

CONFIG_PATH = Path(__file__).parent / 'configs/ppo_tactical_30_natural_v2.json'
SAVED = ROOT / 'Saved/Experiments'
STATUS = SAVED / 'ppo_30_pilot_status.json'
LOCK = SAVED / 'ppo_30_pilot.lock'


def config() -> dict:
    value = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    if value['status'] != 'ready_for_bounded_pilot' or value['protocol'] != 'natural_episode_rollout_v1':
        raise RuntimeError('PPO pilot gate is not READY')
    if value['map_sha256'] != MAP_SHA or value['scenario_sha256'] != SCENARIO_SHA:
        raise RuntimeError('PPO matrix does not match frozen map/scenario')
    if sha(ROOT / 'Content/Maps/L_TestMap.umap') != MAP_SHA or sha(ROOT / 'Python/DSimBridge/configs/tactical_medium_v2.json') != SCENARIO_SHA:
        raise RuntimeError('Frozen map/scenario changed')
    if value['training_seeds'] != [13023, 13021, 13022] or value['natural_episodes_per_seed'] != 30 or value['checkpoint_episodes'] != [0, 10, 30]:
        raise RuntimeError('Predeclared training matrix changed')
    return value


def run_dir(run_id: int) -> Path:
    return SAVED / f'Run_{run_id:03d}'


def training_ok(path: Path, expected_seed: int, expected_sha: str) -> dict:
    result = validate_training(path)
    manifest = json.loads((path / 'manifest.json').read_text(encoding='utf-8'))
    summary = json.loads((path / 'training_summary.json').read_text(encoding='utf-8'))
    checkpoints = json.loads((path / 'checkpoint_episodes.json').read_text(encoding='utf-8'))
    if (result['episodes'] != 30 or manifest['seed'] != expected_seed or manifest['git_status'] or
        manifest['git_sha'] != expected_sha or
        [record['episode'] for record in checkpoints['checkpoint_records']] != [0, 10, 30] or
        summary['accepted_transitions'] != summary['finalized_transitions'] or
        summary['accepted_transitions'] != summary['rollout_samples']):
        raise RuntimeError(f'Training contract mismatch: {path}')
    return result


def evaluation_ok(path: Path, checkpoint: Path, seed: int, expected_sha: str) -> dict:
    result = json.loads((path / 'evaluation.json').read_text(encoding='utf-8'))
    manifest = json.loads((path / 'manifest.json').read_text(encoding='utf-8'))
    if (not result['complete'] or len(result['episodes']) != 1 or
        result['episodes'][0]['episode_seed'] != seed or
        result['checkpoint_sha256_before'] != sha(checkpoint) or
        result['checkpoint_sha256_after'] != sha(checkpoint) or
        result['optimizer_steps_before'] != result['optimizer_steps_after'] or
        manifest['git_sha'] != expected_sha or manifest['git_status']):
        raise RuntimeError(f'Frozen evaluation contract mismatch: {path}')
    return result


def command(*args: str, log_name: str):
    ensure_idle()
    log_path = ROOT / 'Saved/Logs' / log_name
    with log_path.open('w', encoding='utf-8') as output:
        result = subprocess.run([sys.executable, str(Path(__file__).parent / 'ppo_natural_episodes.py'), *args],
                                cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        raise RuntimeError(f'PPO child failed with exit {result.returncode}: {log_path}')


def update(**fields):
    prior = json.loads(STATUS.read_text(encoding='utf-8')) if STATUS.exists() else {}
    write_json(STATUS, prior | fields)


def execute():
    matrix = config()
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True).strip():
        raise RuntimeError('Commit all source/config/report changes before the pilot')
    source_sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if LOCK.exists():
        previous = json.loads(LOCK.read_text(encoding='utf-8'))
        if psutil.pid_exists(previous['pid']):
            raise RuntimeError(f'PPO pilot batch already active: PID {previous["pid"]}')
        LOCK.unlink()  # stale control lock after a machine interruption; raw Runs are untouched
    descriptor = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
        json.dump({'pid': os.getpid(), 'git_sha': source_sha, 'config_sha256': sha(CONFIG_PATH)}, output)
    try:
        update(stage='training', git_sha=source_sha, config_sha256=sha(CONFIG_PATH), error=None)
        for seed, run_id in zip(matrix['training_seeds'], matrix['training_run_ids']):
            path = run_dir(run_id)
            update(stage='training', active_run_id=run_id, training_seed=seed)
            if not path.exists():
                command('train', '--run-id', str(run_id), '--seed', str(seed), '--episodes', '30',
                        '--checkpoints', '10', '30', '--active-timer-clock',
                        log_name=f'PPO_Pilot_Run_{run_id}.stdout.log')
            training_ok(path, seed, source_sha)
            update(last_completed_training_run=run_id)
        update(stage='evaluation', active_run_id=None)
        for seed_index, train_run_id in enumerate(matrix['training_run_ids']):
            for checkpoint_index, episode in enumerate(matrix['checkpoint_episodes']):
                checkpoint = run_dir(train_run_id) / f'ppo_ep{episode:03d}.zip'
                for development_index, eval_seed in enumerate(matrix['development_episode_seeds']):
                    run_id = 9010 + 15*seed_index + 5*checkpoint_index + development_index
                    path = run_dir(run_id)
                    update(stage='evaluation', active_run_id=run_id, evaluation_seed=eval_seed)
                    if not path.exists():
                        command('evaluate', '--run-id', str(run_id), '--seed', str(eval_seed),
                                '--episodes', '1', '--checkpoint', str(checkpoint), '--active-timer-clock',
                                log_name=f'PPO_Pilot_Run_{run_id}.stdout.log')
                    evaluation_ok(path, checkpoint, eval_seed, source_sha)
                    update(last_completed_evaluation_run=run_id)
        update(stage='complete', active_run_id=None)
    except Exception as error:
        update(stage='stopped_on_failure', error=str(error))
        raise
    finally:
        LOCK.unlink(missing_ok=True)


def status():
    matrix = config()
    rows = []
    for seed, run_id in zip(matrix['training_seeds'], matrix['training_run_ids']):
        path = run_dir(run_id)
        summary = path / 'training_summary.json'
        episode_files = list(path.rglob('episode_summary.csv')) if path.exists() else []
        completed = sum(max(0, sum(1 for _ in file.open(encoding='utf-8')) - 1)
                        for file in episode_files)
        rows.append({'run_id': run_id, 'seed': seed,
                     'state': 'complete' if summary.exists() and json.loads(summary.read_text())['complete'] else
                              'incomplete' if path.exists() else 'not_started',
                     'completed_episodes': completed})
    print(json.dumps({'control': json.loads(STATUS.read_text()) if STATUS.exists() else None,
                      'training': rows, 'config_sha256': sha(CONFIG_PATH)}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('status', 'execute'))
    arguments = parser.parse_args()
    if arguments.mode == 'status': status()
    else: execute()
