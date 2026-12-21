"""Generate source-linked tables from validated Hybrid Medium pilot artifacts."""
import csv
import json
import math
import statistics
from collections import Counter
from pathlib import Path

from final_experiment_control import ROOT
from hybrid_medium_30_pilot import (PROTOCOL, plan, evaluation_plan, control_plan,
                                    validated, validated_evaluation, validated_control)

OUT = ROOT / 'Saved/ThesisFinalResults/HybridMedium30Pilot'


def episodes(run_id):
    run = ROOT / f'Saved/Experiments/Run_{run_id}'
    rows = []
    for path in sorted(run.rglob('episode_summary.csv')):
        with path.open(newline='', encoding='utf-8') as handle:
            for row in csv.DictReader(handle):
                row['source_csv'] = str(path.relative_to(ROOT)).replace('\\', '/')
                rows.append(row)
    return rows


def csv_rows(path):
    with path.open(newline='', encoding='utf-8') as handle:
        return list(csv.DictReader(handle))


def sampled_episode_observations(run):
    """Decision-sampled visibility/progress; this is not continuous cover time."""
    path = run / 'transition_trace.csv'
    if not path.exists():
        return {}
    by_episode = {}
    for row in csv_rows(path):
        values = [float(value) for value in row['observation'].split('|')]
        if len(values) != 13:
            raise ValueError(f'Observation V2 mismatch in {path}')
        key = (int(row['pair_index']), int(row['episode_id']))
        record = by_episode.setdefault(key, {'decision_samples': 0, 'protected_samples': 0,
                                             'cover_reached_samples': 0, 'initial_goal_distance_cm': None,
                                             'last_goal_distance_cm': None})
        record['decision_samples'] += 1
        record['protected_samples'] += values[12] > 0.5
        record['cover_reached_samples'] += int(row['cover_reached'])
        distance = math.hypot(values[0], values[1]) * 10000
        if record['initial_goal_distance_cm'] is None:
            record['initial_goal_distance_cm'] = distance
        record['last_goal_distance_cm'] = distance
    return by_episode


