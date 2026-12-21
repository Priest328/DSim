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
            train_episodes.append({'RunId': job['run_id'], 'StateVersion': job['version'],
                                   'ArenaCount': job['arenas'], 'TrainingSeed': job['seed'],
                                   'PairIndex': row['PairIndex'], 'EpisodeId': row['EpisodeId'],
                                   'EpisodeSeed': row['EpisodeSeed'], 'FinishReason': row['FinishReason'],
                                   'Return': row['TotalReward'], 'SimulatedSeconds': row['EpisodeDuration'],
                                   'AcceptedTransitions': row['ExecutedActions'],
                                   'TowardGoal': row['TowardGoalCount'], 'TowardCover': row['TowardCoverCount'],
                                   'RandomMove': row['RandomMoveCount'], 'SourceCSV': row['source_csv']})
        train_rows.append({
            'RunId': job['run_id'], 'GitSHA': manifest['git_sha'],
            'ScenarioSHA256': manifest['config_sha256'], 'StateVersion': job['version'],
            'ArenaCount': job['arenas'], 'TrainingSeed': job['seed'],
            'Episodes': len(rows), 'EpisodesByPair': ';'.join(str(per_pair[i]) for i in range(job['arenas'])),
            'AcceptedTransitions': summary['ExecutedActions'], 'CommittedUpdates': summary['GlobalQUpdates'],
            'TransitionsByPair': ';'.join(map(str, summary['SynchronizedQTransitionsByPair'])),
            'DistinctStartStatesByPair': ';'.join(map(str, states_by_pair)),
            'FinalQStates': len(json.loads(checkpoint.read_text(encoding='utf-8'))['QEntries']),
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
        for row in episodes(item['run_id']):
            eval_rows.append({'RunId': item['run_id'], 'TrainingRunId': item['training']['run_id'],
                              'StateVersion': item['training']['version'], 'ArenaCount': item['training']['arenas'],
                              'TrainingSeed': item['training']['seed'], 'EvaluationSeed': item['seed'],
                              'FinishReason': row['FinishReason'], 'Return': row['TotalReward'],
                              'SimulatedSeconds': row['EpisodeDuration'], 'TowardGoal': row['TowardGoalCount'],
                              'TowardCover': row['TowardCoverCount'], 'RandomMove': row['RandomMoveCount'],
                              'SourceCSV': row['source_csv']})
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
        for row in episodes(item['run_id']):
            control_rows.append({'RunId': item['run_id'], 'Control': item['control'],
                                 'EvaluationSeed': item['seed'], 'FinishReason': row['FinishReason'],
                                 'Return': row['TotalReward'], 'SimulatedSeconds': row['EpisodeDuration'],
                                 'TowardGoal': row['TowardGoalCount'], 'TowardCover': row['TowardCoverCount'],
                                 'RandomMove': row['RandomMoveCount'], 'SourceCSV': row['source_csv']})
    if train_rows:
        write_csv(OUT / 'training_runs.csv', train_rows)
        write_csv(OUT / 'training_episodes.csv', train_episodes)
    if eval_rows:
        write_csv(OUT / 'frozen_evaluation.csv', eval_rows)
    if control_rows:
        write_csv(OUT / 'controls.csv', control_rows)
    if len(train_rows) == 18 and len(eval_rows) == 90:
        make_plots(train_rows, eval_rows, train_episodes)
    return len(train_rows), len(eval_rows), len(control_rows)


def mean_ci(values):
    mean = statistics.mean(values)
    return mean, 4.303 * statistics.stdev(values) / math.sqrt(3) if len(values) == 3 else 0.0


def make_plots(training, evaluation, episode_rows):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    for metric, filename, ylabel in (
            ('TransitionsPerActiveSecond', 'hybrid_transitions_throughput.png', 'Accepted transitions / active wall second'),
            ('EpisodesPerActiveSecond', 'hybrid_episodes_throughput.png', 'Natural episodes / active wall second')):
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
