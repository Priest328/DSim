"""Run the predeclared Tactical Medium V2 frozen evaluation, one UE process at a time."""
import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
CONFIG = Path(__file__).with_name('configs') / 'tactical_extended_frozen_v1.json'
SMOKE = Path(__file__).with_name('cpp_smoke.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def rows(path):
    with path.open(newline='', encoding='utf-8-sig') as file:
        return list(csv.DictReader(file))


def ensure_ue_absent():
    for process in psutil.process_iter(['name']):
        if (process.info['name'] or '').lower() in {'unrealeditor.exe', 'unrealeditor-cmd.exe'}:
            raise RuntimeError(f'Another Unreal process is active: {process.pid}')


def source_policy(old_id):
    old = ROOT / 'Saved/Experiments' / f'Run_{old_id}'
    manifest = json.loads((old / 'manifest.json').read_text(encoding='utf-8'))
    if old_id <= 8621:
        checkpoint = Path(manifest['shared_q_evaluation_checkpoint'])
        expected = manifest['shared_q_evaluation_checkpoint_sha256'].upper()
        if digest(checkpoint) != expected:
            raise RuntimeError(f'Checkpoint modified: {checkpoint}')
        return checkpoint, int(manifest['shared_q_state_version']), None, expected
    if old_id in (8624, 8625):
        checkpoint = Path(manifest['shared_q_evaluation_checkpoint'])
        expected = manifest['shared_q_evaluation_checkpoint_sha256'].upper()
        if digest(checkpoint) != expected:
            raise RuntimeError(f'Empty checkpoint modified: {checkpoint}')
        return checkpoint, int(manifest['shared_q_state_version']), None, expected
    return None, None, 'TowardGoal' if old_id == 8622 else 'CoverThenGoal', None


def command(run_id, seed, old_id):
    checkpoint, state, scripted, _ = source_policy(old_id)
    common = [sys.executable, str(SMOKE), '--run-id', str(run_id), '--scenario-seed', str(seed),
              '--episodes', '1', '--time-scale', '1', '--pair-limit', '1', '--benchmark-arenas', '1',
              '--all-pairs-rl', '--difficulty', 'Medium', '--difficulty-pairs', '0',
              '--reward-version', '2', '--observation-version', '2', '--stable-cover',
              '--seeded-training-rng', '--exact-episode-limit', '--fixed-simulation-fps', '60',
              '--fixed-clock-mode', 'paced', '--trace-fixed-steps', '--trace-navigation',
              '--quantize-nav-block-detection', '--deterministic-bt-service', '--quantize-fixed-timers',
              '--drone-physical-collision', '--autonomous-hornbeam-probe',
              '--drone-local-avoidance-probe', '--autonomous-cover-attack-probe',
              '--autonomous-exposed-route-probe', '--tactical-goal-v2',
              '--tactical-goal-distance-cm', '3000', '--tactical-lateral-offset-cm', '600',
              '--tactical-bot-speed', '-1', '--attack-dive-version', '2',
              '--attack-v2-horizon', '1.5', '--attack-v2-correction', '0.1',
              '--attack-v2-turn-rate', '180', '--attack-v2-duration', '3',
              '--attack-v2-aim-offset-z', '-32', '--tactical-sight-audit', '--timeout', '180']
    if checkpoint:
        return common + ['--shared-q', '--sync-episodes', '1', '--hybrid-tactical-medium-pilot',
                         '--shared-q-state-version', str(state), '--shared-q-evaluation-checkpoint',
                         str(checkpoint), '--shared-q-epsilon', '0', '--shared-q-action-audit']
    return common + ['--scripted-policy', scripted]


def validate(run_id, seed, old_id, config):
    path = ROOT / 'Saved/Experiments' / f'Run_{run_id}'
    manifest = json.loads((path / 'manifest.json').read_text(encoding='utf-8'))
    summary = json.loads((path / 'run_summary.json').read_text(encoding='utf-8'))
    episode_files = list(path.rglob('episode_summary.csv'))
    if len(episode_files) != 1:
        raise RuntimeError(f'Run_{run_id}: expected exactly one arena summary')
    episode = rows(episode_files[0])
    cp, state, scripted, expected = source_policy(old_id)
    if not (summary['Complete'] and summary['ErrorCount'] == 0 and summary['CompletedEpisodes'] == 1
            and len(episode) == 1 and int(episode[0]['EpisodeSeed']) == seed
            and manifest['sha256']['Content\\Maps\\L_TestMap.umap'].upper() == config['map_sha256']
            and manifest['fixed_simulation_fps'] == 60 and manifest['fixed_clock_mode'] == 'paced'
            and manifest['attack_dive_version'] == 2):
        raise RuntimeError(f'Run_{run_id} failed completion/seed/condition validation')
    if cp and (summary['GlobalQUpdates'] != 0 or digest(cp) != expected or
               manifest['shared_q_evaluation_checkpoint_sha256'].upper() != expected or
               manifest['shared_q_state_version'] != state):
        raise RuntimeError(f'Run_{run_id} modified or misidentified its frozen policy')
    return {'RunId': run_id, 'SourceRunId': old_id, 'EpisodeSeed': seed,
            'FinishReason': episode[0]['FinishReason'], 'Return': episode[0]['TotalReward'],
            'SimSeconds': episode[0]['EpisodeDuration'], 'ExecutedActions': episode[0]['ExecutedActions'],
            'CheckpointSHA256': expected or '', 'GitSHA': manifest['git_sha']}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('status', 'execute'))
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    if digest(ROOT / 'Content/Maps/L_TestMap.umap') != config['map_sha256'] or \
       digest(ROOT / 'Python/DSimBridge/configs/tactical_medium_v2.json') != config['scenario_sha256']:
        raise RuntimeError('Frozen map/scenario hash changed')
    policies = config['frozen_evaluation_run_ids'] + config['control_run_ids']
    jobs = [(8700 + 7 * index + offset, seed, old)
            for index, old in enumerate(policies) for offset, seed in enumerate(config['new_seeds'])]
    completed = []
    for run_id, seed, old in jobs:
        path = ROOT / 'Saved/Experiments' / f'Run_{run_id}'
        if path.exists():
            completed.append(validate(run_id, seed, old, config))
            continue
        if args.mode == 'status' or args.dry_run:
            print(f'PENDING Run_{run_id}: source={old} seed={seed}')
            continue
        ensure_ue_absent()
        cmd = command(run_id, seed, old)
        print(f'START Run_{run_id} source={old} seed={seed}', flush=True)
        subprocess.run(cmd, cwd=ROOT, check=True)
        completed.append(validate(run_id, seed, old, config))
        print(f'COMPLETE {len(completed)}/{len(jobs)} Run_{run_id}', flush=True)
    print(f'Validated {len(completed)}/{len(jobs)} new one-episode Runs')
    if len(completed) == len(jobs):
        output = ROOT / 'Saved/TacticalExtendedFrozen'
        output.mkdir(parents=True, exist_ok=True)
        target = output / 'run_index.csv'
        if not target.exists():
            with target.open('w', newline='', encoding='utf-8') as file:
                writer = csv.DictWriter(file, fieldnames=list(completed[0]))
                writer.writeheader()
                writer.writerows(completed)


if __name__ == '__main__':
    main()
