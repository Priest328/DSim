"""Index natural episode-boundary Q snapshots without altering the live learner.

Targets are lower bounds on committed updates, not exact transition budgets.
The engine already saves an atomic policy snapshot after every published barrier.
"""

import hashlib
import json
import os
from pathlib import Path


def select_boundary_checkpoints(run: Path, targets: tuple[int, ...]) -> dict:
    if not targets or tuple(sorted(set(targets))) != targets or targets[0] <= 0:
        raise ValueError('Targets must be positive, unique and increasing')
    summary = json.loads((run / 'run_summary.json').read_text(encoding='utf-8'))
    if not summary.get('Complete') or summary.get('ErrorCount') != 0 or summary.get('ActiveArenaCount') != 1:
        raise ValueError('A complete error-free single-arena run is required')
    snapshots = []
    for path in sorted(run.glob('shared_q_policy_v*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        collectors = data.get('Collectors', [])
        if len(collectors) != 1:
            raise ValueError(f'Unexpected collector count in {path}')
        collector = collectors[0]
        updates = data['AppliedTransitions']
        if updates != collector['CommittedUpdates'] or updates != collector['ExecutedActions']:
            raise ValueError(f'Uncommitted transitions in {path}')
        if updates and (not collector['LastTerminal'] or collector['LastEpisode'] != collector['CompletedEpisodes']):
            raise ValueError(f'Snapshot is not at an episode boundary: {path}')
        snapshots.append((updates, path, data, collector))
    if not snapshots or any(a[0] > b[0] or a[2]['PolicyVersion'] >= b[2]['PolicyVersion']
                            for a, b in zip(snapshots, snapshots[1:])):
        raise ValueError('Missing or unordered policy snapshots')
    selected = []
    previous_actual = 0
    for target in targets:
        matches = [item for item in snapshots if item[0] >= target]
        if not matches:
            raise ValueError(f'Run did not reach checkpoint target {target}')
        actual, path, data, collector = matches[0]
        if actual <= previous_actual:
            raise ValueError('Targets resolve to the same episode boundary')
        previous_actual = actual
        selected.append({
            'requested_min_committed_updates': target,
            'actual_committed_updates': actual,
            'policy_version': data['PolicyVersion'],
            'episode_id': collector['LastEpisode'],
            'published_to_actors': collector['PolicyVersion'] == data['PolicyVersion'],
            'checkpoint': path.name,
            'checkpoint_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'q_hash_sha1': data['QHashSHA1'],
        })
    return {'protocol': 'episode_boundary_v1', 'run_id': summary['RunId'],
            'git_sha': summary['GitSHA'], 'snapshots': selected}


def write_boundary_index(run: Path, targets: tuple[int, ...]) -> Path:
    index = select_boundary_checkpoints(run, targets)
    destination = run / 'checkpoint_targets.json'
    temporary = run / 'checkpoint_targets.json.tmp'
    if destination.exists() or temporary.exists():
        raise FileExistsError(destination)
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump(index, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, destination)
    return destination
