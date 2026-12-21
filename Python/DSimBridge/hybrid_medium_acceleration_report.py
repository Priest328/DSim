"""Source-linked analysis of the frozen Hybrid Medium acceleration protocol."""
import csv
import hashlib
import json
import math
import statistics
from collections import Counter

from final_experiment_control import ROOT
from hybrid_medium_acceleration import CONFIG, OUT, jobs, evaluation_jobs, run_dir, rows, validate, validate_evaluation
from hybrid_medium_fixed_workload import jobs as benchmark_jobs, validate as validate_benchmark
from hybrid_q_numerics import read_table, compare_tables


def write_csv(name, records):
    if not records:
        raise ValueError(f'No {name} rows')
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / name).open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def ci95(values):
    return 2.776445 * statistics.stdev(values) / math.sqrt(5)


def episode_rows(root):
    return [dict(row, SourceCSV=str(file.relative_to(ROOT)).replace('\\', '/'))
            for file in root.rglob('episode_summary.csv') for row in rows(file)]


def physical_comparison(left, right):
    left_rows = {(int(r['pair_index']), int(r['episode_id']), int(r['world_step'])): r
                 for r in rows(left / 'step_trace.csv')}
    right_rows = {(int(r['pair_index']), int(r['episode_id']), int(r['world_step'])): r
                  for r in rows(right / 'step_trace.csv')}
    if left_rows.keys() != right_rows.keys():
        return {'aligned': False}
    max_bot = max_drone = 0.0
    first_large = None
    ai_mismatches = 0
    for key in sorted(left_rows):
        a, b = left_rows[key], right_rows[key]
        for actor in ('bot', 'drone'):
            distance = math.dist([float(a[f'{actor}_{coord}']) for coord in 'xyz'],
                                 [float(b[f'{actor}_{coord}']) for coord in 'xyz'])
            if actor == 'bot':
                max_bot = max(max_bot, distance)
            else:
                max_drone = max(max_drone, distance)
            if distance > 2 and first_large is None:
                first_large = {'pair': key[0], 'episode': key[1], 'world_step': key[2],
                               'actor': actor, 'deviation_cm': distance}
        ai_mismatches += (a['drone_states'], a['bt_node'], a['current_action']) != (
            b['drone_states'], b['bt_node'], b['current_action'])
    return {'aligned': True, 'max_bot_cm': max_bot, 'max_drone_cm': max_drone,
            'first_over_2cm': first_large, 'ai_step_mismatches': ai_mismatches,
            'aligned_pair_steps': len(left_rows)}


