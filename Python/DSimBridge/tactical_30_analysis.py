"""Read-only source-linked analysis for the predeclared 30-episode pilot."""
import csv
import hashlib
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from tactical_episode_analysis import ROOT, episode_geometry, read_csv, write_csv
from tactical_30_pilot import CONFIG, TRAIN_IDS, EVAL_SEEDS, validate_training, validate_evaluation

OUT = ROOT/'Saved/Tactical30Pilot'
ACTION = re.compile(r'\[SharedQActionAudit\].*?episode=(\d+).*?state=(\d+).*?action=(\d+)')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def episode_records(run_id):
    run=ROOT/'Saved/Experiments'/f'Run_{run_id}'
    files=list(run.rglob('episode_summary.csv'))
    if len(files)!=1:
        raise ValueError(f'Run_{run_id}: expected one arena CSV')
    return read_csv(files[0])


def geometry(run_id):
    run=ROOT/'Saved/Experiments'/f'Run_{run_id}'
    starts, covered=episode_geometry(run_id)
    last={}
    for row in read_csv(run/'step_trace.csv'):
        last[int(row['episode_id'])]=(float(row['bot_x']),float(row['bot_y']))
    return starts, covered, last


def analyze_episode(run_id, row, identity):
    episode=int(row['EpisodeId'])
    starts, covered, last=geometry_cache[run_id]
    bx,by,gx,gy=starts[episode]
    x,y=last[episode]
    progress=math.hypot(gx-bx,gy-by)-math.hypot(gx-x,gy-y)
    reason=row['FinishReason'].split('::')[-1]
    return dict(identity,RunId=run_id,EpisodeId=episode,EpisodeSeed=int(row['EpisodeSeed']),
                FinishReason=reason,Return=float(row['TotalReward']),
                SimSeconds=float(row['EpisodeDuration']),GoalProgressCm=progress,
                SampledCoverBlockedSeconds=covered.get(episode,0.0),
                TowardGoal=int(row['TowardGoalCount']),TowardCover=int(row['TowardCoverCount']),
                RandomMove=int(row['RandomMoveCount']),ExecutedActions=int(row['ExecutedActions']))


def summarize(rows, identity):
    outcomes=Counter(r['FinishReason'] for r in rows)
    result=dict(identity, Episodes=len(rows),GoalReached=outcomes['GoalReached'],
                BotKilledByDrone=outcomes['BotKilledByDrone'],DroneCrashed=outcomes['DroneCrashed'],
                Timeout=outcomes['Timeout'],GoalRate=outcomes['GoalReached']/len(rows))
    for key in ('Return','SimSeconds','GoalProgressCm','SampledCoverBlockedSeconds'):
        result['Mean'+key]=statistics.mean(r[key] for r in rows)
    for key in ('TowardGoal','TowardCover','RandomMove','ExecutedActions'):
        result[key]=sum(r[key] for r in rows)
    return result