def write_csv(path, rows):
    if not rows:
        raise ValueError(f'No rows for {path.name}')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def generate(require_complete=True):
    protocol = json.loads(PROTOCOL.read_text(encoding='utf-8'))
    train_rows, train_episodes, eval_rows, control_rows = [], [], [], []
    for job in plan(protocol):
        try:
            result = validated(job)
        except (ValueError, FileNotFoundError):
            if require_complete:
                raise
            result = None
        if not result:
            if require_complete:
                raise ValueError(f"Training Run_{job['run_id']} is pending")
            continue
        run = ROOT / f"Saved/Experiments/Run_{job['run_id']}"
        summary = json.loads((run / 'run_summary.json').read_text(encoding='utf-8'))
        manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
        rows = episodes(job['run_id'])
        sampled = sampled_episode_observations(run)
        per_pair = Counter(int(row['PairIndex']) for row in rows)
        if [per_pair[i] for i in range(job['arenas'])] != job['budgets']:
            raise ValueError(f"Run_{job['run_id']} has wrong per-pair natural episode allocation")
        finish = Counter(row['FinishReason'].split('::')[-1] for row in rows)
        checkpoint = sorted(run.glob('shared_q_policy_v*.json'))[-1]
        transitions = csv_rows(run / 'shared_q_transitions.csv')
        states_by_pair = [len({row['State'] for row in transitions if int(row['PairIndex']) == i})
                          for i in range(job['arenas'])]
        barrier_phases = csv_rows(run / 'shared_q_barrier_phases.csv')
        barrier_rows = csv_rows(run / 'shared_q_barriers.csv')
        last_wait = {int(row['PairIndex']): float(row['PairWaitingWallSeconds']) for row in barrier_rows}
        for row in rows:
            observation = sampled.get((int(row['PairIndex']), int(row['EpisodeId'])), {})
            train_episodes.append({'RunId': job['run_id'], 'StateVersion': job['version'],
                                   'ArenaCount': job['arenas'], 'TrainingSeed': job['seed'],
                                   'PairIndex': row['PairIndex'], 'EpisodeId': row['EpisodeId'],
                                   'EpisodeSeed': row['EpisodeSeed'], 'FinishReason': row['FinishReason'],
                                   'Return': row['TotalReward'], 'SimulatedSeconds': row['EpisodeDuration'],
                                   'AcceptedTransitions': row['ExecutedActions'],
                                   'TowardGoal': row['TowardGoalCount'], 'TowardCover': row['TowardCoverCount'],
                                   'RandomMove': row['RandomMoveCount'],
                                   'DecisionSamples': observation.get('decision_samples', ''),
                                   'ProtectedDecisionSamples': observation.get('protected_samples', ''),
                                   'CoverReachedSamples': observation.get('cover_reached_samples', ''),
                                   'SampledGoalProgressCm': observation['initial_goal_distance_cm'] - observation['last_goal_distance_cm']
                                       if observation else '',
                                   'SourceCSV': row['source_csv'],
                                   'SourceTransitionTrace': str((run / 'transition_trace.csv').relative_to(ROOT)).replace('\\', '/')})
        train_rows.append({
            'RunId': job['run_id'], 'GitSHA': manifest['git_sha'],
            'ScenarioSHA256': manifest['config_sha256'], 'StateVersion': job['version'],
            'ArenaCount': job['arenas'], 'TrainingSeed': job['seed'],
            'Episodes': len(rows), 'EpisodesByPair': ';'.join(str(per_pair[i]) for i in range(job['arenas'])),
            'AcceptedTransitions': summary['ExecutedActions'], 'CommittedUpdates': summary['GlobalQUpdates'],
            'TransitionsByPair': ';'.join(map(str, summary['SynchronizedQTransitionsByPair'])),
            'DistinctStartStatesByPair': ';'.join(map(str, states_by_pair)),
            'FinalQStates': len(json.loads(checkpoint.read_text(encoding='utf-8'))['QEntries']),
            'InitialQHashSHA1': summary['InitialQHashSHA1'],
            'FinalQHashSHA1': summary['FinalQHashSHA1'],
            'SourceSnapshotSHA256': manifest['source_snapshot_sha256'],
            'UnattributedRewardTotal': summary['UnattributedRewardTotal'],
            'GoalReached': finish['GoalReached'], 'BotKilledByDrone': finish['BotKilledByDrone'],
            'DroneCrashed': finish['DroneCrashed'], 'Timeout': finish['Timeout'],
            'MeanReturn': sum(float(row['TotalReward']) for row in rows) / len(rows),
            'ActiveWallSeconds': summary['WallSeconds'],
            'EndToEndWallSeconds': json.loads((run / 'run_metrics.json').read_text())['wall_seconds'],
            'EpisodesPerActiveSecond': len(rows) / summary['WallSeconds'],
            'TransitionsPerActiveSecond': summary['ExecutedActions'] / summary['WallSeconds'],
            'AverageCpuPercentNormalized': summary['AverageCpuPercent'],
            'PeakRamMB': summary['PeakRamMB'],
            'BarrierCount': summary['BarrierCount'], 'CoreBarrierWallSeconds': summary['BarrierWallSeconds'],
            'FullBarrierPhaseWallSeconds': sum(float(row['TotalBarrierSeconds']) for row in barrier_phases),
            'CumulativeWaitSecondsByPair': ';'.join(str(last_wait.get(i, 0)) for i in range(job['arenas'])),
            'CheckpointPath': str(checkpoint.relative_to(ROOT)).replace('\\', '/'),
            'ManifestPath': str((run / 'manifest.json').relative_to(ROOT)).replace('\\', '/')})
    for item in evaluation_plan(protocol):
        try:
            result = validated_evaluation(item)
        except (ValueError, FileNotFoundError):
            if require_complete:
                raise
            result = None
        if not result:
            if require_complete:
                raise ValueError(f"Frozen Run_{item['run_id']} is pending")
            continue
        run = ROOT / f"Saved/Experiments/Run_{item['run_id']}"
        manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
        sampled = sampled_episode_observations(run)
        for row in episodes(item['run_id']):
            observation = sampled.get((int(row['PairIndex']), int(row['EpisodeId'])), {})
            eval_rows.append({'RunId': item['run_id'], 'TrainingRunId': item['training']['run_id'],
                              'EvaluationGitSHA': manifest['git_sha'],
                              'CheckpointSHA256': manifest['shared_q_evaluation_checkpoint_sha256'],
                              'StateVersion': item['training']['version'], 'ArenaCount': item['training']['arenas'],
                              'TrainingSeed': item['training']['seed'], 'EvaluationSeed': item['seed'],
                              'FinishReason': row['FinishReason'], 'Return': row['TotalReward'],
                              'SimulatedSeconds': row['EpisodeDuration'], 'TowardGoal': row['TowardGoalCount'],
                              'TowardCover': row['TowardCoverCount'], 'RandomMove': row['RandomMoveCount'],
                              'DecisionSamples': observation.get('decision_samples', ''),
                              'ProtectedDecisionSamples': observation.get('protected_samples', ''),
                              'SampledGoalProgressCm': observation['initial_goal_distance_cm'] - observation['last_goal_distance_cm']
                                  if observation else '',
                              'SourceCSV': row['source_csv'],
                              'SourceManifest': str((run / 'manifest.json').relative_to(ROOT)).replace('\\', '/'),
                              'SourceTransitionTrace': str((run / 'transition_trace.csv').relative_to(ROOT)).replace('\\', '/')})
    for item in control_plan(protocol):
        try:
            result = validated_control(item)
        except (ValueError, FileNotFoundError):
            if require_complete:
                raise
            result = None
        if not result:
            if require_complete:
                raise ValueError(f"Control Run_{item['run_id']} is pending")
            continue
        run = ROOT / f"Saved/Experiments/Run_{item['run_id']}"
        manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
        for row in episodes(item['run_id']):
            control_rows.append({'RunId': item['run_id'], 'Control': item['control'],
                                 'GitSHA': manifest['git_sha'],
                                 'EvaluationSeed': item['seed'], 'FinishReason': row['FinishReason'],
                                 'Return': row['TotalReward'], 'SimulatedSeconds': row['EpisodeDuration'],
                                 'TowardGoal': row['TowardGoalCount'], 'TowardCover': row['TowardCoverCount'],
                                 'RandomMove': row['RandomMoveCount'], 'SourceCSV': row['source_csv'],
                                 'SourceManifest': str((run / 'manifest.json').relative_to(ROOT)).replace('\\', '/')})
    if train_rows:
        write_csv(OUT / 'training_runs.csv', train_rows)
        write_csv(OUT / 'training_episodes.csv', train_episodes)
    if eval_rows:
        write_csv(OUT / 'frozen_evaluation.csv', eval_rows)
    if control_rows:
        write_csv(OUT / 'controls.csv', control_rows)
    if len(train_rows) == 18 and len(eval_rows) == 90:
        write_csv(OUT / 'statistical_summary.csv', statistical_summary(train_rows, eval_rows))
        make_plots(train_rows, eval_rows, train_episodes)
    return len(train_rows), len(eval_rows), len(control_rows)