def main():
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    planned, evals, benchmarks = list(jobs(config)), list(evaluation_jobs(config)), list(benchmark_jobs(config))
    training_rows = []
    for job in planned:
        validate(job)
        root = run_dir(job)
        summary = json.loads((root / 'run_summary.json').read_text(encoding='utf-8'))
        manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
        metrics = json.loads((root / 'run_metrics.json').read_text(encoding='utf-8'))
        checkpoint = sorted(root.glob('shared_q_policy_v*.json'))[-1]
        episodes = episode_rows(root)
        phases = rows(root / 'shared_q_barrier_phases.csv')
        waits = rows(root / 'shared_q_barriers.csv')
        training_rows.append(dict(RunId=job['run_id'], StateVersion=job['version'],
                                  ArenaCount=job['arenas'], TrainingSeed=job['seed'], Clock=job['mode'],
                                  GitSHA=manifest['git_sha'], SourceSnapshotSHA256=manifest['source_snapshot_sha256'],
                                  MapSHA256=manifest['sha256']['Content\\Maps\\L_TestMap.umap'],
                                  ScenarioSHA256=manifest['config_sha256'],
                                  NaturalEpisodes=len(episodes), AcceptedActions=summary['ExecutedActions'],
                                  CommittedQUpdates=summary['GlobalQUpdates'],
                                  ActionsByArena=';'.join(map(str, summary['SynchronizedQTransitionsByPair'])),
                                  BarrierCount=summary['BarrierCount'], PolicyVersion=summary['PolicyVersion'],
                                  CoreQUpdateSeconds=sum(float(row['CoreUpdateSeconds']) for row in phases),
                                  CheckpointWriteSeconds=sum(float(row['CheckpointWriteSeconds']) for row in phases),
                                  FullBarrierPhaseSeconds=sum(float(row['TotalBarrierSeconds']) for row in phases),
                                  CollectorWaitSeconds=sum(float(row['PairWaitingWallSeconds']) for row in waits),
                                  ActiveWallSeconds=summary['WallSeconds'], EndToEndWallSeconds=metrics['wall_seconds'],
                                  ActionsPerActiveSecond=summary['ExecutedActions'] / summary['WallSeconds'],
                                  CPUPercentNormalized=summary['AverageCpuPercent'], PeakRamMB=summary['PeakRamMB'],
                                  FinalQHashSHA1=summary['FinalQHashSHA1'],
                                  CheckpointPath=str(checkpoint.relative_to(ROOT)).replace('\\', '/'),
                                  ManifestPath=str((root / 'manifest.json').relative_to(ROOT)).replace('\\', '/')))
    paired = []
    for left_job, right_job in zip(planned[::2], planned[1::2]):
        left, right = run_dir(left_job), run_dir(right_job)
        a = rows(left / 'shared_q_transitions.csv')
        b = rows(right / 'shared_q_transitions.csv')
        key = lambda row: (int(row['PairIndex']), int(row['EpisodeId']), int(row['StepIndex']))
        at, bt = {key(row): row for row in a}, {key(row): row for row in b}
        same_keys = at.keys() == bt.keys()
        discrete_match = same_keys and all(
            all(at[k][field] == bt[k][field] for field in
                ('State', 'Action', 'NextState', 'Terminal', 'PolicyVersion')) for k in at)
        reward_max = max((abs(float(at[k]['Reward']) - float(bt[k]['Reward'])) for k in at.keys() & bt.keys()), default=0)
        ap = read_table(sorted(left.glob('shared_q_policy_v*.json'))[-1])[0]
        bp = read_table(sorted(right.glob('shared_q_policy_v*.json'))[-1])[0]
        q = compare_tables(ap, bp, set(ap) | set(bp), 1e-8)
        physical = physical_comparison(left, right)
        outcome = lambda root: sorted((int(row['PairIndex']), int(row['EpisodeId']), row['FinishReason'])
                                      for row in episode_rows(root))
        event = lambda root: Counter((row['pair_index'], row['episode_id'], row['event'], row['actor'],
                                      row['other_actor'], row['blocking_hit']) for row in rows(root / 'event_trace.csv'))
        paired.append(dict(PacedRunId=left_job['run_id'], UncappedRunId=right_job['run_id'],
                           StateVersion=left_job['version'], ArenaCount=left_job['arenas'], Seed=left_job['seed'],
                           AcceptedActions=len(a), SameTransitionIdentity=same_keys,
                           SameDiscreteTransitions=discrete_match, MaxRewardDifference=reward_max,
                           SameNaturalTerminals=outcome(left) == outcome(right),
                           SameCollisionEventMultiset=event(left) == event(right),
                           QKeySetsEqual=q['same_state_keys'], MaxAbsoluteQDifference=q['max_absolute_q_difference'],
                           GreedyPolicyAgreement=q['policy_agreement'],
                           MaxBotDeviationCm=physical.get('max_bot_cm'),
                           MaxDroneDeviationCm=physical.get('max_drone_cm'),
                           AIStepMismatches=physical.get('ai_step_mismatches'),
                           FirstOver2Cm=json.dumps(physical.get('first_over_2cm')),
                           PacedManifest=str((left / 'manifest.json').relative_to(ROOT)).replace('\\', '/'),
                           UncappedManifest=str((right / 'manifest.json').relative_to(ROOT)).replace('\\', '/')))
    evaluation_rows = []
    for job in evals:
        validate_evaluation(job)
        root = run_dir(job)
        summary = json.loads((root / 'run_summary.json').read_text(encoding='utf-8'))
        manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
        episode = episode_rows(root)[0]
        evaluation_rows.append(dict(RunId=job['run_id'], TrainingRunId=job['training']['run_id'],
                                    StateVersion=job['training']['version'], TrainingArenaCount=job['training']['arenas'],
                                    TrainingSeed=job['training']['seed'], TrainingClock=job['training']['mode'],
                                    EvaluationSeed=job['seed'], FinishReason=episode['FinishReason'],
                                    Return=episode['TotalReward'], SimulatedSeconds=episode['EpisodeDuration'],
                                    TowardGoal=episode['TowardGoalCount'], TowardCover=episode['TowardCoverCount'],
                                    RandomMove=episode['RandomMoveCount'], QUpdates=summary['GlobalQUpdates'],
                                    CheckpointSHA256=manifest['shared_q_evaluation_checkpoint_sha256'],
                                    SourceCSV=episode['SourceCSV'],
                                    SourceManifest=str((root / 'manifest.json').relative_to(ROOT)).replace('\\', '/')))
    benchmark_rows = []
    for job in benchmarks:
        record = validate_benchmark(job)
        benchmark_rows.append(dict(RunId=record['run_id'], Seed=record['seed'], ArenaCount=record['arenas'],
                                   Clock=record['mode'], GitSHA=record['git_sha'],
                                   SourceSnapshotSHA256=record['source_sha'], ConfigSHA256=record['config_sha256'],
                                   MapSHA256=record['map_sha256'], AcceptedActions=record['actions'],
                                   ActionsByArena=';'.join(map(str, record['per_pair_actions'])),
                                   CompletedEpisodeRows=record['completed_episodes'],
                                   NaturalGoals=record['outcomes']['GoalReached'],
                                   AdministrativeStops=record['outcomes']['StoppedManually'],
                                   WorldSteps=record['world_steps'],
                                   ArenaTicks=sum(record['per_pair_world_steps']),
                                   ArenaTicksByPair=';'.join(map(str, record['per_pair_world_steps'])),
                                   SimulatedSeconds=record['simulated_seconds'],
                                   SimulatedSecondsByPair=';'.join(f'{v:.6f}' for v in record['per_pair_simulated_seconds']),
                                   ActiveWallSeconds=record['active_wall_seconds'],
                                   EndToEndWallSeconds=record['end_to_end_wall_seconds'],
                                   ActionsPerActiveSecond=record['actions_per_active_second'],
                                   ActionsPerEndToEndSecond=record['actions_per_end_to_end_second'],
                                   CPUPercentNormalized=record['cpu_percent_normalized'], PeakRamMB=record['peak_ram_mb'],
                                   SourceManifest=f"Saved/Experiments/Run_{record['run_id']}/manifest.json",
                                   SourceStepTrace=f"Saved/Experiments/Run_{record['run_id']}/step_trace.csv"))
    stats = []
    for mode in ('paced', 'uncapped'):
        baseline = {record['Seed']: record for record in benchmark_rows
                    if record['Clock'] == mode and record['ArenaCount'] == 1}
        for arenas in (1, 2, 4):
            group = [record for record in benchmark_rows if record['Clock'] == mode and record['ArenaCount'] == arenas]
            speed = [baseline[r['Seed']]['ActiveWallSeconds'] / r['ActiveWallSeconds'] for r in group]
            throughput = [r['ActionsPerActiveSecond'] for r in group]
            stats.append(dict(Clock=mode, ArenaCount=arenas, Repetitions=5,
                              MeanActionsPerActiveSecond=statistics.mean(throughput),
                              ActionsPerSecondCI95HalfWidth=ci95(throughput),
                              MeanActiveWallSeconds=statistics.mean(r['ActiveWallSeconds'] for r in group),
                              MeanEndToEndWallSeconds=statistics.mean(r['EndToEndWallSeconds'] for r in group),
                              MeanActionsPerEndToEndSecond=statistics.mean(r['ActionsPerEndToEndSecond'] for r in group),
                              PairedActiveTimeRatio=statistics.mean(speed),
                              PairedRatioCI95HalfWidth=ci95(speed),
                              ParallelEfficiencyPercent=statistics.mean(speed) / arenas * 100,
                              MeanWorldSteps=statistics.mean(r['WorldSteps'] for r in group),
                              MeanArenaTicks=statistics.mean(r['ArenaTicks'] for r in group),
                              MeanCPUPercentNormalized=statistics.mean(r['CPUPercentNormalized'] for r in group),
                              MeanPeakRamMB=statistics.mean(r['PeakRamMB'] for r in group),
                              SourceRunIds=';'.join(str(r['RunId']) for r in group)))
    clock_stats = []
    for arenas in (1, 2, 4):
        paced = {row['Seed']: row for row in benchmark_rows
                 if row['Clock'] == 'paced' and row['ArenaCount'] == arenas}
        uncapped = [row for row in benchmark_rows
                    if row['Clock'] == 'uncapped' and row['ArenaCount'] == arenas]
        ratios = [paced[row['Seed']]['ActiveWallSeconds'] / row['ActiveWallSeconds'] for row in uncapped]
        clock_stats.append(dict(ArenaCount=arenas, Repetitions=5,
                                PairedActiveTimeRatio=statistics.mean(ratios),
                                RatioCI95HalfWidth=ci95(ratios),
                                PacedRunIds=';'.join(str(paced[row['Seed']]['RunId']) for row in uncapped),
                                UncappedRunIds=';'.join(str(row['RunId']) for row in uncapped)))
    write_csv('training_runs.csv', training_rows)
    write_csv('paired_training_contract.csv', paired)
    write_csv('frozen_evaluation.csv', evaluation_rows)
    write_csv('fixed_workload_runs.csv', benchmark_rows)
    write_csv('fixed_workload_statistics.csv', stats)
    write_csv('clock_acceleration_statistics.csv', clock_stats)
    (OUT / 'independent_contract_summary.json').write_text(json.dumps({
        'training_runs_passed': [job['run_id'] for job in planned],
        'frozen_runs_passed': [job['run_id'] for job in evals],
        'fixed_workload_runs_passed': [job['run_id'] for job in benchmarks],
        'validation': 'shared_q_contract.validate_run for training/evaluation; exact fixed-action and source checks for scripted runs',
        'protocol_sha256': hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    }, indent=2), encoding='utf-8')
    import matplotlib.pyplot as plt
    for field, ylabel, name in (
        ('MeanActionsPerActiveSecond', 'Accepted actions / active wall second', 'throughput.png'),
        ('MeanCPUPercentNormalized', 'Normalized UE process CPU (%)', 'cpu.png'),
        ('MeanPeakRamMB', 'Peak UE RAM (MB)', 'memory.png'),
        ('MeanArenaTicks', 'Summed active arena ticks', 'arena_ticks.png')):
        fig, ax = plt.subplots(figsize=(6, 4))
        for mode in ('paced', 'uncapped'):
            group = [row for row in stats if row['Clock'] == mode]
            y = [row[field] for row in group]
            if field == 'MeanActionsPerActiveSecond':
                ax.errorbar([1, 2, 4], y, yerr=[row['ActionsPerSecondCI95HalfWidth'] for row in group],
                            marker='o', capsize=3, label=mode)
            else:
                ax.plot([1, 2, 4], y, marker='o', label=mode)
        ax.set(xlabel='Physical arenas', ylabel=ylabel, xticks=[1, 2, 4])
        ax.legend()
        fig.tight_layout()
        fig.savefig(OUT / name, dpi=160)
        plt.close(fig)
    fig, ax = plt.subplots(figsize=(6, 4))
    for mode in ('paced', 'uncapped'):
        group = [row for row in stats if row['Clock'] == mode]
        ax.errorbar([1, 2, 4], [row['PairedActiveTimeRatio'] for row in group],
                    yerr=[row['PairedRatioCI95HalfWidth'] for row in group], marker='o', capsize=3, label=mode)
    ax.set(xlabel='Physical arenas', ylabel='Paired active-time ratio versus one arena', xticks=[1, 2, 4])
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / 'arena_scaling_ratio.png', dpi=160)
    plt.close(fig)
    print(json.dumps({'training_runs': len(training_rows), 'paired_comparisons': len(paired),
                      'frozen_episodes': len(evaluation_rows), 'fixed_workload_runs': len(benchmark_rows)}, indent=2))


if __name__ == '__main__':
    main()
