"""Episode-boundary tabular recovery over cpp_smoke; never rewrites raw Runs.

PPO remains gated: existing SB3 ZIPs are not exact environment/RNG checkpoints.
"""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys

import psutil
from validate_thesis_training import ROOT, finite

CONFIG = ROOT / 'Python/DSimBridge/configs/thesis_recovery_v1.json'
OUT = ROOT / 'Saved/ThesisTrainingRecovery'
ALGORITHMS = ('episodic_q', 'td_q', 'sarsa', 'double_q')


def atomic_json(path, value):
    temp = path.with_suffix(path.suffix + '.pending')
    with temp.open('w', encoding='utf-8') as file:
        json.dump(value, file, indent=2)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temp, path)


def identity(config_hash, algorithm, seed):
    return f'{config_hash}:{algorithm}:{seed}'


def committed_progress(model_id, seed):
    records, latest, last = {}, None, 0
    for folder in sorted((ROOT / 'Saved/Experiments').glob('Run_*')):
        manifest_path = folder / 'manifest.json'
        if not manifest_path.exists():
            continue
        manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
        if manifest.get('checkpoint_identity') != model_id:
            continue
        summary_path = folder / 'run_summary.json'
        if summary_path.exists():
            summary = json.loads(summary_path.read_text())
            if summary['ErrorCount'] or summary.get('Status') == 'STOPPED_MEMORY_LIMIT':
                raise RuntimeError(f'Integrity/memory stop requires review: {folder}')
        failure_path = folder / 'failure_status.json'
        if failure_path.exists() and json.loads(failure_path.read_text())['status'] == 'FAILED_OOM':
            raise RuntimeError(f'OOM requires review: {folder}')
        candidates = sorted(folder.rglob('checkpoint_ep_*.json'))
        if not candidates:
            continue
        path = candidates[-1]
        value = json.loads(path.read_text(encoding='utf-8-sig'))
        finite(value)
        state = value['resume_state']
        if state['identity'] != model_id or state['version'] != 1:
            raise RuntimeError(f'Checkpoint identity mismatch: {path}')
        ep = int(state['last_completed_episode'])
        rows = list(csv.DictReader(io.StringIO(state['committed_episode_csv'])))
        assert rows and int(rows[-1]['EpisodeId']) == ep
        for row in rows:
            episode = int(row['EpisodeId'])
            assert row['SaveSucceeded'] == '1' and row['ErrorCount'] == '0'
            assert row['FinishReason'].split('::')[-1] in ('GoalReached', 'BotKilledByDrone', 'DroneCrashed', 'Timeout')
            assert int(row['EpisodeSeed']) == seed + (episode - 1) * 7919
            assert episode not in records, f'Duplicate committed episode {episode}'
            records[episode] = row
        if ep > last:
            last, latest = ep, path
    assert sorted(records) == list(range(1, last + 1)), 'Gap in committed episode ledger'
    return last, latest, records


def status(config_hash):
    result = []
    for algorithm in ALGORITHMS:
        for seed in (6100, 16100, 26100):
            count, checkpoint, records = committed_progress(identity(config_hash, algorithm, seed), seed)
            result.append(dict(algorithm=algorithm, seed=seed, completed_episodes=count,
                               checkpoint=str(checkpoint) if checkpoint else None,
                               executed_actions=sum(int(row['ExecutedActions']) for row in records.values())))
    return dict(tabular=result, completed_episodes=sum(r['completed_episodes'] for r in result),
                target_episodes=3600, ppo_valid_steps=0, ppo_target_valid_steps=20480,
                ppo_status='BLOCKED_EXACT_RESUME_NOT_VALIDATED')


