"""Read-only analysis of the predeclared nine-seed frozen Tactical Medium study."""
import csv
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from tactical_episode_analysis import ROOT, episode_geometry, read_csv, sha256, write_csv
from tactical_extended_frozen import CONFIG, source_policy, validate

OUT = ROOT / 'Saved/TacticalExtendedFrozen'


def episode(run_id, episode_id, expected_seed, policy):
    run = ROOT / 'Saved/Experiments' / f'Run_{run_id}'
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    summary = json.loads((run / 'run_summary.json').read_text(encoding='utf-8'))
    paths = list(run.rglob('episode_summary.csv'))
    if len(paths) != 1:
        raise ValueError(f'Run_{run_id}: ambiguous summary')
    record = next((r for r in read_csv(paths[0]) if int(r['EpisodeId']) == episode_id), None)
    if not record or int(record['EpisodeSeed']) != expected_seed or not summary['Complete'] or summary['ErrorCount']:
        raise ValueError(f'Run_{run_id}: seed/completion error')
    cp, state, scripted, expected = source_policy(policy)
    if cp and (sha256(cp) != expected or summary['GlobalQUpdates'] != 0 or
               manifest['shared_q_evaluation_checkpoint_sha256'].upper() != expected):
        raise ValueError(f'Run_{run_id}: frozen policy integrity error')
    starts, covered = episode_geometry(run_id)
    if episode_id not in starts:
        raise ValueError(f'Run_{run_id}: missing start geometry')
    step_rows = [r for r in read_csv(run / 'step_trace.csv') if int(r['episode_id']) == episode_id]
    if not step_rows:
        raise ValueError(f'Run_{run_id}: missing step trace')
    bx, by, gx, gy = starts[episode_id]
    last = step_rows[-1]
    progress = math.hypot(gx-bx, gy-by) - math.hypot(gx-float(last['bot_x']), gy-float(last['bot_y']))
    trace = run / 'transition_trace.csv'
    transitions = [r for r in read_csv(trace) if int(r['episode_id']) == episode_id] if trace.exists() else []
    action_values = [int(r['action']) for r in transitions]
    if cp and len(action_values) != int(record['ExecutedActions']):
        raise ValueError(f'Run_{run_id}: missing frozen action trace')
    log = (ROOT / 'Saved/Logs' / f'DSim_Cpp_{run_id}.log').read_text(encoding='utf-8', errors='replace')
    sources = re.findall(r'\[DroneTerminalSource\].*?reason=BotKilledByDrone source=(\w+)', log)
    bot_killed_episodes = [int(r['EpisodeId']) for r in read_csv(paths[0]) if 'BotKilledByDrone' in r['FinishReason']]
    damage_source = dict(zip(bot_killed_episodes, sources)).get(episode_id, '')
    # UE may exit immediately after the summary is written, truncating the last
    # terminal-source log line. A complete preceding damage-source line is still
    # direct evidence for a one-episode Run; label the weaker provenance.
    if not damage_source and len(bot_killed_episodes) == 1:
        damage_lines = re.findall(r'\[DroneDamageSource\].*?source=(\w+)', log)
        if damage_lines:
            damage_source = damage_lines[-1] + '_damage_log_only'
    if 'BotKilledByDrone' in record['FinishReason'] and not damage_source:
        damage_source = 'UNRESOLVED'
    positions = {int(r['world_step']): (float(r['bot_x']), float(r['bot_y'])) for r in step_rows}
    cover_streak = 0
    no_progress_cover = False
    first_cover_pos = None
    for transition in transitions:
        if int(transition['action']) == 2:  # Correct contract: goal=1, cover=2, random=3.
            pos = positions.get(int(transition['world_step']))
            if cover_streak == 0:
                first_cover_pos = pos
            cover_streak += 1
            if cover_streak >= 3 and pos and first_cover_pos and math.dist(pos, first_cover_pos) < 25:
                no_progress_cover = True
        else:
            cover_streak = 0
            first_cover_pos = None
    reason = record['FinishReason'].split('::')[-1]
    failure = '' if reason == 'GoalReached' else reason
    if reason == 'BotKilledByDrone':
        failure += f':{damage_source}'
    if no_progress_cover:
        failure += '|RepeatedNonProgressCover'
    return {'PolicySourceRunId': policy, 'RunId': run_id, 'EpisodeId': episode_id,
            'EpisodeSeed': expected_seed, 'FinishReason': reason, 'FailureClass': failure,
            'DamageSource': damage_source, 'Return': float(record['TotalReward']),
            'SimSeconds': float(record['EpisodeDuration']), 'GoalProgressCm': progress,
            'SampledCoverBlockedSeconds': covered.get(episode_id, 0),
            'TowardGoal': int(record['TowardGoalCount']), 'TowardCover': int(record['TowardCoverCount']),
            'RandomMove': int(record['RandomMoveCount']), 'ExecutedActions': int(record['ExecutedActions']),
            'CheckpointSHA256': expected or '', 'GitSHA': manifest['git_sha'],
            'GitDirty': bool(manifest['git_status']), 'MapSHA256': manifest['sha256']['Content\\Maps\\L_TestMap.umap']}


