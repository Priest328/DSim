"""Audit and summarize the predeclared Tactical Medium episode-aligned study.

All outputs are derived from immutable Run CSV/JSON/logs. No UE runs are started.
"""

import argparse
import csv
import hashlib
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPAWN = re.compile(r'\[AutonomousHornbeamProbe\] episode=(\d+).*?bot_start=X=([-\d.]+) Y=([-\d.]+).*?goal=X=([-\d.]+) Y=([-\d.]+)')
SIGHT = re.compile(r'\[TacticalSight\] episode=(\d+) arena=(\d+) world=([\d.]+) blocked=(\d+) hit_actor=(\S+)')


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def read_csv(path: Path) -> list[dict]:
    with path.open(newline='', encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError(f'No rows for {path.name}')
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run_files(run_id: int) -> tuple[Path, dict, dict, list[dict]]:
    run = ROOT / 'Saved' / 'Experiments' / f'Run_{run_id}'
    summary = json.loads((run / 'run_summary.json').read_text(encoding='utf-8'))
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    paths = list(run.rglob('episode_summary.csv'))
    if len(paths) != 1:
        raise ValueError(f'Run_{run_id}: expected one arena CSV, got {len(paths)}')
    rows = read_csv(paths[0])
    if not summary.get('Complete') or summary.get('ErrorCount') != 0 or len(rows) != summary['CompletedEpisodes']:
        raise ValueError(f'Run_{run_id}: incomplete or inconsistent episodes')
    identities = [(int(r['RunId']), int(r['PairIndex']), int(r['EpisodeId'])) for r in rows]
    if len(set(identities)) != len(rows) or any(x[0] != run_id or x[1] != 0 for x in identities):
        raise ValueError(f'Run_{run_id}: duplicate or mixed episode identity')
    if sum(int(r['ExecutedActions']) for r in rows) != summary['ExecutedActions']:
        raise ValueError(f'Run_{run_id}: executed-action mismatch')
    for row in rows:
        for field in ('TotalReward', 'EpisodeDuration', 'EpisodeWallSeconds', 'ActionsPerSecond'):
            if not math.isfinite(float(row[field])):
                raise ValueError(f'Run_{run_id}: nonfinite {field}')
    return run, summary, manifest, rows


def episode_geometry(run_id: int) -> tuple[dict[int, tuple[float, ...]], dict[int, float]]:
    log = ROOT / 'Saved' / 'Logs' / f'DSim_Cpp_{run_id}.log'
    starts = {}
    samples = defaultdict(list)
    with log.open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            if '[AutonomousHornbeamProbe]' in line:
                match = SPAWN.search(line)
                if match:
                    starts[int(match[1])] = tuple(float(match[i]) for i in range(2, 6))
            elif '[TacticalSight]' in line:
                match = SIGHT.search(line)
                if match and int(match[2]) == 0:
                    samples[int(match[1])].append((float(match[3]), match[4] == '1', match[5]))
    covered = {}
    for episode, series in samples.items():
        # A lower-bound sampled estimate: status at t_i covers only the next observed interval.
        # Cap intervals to 0.3 s so reset/logging gaps are never credited as protection.
        covered[episode] = sum(min(max(0.0, nxt[0] - now[0]), 0.3)
                               for now, nxt in zip(series, series[1:])
                               if now[1] and now[2].startswith('BP_Cover'))
    return starts, covered


def episode_metrics(run_id: int, expected_seeds: list[int], study: dict) -> list[dict]:
    run, summary, manifest, rows = run_files(run_id)
    if manifest['git_status'] or manifest['sha256']['Content\\Maps\\L_TestMap.umap'].upper() != study['map_sha256']:
        raise ValueError(f'Run_{run_id}: dirty or different map')
    if manifest['fixed_simulation_fps'] != 60 or manifest['fixed_clock_mode'] != 'paced':
        raise ValueError(f'Run_{run_id}: wrong clock')
    if [int(r['EpisodeSeed']) for r in rows] != expected_seeds:
        raise ValueError(f'Run_{run_id}: unexpected episode seeds')
    starts, covered = episode_geometry(run_id)
    steps = defaultdict(list)
    trace = run / 'step_trace.csv'
    if not trace.exists():
        raise ValueError(f'Run_{run_id}: missing step trace')
    for step in read_csv(trace):
        steps[int(step['episode_id'])].append(step)
    results = []
    for row in rows:
        episode = int(row['EpisodeId'])
        if episode not in starts or not steps[episode]:
            raise ValueError(f'Run_{run_id}: missing geometry trace episode {episode}')
        bx, by, gx, gy = starts[episode]
        last = steps[episode][-1]
        initial_distance = math.hypot(gx - bx, gy - by)
        final_distance = math.hypot(gx - float(last['bot_x']), gy - float(last['bot_y']))
        results.append({
            'RunId': run_id, 'EpisodeId': episode, 'EpisodeSeed': int(row['EpisodeSeed']),
            'FinishReason': row['FinishReason'].split('::')[-1],
            'Return': float(row['TotalReward']), 'SimSeconds': float(row['EpisodeDuration']),
            'ExecutedActions': int(row['ExecutedActions']),
            'TowardGoal': int(row['TowardGoalCount']), 'TowardCover': int(row['TowardCoverCount']),
            'RandomMove': int(row['RandomMoveCount']),
            'GoalProgressCm': initial_distance - final_distance,
            'SampledCoverBlockedSeconds': covered.get(episode, 0.0),
        })
    return results


def summarize(rows: list[dict], **identity) -> dict:
    n = len(rows)
    counts = Counter(r['FinishReason'] for r in rows)
    result = dict(identity)
    result.update({'EvalEpisodes': n, 'GoalReached': counts['GoalReached'],
                   'BotKilledByDrone': counts['BotKilledByDrone'],
                   'DroneCrashed': counts['DroneCrashed'], 'Timeout': counts['Timeout'],
                   'GoalRate': counts['GoalReached'] / n})
    for column, output in [('Return', 'MeanReturn'), ('SimSeconds', 'MeanSimSeconds'),
                           ('GoalProgressCm', 'MeanGoalProgressCm'),
                           ('SampledCoverBlockedSeconds', 'MeanSampledCoverBlockedSeconds')]:
        result[output] = statistics.mean(r[column] for r in rows)
    for action in ('TowardGoal', 'TowardCover', 'RandomMove'):
        result[action + 'Count'] = sum(r[action] for r in rows)
    return result


def make_plots(models: list[dict], output: Path) -> None:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    for axis, filename, xlabel in [('CompletedTrainingEpisodes', 'success_by_episodes.png', 'Completed natural training episodes'),
                                   ('ActualCommittedUpdates', 'success_by_updates.png', 'Actual committed Q updates')]:
        fig, ax = plt.subplots(figsize=(7, 4.5))
        colors = {1: '#1761a0', 2: '#ba4f17'}
        for version in (1, 2):
            subset = [r for r in models if r['StateVersion'] == version]
            for seed in sorted({r['TrainingSeed'] for r in subset}):
                points = sorted((r for r in subset if r['TrainingSeed'] == seed), key=lambda r: r['CompletedTrainingEpisodes'])
                ax.scatter([p[axis] for p in points], [p['GoalRate'] for p in points],
                           color=colors[version], alpha=0.65, s=35)
                if axis == 'CompletedTrainingEpisodes':
                    ax.plot([p[axis] for p in points], [p['GoalRate'] for p in points],
                            color=colors[version], alpha=0.25, linewidth=1)
        ax.scatter([], [], color=colors[1], label='shared-Q v1')
        ax.scatter([], [], color=colors[2], label='threat-aware v2')
        ax.set(xlabel=xlabel, ylabel='Frozen GoalReached fraction (2 development episodes)', ylim=(-0.05, 1.05))
        ax.grid(alpha=0.25)
        ax.legend()
        fig.tight_layout()
        fig.savefig(output / filename, dpi=160)
        plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, default=ROOT / 'Python/DSimBridge/configs/tactical_medium_episode_learning_v1.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'Saved/TacticalEpisodeLearning')
    args = parser.parse_args()
    study = json.loads(args.config.read_text(encoding='utf-8'))
    if sha256(ROOT / study['scenario_config']) != study['scenario_sha256'] or sha256(ROOT / 'Content/Maps/L_TestMap.umap') != study['map_sha256']:
        raise ValueError('Frozen scenario or map hash changed')
    training = study['training']
    evaluation = study['evaluation']
    eval_seeds = evaluation['expected_episode_seeds']
    train_rows, model_rows, episode_rows = [], [], []
    source_shas = set()
    for index, run_id in enumerate(training['run_ids']):
        version = training['state_versions'][index % 2]
        seed = training['seed_bases'][index // 2]
        run, summary, manifest, rows = run_files(run_id)
        source_shas.add(manifest['git_sha'])
        if (manifest['scenario_seed'] != seed or manifest['shared_q_state_version'] != version or
                summary['GlobalQUpdates'] != summary['ExecutedActions'] or len(rows) != 5):
            raise ValueError(f'Run_{run_id}: training contract mismatch')
        expected_train_seeds = [seed + 7919 * k for k in range(5)]
        if [int(r['EpisodeSeed']) for r in rows] != expected_train_seeds:
            raise ValueError(f'Run_{run_id}: training seed sequence mismatch')
        selected = json.loads((run / 'checkpoint_episodes.json').read_text(encoding='utf-8'))['snapshots']
        if [x['completed_episodes'] for x in selected] != [2, 5]:
            raise ValueError(f'Run_{run_id}: checkpoint episodes mismatch')
        for checkpoint_index, selected_cp in enumerate(selected):
            episode = selected_cp['completed_episodes']
            cp = run / selected_cp['checkpoint']
            if sha256(cp) != selected_cp['checkpoint_sha256'].upper():
                raise ValueError(f'Run_{run_id}: checkpoint hash mismatch')
            actual = sum(int(r['ExecutedActions']) for r in rows[:episode])
            if actual != selected_cp['actual_committed_updates']:
                raise ValueError(f'Run_{run_id}: checkpoint updates mismatch')
            train_rows.append({
                'TrainingRunId': run_id, 'TrainingSeed': seed, 'StateVersion': version,
                'CompletedTrainingEpisodes': episode, 'ActualCommittedUpdates': actual,
                'TrainingGoalReached': sum('GoalReached' in r['FinishReason'] for r in rows[:episode]),
                'TrainingBotKilled': sum('BotKilledByDrone' in r['FinishReason'] for r in rows[:episode]),
                'TrainingDroneCrashed': sum('DroneCrashed' in r['FinishReason'] for r in rows[:episode]),
                'TrainingTimeout': sum('Timeout' in r['FinishReason'] for r in rows[:episode]),
                'TrainingSimSeconds': sum(float(r['EpisodeDuration']) for r in rows[:episode]),
                'CumulativeEpisodeWallSeconds': sum(float(r['EpisodeWallSeconds']) for r in rows[:episode]),
                'FullRunWallSeconds': summary['WallSeconds'] if episode == 5 else '',
                'PolicyVersion': selected_cp['policy_version'], 'QHashSHA1': selected_cp['q_hash_sha1'],
                'CheckpointSHA256': selected_cp['checkpoint_sha256'],
            })
            eval_id = evaluation['run_ids'][index * 2 + checkpoint_index]
            eval_run, eval_summary, eval_manifest, _ = run_files(eval_id)
            source_shas.add(eval_manifest['git_sha'])
            if (not eval_summary['SynchronizedQEvaluationOnly'] or eval_summary['GlobalQUpdates'] != 0 or
                    eval_manifest['shared_q_evaluation_checkpoint_sha256'].upper() != sha256(cp) or
                    Path(eval_manifest['shared_q_evaluation_checkpoint']).resolve() != cp.resolve()):
                raise ValueError(f'Run_{eval_id}: frozen checkpoint mismatch')
            measured = episode_metrics(eval_id, eval_seeds, study)
            episode_rows.extend([dict(TrainingRunId=run_id, TrainingSeed=seed,
                                      StateVersion=version, CompletedTrainingEpisodes=episode,
                                      ActualCommittedUpdates=actual, **m) for m in measured])
            model_rows.append(summarize(measured, TrainingRunId=run_id, EvaluationRunId=eval_id,
                                        TrainingSeed=seed, StateVersion=version,
                                        CompletedTrainingEpisodes=episode,
                                        ActualCommittedUpdates=actual))
    control_rows = []
    for label, run_id in [('TowardGoal', 8622), ('CoverThenGoal', 8623),
                          ('EmptyQ_v1', 8624), ('EmptyQ_v2', 8625)]:
        run, summary, manifest, _ = run_files(run_id)
        source_shas.add(manifest['git_sha'])
        if summary.get('GlobalQUpdates', 0) != 0:
            raise ValueError(f'Run_{run_id}: control updated Q')
        if label.startswith('EmptyQ'):
            cp = Path(manifest['shared_q_evaluation_checkpoint'])
            if sha256(cp) != manifest['shared_q_evaluation_checkpoint_sha256'].upper():
                raise ValueError(f'Run_{run_id}: empty Q changed')
            if json.loads(cp.read_text())['AppliedTransitions'] != 0:
                raise ValueError(f'Run_{run_id}: baseline Q is not empty')
        measured = episode_metrics(run_id, eval_seeds, study)
        control_rows.append(summarize(measured, Control=label, EvaluationRunId=run_id))
        episode_rows.extend([dict(Control=label, **m) for m in measured])
    if len(source_shas) != 1:
        raise ValueError(f'Mixed source revisions: {source_shas}')
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / 'training_checkpoints.csv', train_rows)
    write_csv(args.output / 'frozen_models.csv', model_rows)
    write_csv(args.output / 'controls.csv', control_rows)
    # Different row types are stored separately to preserve a consistent CSV schema.
    evaluation_episodes = [row for row in episode_rows if 'TrainingRunId' in row]
    control_episodes = [row for row in episode_rows if 'Control' in row]
    write_csv(args.output / 'frozen_episodes.csv', evaluation_episodes)
    write_csv(args.output / 'control_episodes.csv', control_episodes)
    paired = []
    for seed in training['seed_bases']:
        for episode in training['checkpoints_after_episodes']:
            v1 = next(r for r in model_rows if r['TrainingSeed'] == seed and r['CompletedTrainingEpisodes'] == episode and r['StateVersion'] == 1)
            v2 = next(r for r in model_rows if r['TrainingSeed'] == seed and r['CompletedTrainingEpisodes'] == episode and r['StateVersion'] == 2)
            paired.append({'TrainingSeed': seed, 'CompletedTrainingEpisodes': episode,
                           'V1Updates': v1['ActualCommittedUpdates'], 'V2Updates': v2['ActualCommittedUpdates'],
                           'V1GoalRate': v1['GoalRate'], 'V2GoalRate': v2['GoalRate'],
                           'V2MinusV1GoalRate': v2['GoalRate'] - v1['GoalRate'],
                           'V1MeanReturn': v1['MeanReturn'], 'V2MeanReturn': v2['MeanReturn'],
                           'V2MinusV1Return': v2['MeanReturn'] - v1['MeanReturn']})
    write_csv(args.output / 'paired_seed_differences.csv', paired)
    make_plots(model_rows, args.output)
    print(json.dumps({'study_config_sha256': sha256(args.config), 'source_sha': next(iter(source_shas)),
                      'training_runs': training['run_ids'], 'evaluation_runs': evaluation['run_ids'],
                      'control_runs': [8622, 8623, 8624, 8625], 'paired_seed_differences': paired}, indent=2))


if __name__ == '__main__':
    main()