def execute(config_hash):
    import msvcrt
    OUT.mkdir(exist_ok=True, parents=True)
    # OS releases this lock after power loss; no stale PID lock deletion required.
    with (OUT / 'batch.lock').open('a+b') as lock:
        lock.seek(0)
        if not lock.read(1):
            lock.write(b'0'); lock.flush()
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        for process in psutil.process_iter(['pid', 'name', 'cmdline']):
            if process.pid == os.getpid():
                continue
            command = ' '.join(process.info['cmdline'] or [])
            if ('UnrealEditor' in (process.info['name'] or '') and str(ROOT).lower() in command.lower()) or (
                'thesis_training_batch.py' in command and 'execute' in command):
                raise RuntimeError(f'Existing experiment process: {process.pid}')
        config = json.loads(CONFIG.read_text())
        assert config['status'] == 'tabular_resume_verified', 'Runtime recovery gate not passed'
        assert config['checkpoint_runtime_git_sha'] == subprocess.check_output(
            ['git', 'rev-parse', config['checkpoint_runtime_git_sha']], cwd=ROOT, text=True).strip()
        assert hashlib.sha256((ROOT / 'Content/Maps/L_TestMap.umap').read_bytes()).hexdigest() == config['map_sha256']
        # Prevent silent drift in simulation code from the tested baseline.
        subprocess.run(['git', 'diff', '--exit-code', config['checkpoint_runtime_git_sha'], '--',
                        'Source', 'Config', 'Content', 'DSim.uproject'], cwd=ROOT, check=True)
        sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        execution = OUT / 'execution_manifest.json'
        if execution.exists():
            previous = json.loads(execution.read_text())
            assert previous['config_sha256'] == config_hash and previous['git_sha'] == sha, 'Frozen batch identity changed'
        else:
            atomic_json(execution, dict(config_sha256=config_hash, git_sha=sha, python=sys.version,
                map_sha256=config['map_sha256'], checkpoint_runtime_git_sha=config['checkpoint_runtime_git_sha'],
                tabular_target_episodes=3600, ppo_target_valid_steps=20480, ppo_auto_start=False))
        for index, algorithm in enumerate(ALGORITHMS):
            for seed in (6100, 16100, 26100):
                model_id = identity(config_hash, algorithm, seed)
                done, checkpoint, _ = committed_progress(model_id, seed)
                if done == 300:
                    continue
                assert 0 <= done < 300
                if shutil.disk_usage(ROOT).free < 25 * 1024**3:
                    raise RuntimeError('Less than 25 GiB free; preserving checkpoints and stopping')
                assert hashlib.sha256(CONFIG.read_bytes()).hexdigest() == config_hash
                assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip() == sha
                used = [int(p.name[4:]) for p in (ROOT / 'Saved/Experiments').glob('Run_*') if p.name[4:].isdigit()]
                run = max([1299] + used) + 1
                command = [sys.executable, str(Path(__file__).with_name('cpp_smoke.py')),
                    '--run-id', str(run), '--pair-limit', '1', '--only-pair', '0', '--algorithm-source', str(index),
                    '--episodes', str(300-done), '--time-scale', '1', '--timeout', '28800',
                    '--reward-version', '2', '--stable-cover', '--difficulty', 'Medium', '--difficulty-pairs', '0',
                    '--scenario-seed', str(seed), '--save-training', '--exact-episode-limit', '--seeded-training-rng',
                    '--parallel-seed-interleave', '--memory-audit', '--memory-headroom-gb', '4',
                    '--process-commit-limit-gb', '10', '--checkpoint-identity', model_id,
                    '--config-sha256', config_hash]
                if checkpoint:
                    command.extend(['--resume-checkpoint', str(checkpoint)])
                atomic_json(OUT / 'status.json', dict(status='RUNNING', run_id=run, algorithm=algorithm,
                                                     seed=seed, resumed_after_episode=done, git_sha=sha))
                with (ROOT / 'Saved/Logs' / f'RecoveryBatch_{run}.log').open('x') as log:
                    subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
                assert committed_progress(model_id, seed)[0] == 300
                atomic_json(OUT / 'progress.json', status(config_hash))
        atomic_json(OUT / 'status.json', dict(status='TABULAR_COMPLETE_PPO_RESUME_GATE', **status(config_hash)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['status', 'execute'])
    args = parser.parse_args()
    digest = hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    if args.mode == 'status':
        print(json.dumps(status(digest), indent=2))
    else:
        execute(digest)