def main():
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    if sha256(ROOT/'Content/Maps/L_TestMap.umap') != config['map_sha256'] or \
       sha256(ROOT/'Python/DSimBridge/configs/tactical_medium_v2.json') != config['scenario_sha256']:
        raise ValueError('Frozen scenario/map changed')
    policies = config['frozen_evaluation_run_ids'] + config['control_run_ids']
    all_rows = []
    for policy_index, policy in enumerate(policies):
        historical = [(policy, 1, 9820), (policy, 2, 17739)]
        fresh = [(8700+7*policy_index+i, 1, seed) for i, seed in enumerate(config['new_seeds'])]
        for run_id, ep, seed in fresh:
            validate(run_id, seed, policy, config)
        for run_id, ep, seed in historical + fresh:
            all_rows.append(episode(run_id, ep, seed, policy))
    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT/'episodes.csv', all_rows)
    models = []
    by_policy = defaultdict(list)
    for row in all_rows:
        by_policy[row['PolicySourceRunId']].append(row)
    for policy, records in by_policy.items():
        if len(records) != 9 or {r['EpisodeSeed'] for r in records} != set(config['evaluation_seeds']):
            raise ValueError(f'Policy {policy}: incomplete seed set')
        counts = Counter(r['FinishReason'] for r in records)
        models.append({'PolicySourceRunId': policy, 'GoalReached': counts['GoalReached'],
                       'BotKilledByDrone': counts['BotKilledByDrone'], 'DroneCrashed': counts['DroneCrashed'],
                       'Timeout': counts['Timeout'], 'GoalRate': counts['GoalReached']/9,
                       'MeanReturn': statistics.mean(r['Return'] for r in records),
                       'MeanSimSeconds': statistics.mean(r['SimSeconds'] for r in records),
                       'MeanGoalProgressCm': statistics.mean(r['GoalProgressCm'] for r in records),
                       'MeanSampledCoverBlockedSeconds': statistics.mean(r['SampledCoverBlockedSeconds'] for r in records),
                       'TowardGoal': sum(r['TowardGoal'] for r in records),
                       'TowardCover': sum(r['TowardCover'] for r in records),
                       'RandomMove': sum(r['RandomMove'] for r in records)})
    write_csv(OUT/'models.csv', models)
    by_id = {r['PolicySourceRunId']: r for r in models}
    training = read_csv(ROOT/'Saved/TacticalEpisodeLearning/frozen_models.csv')
    identities = {int(r['EvaluationRunId']): r for r in training}
    comparison = []
    for seed in (11020,11021,11022):
        for cp_episode in (2,5):
            v1 = next(i for i, r in identities.items() if int(r['TrainingSeed'])==seed and int(r['StateVersion'])==1 and int(r['CompletedTrainingEpisodes'])==cp_episode)
            v2 = next(i for i, r in identities.items() if int(r['TrainingSeed'])==seed and int(r['StateVersion'])==2 and int(r['CompletedTrainingEpisodes'])==cp_episode)
            a, b = by_id[v1], by_id[v2]
            comparison.append({'TrainingSeed': seed, 'CheckpointEpisodes': cp_episode,
                               'V1SourceRun': v1, 'V2SourceRun': v2,
                               'V1CommittedUpdates': identities[v1]['ActualCommittedUpdates'],
                               'V2CommittedUpdates': identities[v2]['ActualCommittedUpdates'],
                               'V1GoalRate': a['GoalRate'], 'V2GoalRate': b['GoalRate'],
                               'V2MinusV1GoalRate': b['GoalRate']-a['GoalRate'],
                               'V1MeanReturn': a['MeanReturn'], 'V2MeanReturn': b['MeanReturn'],
                               'V2MinusV1Return': b['MeanReturn']-a['MeanReturn']})
    write_csv(OUT/'paired_training_seeds.csv', comparison)
    episode_lookup = {(r['PolicySourceRunId'], r['EpisodeSeed']): r for r in all_rows}
    paired_episodes = []
    for pair in comparison:
        for eval_seed in config['evaluation_seeds']:
            v1 = episode_lookup[(pair['V1SourceRun'], eval_seed)]
            v2 = episode_lookup[(pair['V2SourceRun'], eval_seed)]
            empty1 = episode_lookup[(8624, eval_seed)]
            empty2 = episode_lookup[(8625, eval_seed)]
            cover = episode_lookup[(8623, eval_seed)]
            paired_episodes.append({
                'TrainingSeed': pair['TrainingSeed'], 'CheckpointEpisodes': pair['CheckpointEpisodes'],
                'EpisodeSeed': eval_seed, 'V1RunId': v1['RunId'], 'V2RunId': v2['RunId'],
                'V1FinishReason': v1['FinishReason'], 'V2FinishReason': v2['FinishReason'],
                'EmptyV1FinishReason': empty1['FinishReason'], 'EmptyV2FinishReason': empty2['FinishReason'],
                'CoverThenGoalFinishReason': cover['FinishReason'],
                'V1Return': v1['Return'], 'V2Return': v2['Return'],
                'EmptyV1Return': empty1['Return'], 'EmptyV2Return': empty2['Return'],
                'CoverThenGoalReturn': cover['Return']})
    write_csv(OUT/'paired_eval_seeds.csv', paired_episodes)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8,4))
    for version, color in ((1,'#2464a4'),(2,'#d2672d')):
        for seed in (11020,11021,11022):
            pair = sorted((r for r in comparison if r['TrainingSeed']==seed), key=lambda r:r['CheckpointEpisodes'])
            ax.plot([2,5], [r[f'V{version}GoalRate'] for r in pair], marker='o', color=color, alpha=.45)
    ax.axhline(by_id[8624]['GoalRate'], color='gray', ls='--', label='Empty Q (both versions)')
    ax.set(xlabel='Completed natural training episodes',ylabel='Frozen GoalReached fraction (9 eval seeds)',ylim=(-.05,1.05))
    ax.legend(); fig.tight_layout(); fig.savefig(OUT/'goal_by_episode_checkpoint.png'); plt.close(fig)
    fig, ax = plt.subplots(figsize=(8,4))
    for version, color in ((1,'#2464a4'),(2,'#d2672d')):
        for seed in (11020,11021,11022):
            pair = sorted((r for r in comparison if r['TrainingSeed']==seed), key=lambda r:r['CheckpointEpisodes'])
            ax.plot([2,5], [r[f'V{version}MeanReturn'] for r in pair], marker='o', color=color, alpha=.5)
    ax.axhline(by_id[8624]['MeanReturn'], color='gray', ls='--', label='Empty Q')
    ax.axhline(by_id[8623]['MeanReturn'], color='green', ls=':', label='CoverThenGoal')
    ax.set(xlabel='Completed natural training episodes',ylabel='Mean frozen episode return (9 eval seeds)')
    ax.legend(); fig.tight_layout(); fig.savefig(OUT/'return_by_episode_checkpoint.png'); plt.close(fig)
    print(json.dumps({'models': models, 'paired': comparison}, indent=2))


if __name__ == '__main__':
    main()