def mean_ci(values):
    mean = statistics.mean(values)
    return mean, 4.303 * statistics.stdev(values) / math.sqrt(3) if len(values) == 3 else 0.0


def statistical_summary(training, evaluation):
    rows = []
    by_training = {(int(row['StateVersion']), int(row['ArenaCount']), int(row['TrainingSeed'])): row
                   for row in training}
    for version in (1, 2):
        for arenas in (1, 2, 4):
            per_seed = []
            for seed in (11600, 11601, 11602):
                train = by_training[version, arenas, seed]
                frozen = [row for row in evaluation if (int(row['StateVersion']), int(row['ArenaCount']),
                          int(row['TrainingSeed'])) == (version, arenas, seed)]
                if len(frozen) != 5:
                    raise ValueError(f'Incomplete frozen evaluation for v{version}/{arenas}/{seed}')
                baseline = by_training[version, 1, seed]
                per_seed.append({
                    'throughput': float(train['TransitionsPerActiveSecond']),
                    'episodes_per_second': float(train['EpisodesPerActiveSecond']),
                    'wall_ratio': float(baseline['ActiveWallSeconds']) / float(train['ActiveWallSeconds']),
                    'goal_rate': sum(row['FinishReason'].endswith('GoalReached') for row in frozen) / 5,
                    'return': statistics.mean(float(row['Return']) for row in frozen)})
            out = {'StateVersion': version, 'ArenaCount': arenas, 'IndependentTrainingSeeds': 3,
                   'EvaluationEpisodesPerModel': 5}
            for metric, prefix in (('throughput', 'TransitionsPerActiveSecond'),
                                   ('episodes_per_second', 'EpisodesPerActiveSecond'),
                                   ('wall_ratio', 'PairedActiveWallTimeRatio'),
                                   ('goal_rate', 'FrozenGoalRate'), ('return', 'FrozenMeanReturn')):
                values = [item[metric] for item in per_seed]
                mean, half = mean_ci(values)
                out[prefix + 'Mean'] = mean
                out[prefix + 'SD'] = statistics.stdev(values)
                out[prefix + 'T95HalfWidth'] = half
            out['PairedWallRatioEfficiencyPercent'] = out['PairedActiveWallTimeRatioMean'] / arenas * 100
            out['SourceTrainingCSV'] = 'training_runs.csv'
            out['SourceEvaluationCSV'] = 'frozen_evaluation.csv'
            rows.append(out)
    return rows