def main():
    global geometry_cache
    config=json.loads(CONFIG.read_text(encoding='utf-8'))
    if sha(ROOT/'Content/Maps/L_TestMap.umap')!=config['map_sha256'] or \
       sha(ROOT/'Python/DSimBridge/configs/tactical_medium_v2.json')!=config['scenario_sha256']:
        raise ValueError('Frozen map/scenario hash changed')
    geometry_cache={}
    training_episodes=[]
    training_models=[]
    evaluation_episodes=[]
    evaluation_models=[]
    for i,run_id in enumerate(TRAIN_IDS):
        seed=config['training']['seed_bases'][i//2]
        version=1+i%2
        validate_training(run_id,seed,version)
        run=ROOT/'Saved/Experiments'/f'Run_{run_id}'
        geometry_cache[run_id]=geometry(run_id)
        rows=episode_records(run_id)
        if [int(r['EpisodeId']) for r in rows]!=list(range(1,31)) or \
           [int(r['EpisodeSeed']) for r in rows]!=[seed+7919*j for j in range(30)]:
            raise ValueError(f'Run_{run_id}: episode/seed sequence invalid')
        training_episodes.extend(analyze_episode(run_id,r,{'TrainingSeed':seed,'StateVersion':version}) for r in rows)
        summary=json.loads((run/'run_summary.json').read_text(encoding='utf-8'))
        initial=json.loads((run/'shared_q_policy_v0000.json').read_text(encoding='utf-8'))
        index=json.loads((run/'checkpoint_episodes.json').read_text(encoding='utf-8'))
        final=json.loads((run/'shared_q_policy_v0030.json').read_text(encoding='utf-8'))
        if initial['AppliedTransitions']!=0 or summary['GlobalQUpdates']!=final['AppliedTransitions']:
            raise ValueError(f'Run_{run_id}: incorrect Q accounting')
        log=(ROOT/'Saved/Logs'/f'DSim_Cpp_{run_id}.log').read_text(encoding='utf-8',errors='replace')
        visited=defaultdict(set)
        for episode,state,action in ACTION.findall(log):
            visited[int(episode)].add((int(state),int(action)))
        training_models.append(dict(TrainingRunId=run_id,TrainingSeed=seed,StateVersion=version,
            Episodes=30,UpdatesAt10=index['snapshots'][0]['actual_committed_updates'],
            UpdatesAt30=index['snapshots'][1]['actual_committed_updates'],
            InitialQHash=initial['QHashSHA1'],QHashAt10=index['snapshots'][0]['q_hash_sha1'],
            QHashAt30=index['snapshots'][1]['q_hash_sha1'],
            InitialCheckpointSHA256=sha(run/'shared_q_policy_v0000.json'),
            Checkpoint10SHA256=index['snapshots'][0]['checkpoint_sha256'],
            Checkpoint30SHA256=index['snapshots'][1]['checkpoint_sha256'],
            QStatesAt30=len(final['QEntries']),
            DistinctAuditedStateActions=len(set().union(*visited.values())) if visited else 0,
            MeanVisitedStateActionsPerEpisode=statistics.mean(len(visited.get(e,set())) for e in range(1,31)),
            TrainingSimSeconds=summary['SynchronizedQSumArenaSimulationSeconds'],
            TrainingActiveWallSeconds=summary['WallSeconds'],
            TrainingEndToEndWallSeconds=json.loads((run/'run_metrics.json').read_text())['wall_seconds'],
            TrainingGoalReached=summary['GoalReached'],TrainingBotKilled=summary['BotKilledByDrone'],
            TrainingDroneCrashed=summary['DroneCrashed'],TrainingTimeout=summary['Timeout']))
    for policy_index in range(14):
        if policy_index<12:
            i=policy_index//2
            episode=(10,30)[policy_index%2]
            training_run=TRAIN_IDS[i]
            version=1+i%2
            seed=config['training']['seed_bases'][i//2]
            checkpoint=ROOT/'Saved/Experiments'/f'Run_{training_run}'/f'shared_q_policy_v{episode:04d}.json'
            updates=next(r for r in training_models if r['TrainingRunId']==training_run)[f'UpdatesAt{episode}']
        else:
            version=policy_index-11
            training_run=8900+version-1
            seed=None
            episode=0
            checkpoint=ROOT/'Saved/Experiments'/f'Run_{training_run}'/'shared_q_policy_v0000.json'
            updates=0
        records=[]
        for j,eval_seed in enumerate(EVAL_SEEDS):
            run_id=8910+5*policy_index+j
            validate_evaluation(run_id,eval_seed,checkpoint,sha(checkpoint))
            geometry_cache[run_id]=geometry(run_id)
            identity={'TrainingRunId':training_run,'TrainingSeed':seed if seed is not None else '',
                      'StateVersion':version,'CheckpointEpisode':episode,
                      'CommittedUpdatesAtCheckpoint':updates,'CheckpointSHA256':sha(checkpoint)}
            item=analyze_episode(run_id,episode_records(run_id)[0],identity)
            records.append(item)
            evaluation_episodes.append(item)
        evaluation_models.append(summarize(records,identity))
    OUT.mkdir(parents=True,exist_ok=True)
    for name,records in [('training_episodes.csv',training_episodes),('training_models.csv',training_models),
                         ('evaluation_episodes.csv',evaluation_episodes),('evaluation_models.csv',evaluation_models)]:
        write_csv(OUT/name,records)
    a=ROOT/'Saved/Experiments/Run_8900'
    b=ROOT/'Saved/Experiments/Run_8980'
    validate_training(8980,12020,1)
    reproduction={'reference_run_id':8900,'repeat_run_id':8980,
                  'transition_trace_sha_equal':sha(a/'transition_trace.csv')==sha(b/'transition_trace.csv'),
                  'step_trace_sha_equal':sha(a/'step_trace.csv')==sha(b/'step_trace.csv'),
                  'q_hashes_equal':{str(e):json.loads((a/f'shared_q_policy_v{e:04d}.json').read_text())['QHashSHA1']==
                                   json.loads((b/f'shared_q_policy_v{e:04d}.json').read_text())['QHashSHA1'] for e in (0,10,30)}}
    (OUT/'reproduction.json').write_text(json.dumps(reproduction,indent=2),encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(8,4))
    for version,color in ((1,'#245d9b'),(2,'#c86422')):
        for seed in config['training']['seed_bases']:
            series=[r for r in training_episodes if r['TrainingSeed']==seed and r['StateVersion']==version]
            ax.plot(range(1,31),[sum(x['FinishReason']=='GoalReached' for x in series[:n])/n for n in range(1,31)],color=color,alpha=.4)
    ax.set(xlabel='Naturally completed training episodes',ylabel='Cumulative training GoalReached fraction',ylim=(-.05,1.05))
    fig.tight_layout();fig.savefig(OUT/'training_success.png');plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4))
    for version,color in ((1,'#245d9b'),(2,'#c86422')):
        for seed in config['training']['seed_bases']:
            series=sorted((r for r in evaluation_models if r['TrainingSeed']==seed and r['StateVersion']==version),key=lambda r:r['CheckpointEpisode'])
            ax.plot([10,30],[r['GoalRate'] for r in series],marker='o',color=color,alpha=.55)
    ax.axhline(1,color='gray',ls='--',label='Empty Q, 5/5')
    ax.set(xlabel='Completed natural training episodes',ylabel='Frozen GoalReached fraction (5 development seeds)',ylim=(-.05,1.05))
    ax.legend();fig.tight_layout();fig.savefig(OUT/'frozen_success.png');plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4))
    for version,color in ((1,'#245d9b'),(2,'#c86422')):
        for seed in config['training']['seed_bases']:
            series=sorted((r for r in evaluation_models if r['TrainingSeed']==seed and r['StateVersion']==version),key=lambda r:r['CheckpointEpisode'])
            ax.plot([r['CommittedUpdatesAtCheckpoint'] for r in series],
                    [r['GoalRate'] for r in series],marker='o',color=color,alpha=.55)
    ax.axhline(1,color='gray',ls='--',label='Empty Q, 5/5')
    ax.set(xlabel='Actual committed Q updates at natural checkpoint',
           ylabel='Frozen GoalReached fraction (5 development seeds)',ylim=(-.05,1.05))
    ax.legend();fig.tight_layout();fig.savefig(OUT/'frozen_success_by_updates.png');plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4))
    for version,color in ((1,'#245d9b'),(2,'#c86422')):
        for seed in config['training']['seed_bases']:
            series=sorted((r for r in evaluation_models if r['TrainingSeed']==seed and r['StateVersion']==version),key=lambda r:r['CheckpointEpisode'])
            ax.plot([10,30],[r['MeanReturn'] for r in series],marker='o',color=color,alpha=.55)
    ax.axhline(next(r['MeanReturn'] for r in evaluation_models if r['CheckpointEpisode']==0),
               color='gray',ls='--',label='Empty Q')
    ax.set(xlabel='Completed natural training episodes',ylabel='Mean frozen episode return')
    ax.legend();fig.tight_layout();fig.savefig(OUT/'frozen_return.png');plt.close(fig)
    print(json.dumps({'training_models':training_models,'evaluation_models':evaluation_models,'reproduction':reproduction},indent=2))


if __name__=='__main__':
    main()