def make_plots(training, evaluation, episode_rows):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    for metric, filename, ylabel in (
            ('TransitionsPerActiveSecond', 'hybrid_transitions_throughput.png', 'Accepted transitions / active wall second'),
            ('EpisodesPerActiveSecond', 'hybrid_episodes_throughput.png', 'Natural episodes / active wall second'),
            ('AverageCpuPercentNormalized', 'hybrid_cpu_utilization.png', 'Normalized UE process CPU (%)'),
            ('PeakRamMB', 'hybrid_peak_ram.png', 'Peak UE process RAM (MB)')):
        fig, ax = plt.subplots(figsize=(7, 4))
        for version in (1, 2):
            groups = [[float(row[metric]) for row in training if row['StateVersion'] == version and row['ArenaCount'] == arenas]
                      for arenas in (1, 2, 4)]
            points = [mean_ci(values) for values in groups]
            ax.errorbar((1, 2, 4), [p[0] for p in points], yerr=[p[1] for p in points], marker='o', capsize=4,
                        label=f'Shared-Q v{version}; 95% t CI across 3 seeds')
        ax.set(xlabel='Physical arenas', ylabel=ylabel, xticks=(1, 2, 4))
        ax.legend(fontsize=8); ax.grid(alpha=.3)
        fig.tight_layout(); fig.savefig(OUT / filename, dpi=160); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    for version in (1, 2):
        means, errors = [], []
        for arenas in (1, 2, 4):
            seed_rates = []
            for training_seed in (11600, 11601, 11602):
                rows = [row for row in evaluation if row['StateVersion'] == version and row['ArenaCount'] == arenas
                        and row['TrainingSeed'] == training_seed]
                seed_rates.append(sum(row['FinishReason'].endswith('GoalReached') for row in rows) / len(rows))
            mean, error = mean_ci(seed_rates)
            means.append(mean); errors.append(error)
        ax.errorbar((1, 2, 4), means, yerr=errors, marker='o', capsize=4, label=f'Shared-Q v{version}')
    ax.set(xlabel='Training arenas', ylabel='Frozen GoalReached fraction', xticks=(1, 2, 4), ylim=(-.1, 1.1))
    ax.legend(); ax.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(OUT / 'hybrid_frozen_goal_rate.png', dpi=160); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    for version in (1, 2):
        for arenas in (1, 2, 4):
            rows = [row for row in episode_rows if row['StateVersion'] == version and row['ArenaCount'] == arenas]
            by_local_episode = {}
            for row in rows:
                by_local_episode.setdefault(int(row['EpisodeId']), []).append(float(row['Return']))
            x = sorted(by_local_episode)
            ax.plot(x, [statistics.mean(by_local_episode[i]) for i in x], label=f'v{version}, {arenas} arenas')
    ax.set(xlabel='Per-arena natural episode index (different total experience)', ylabel='Mean training return')
    ax.legend(fontsize=7); ax.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(OUT / 'hybrid_training_returns.png', dpi=160); plt.close(fig)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--partial', action='store_true')
    args = parser.parse_args()
    print('training, frozen, controls:', generate(not args.partial))
