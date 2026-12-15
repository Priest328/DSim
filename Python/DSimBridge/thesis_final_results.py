"""Derived results only. Missing evaluations stay missing; historical data are not pooled."""
import argparse
import csv
import json
import statistics
import zipfile
from pathlib import Path
from final_experiment_control import ROOT,OUTPUT,atomic_json,digest

ALGORITHMS=('episodic_q','td_q','sarsa','double_q','ppo')


def evaluation_record(provenance):
    folder=ROOT/'Saved/Experiments'/f"Run_{provenance['evaluation_run_id']}"
    summary=json.loads((folder/'run_summary.json').read_text())
    assert summary['Complete'] and summary['ErrorCount']==0
    rows=[]
    for path in folder.glob('Arena_*/episode_summary.csv'):
        rows.extend(csv.DictReader(path.open(encoding='utf-8-sig')))
    assert len(rows)==provenance['evaluation_episodes']
    assert [int(r['EpisodeSeed']) for r in rows]==[provenance['evaluation_seed_base']+i*7919 for i in range(len(rows))]
    reasons=[r['FinishReason'].split('::')[-1] for r in rows]
    model=Path(provenance['model']);assert digest(model)==provenance['model_sha256']
    manifest=json.loads((folder/'manifest.json').read_text())
    # Older PPO evaluation manifests lack map hashes. Preserve that missing value;
    # do not drop a completed evaluation or infer its geometry from today's map.
    map_hash=manifest.get('map_sha256') or next((v for k,v in manifest.get('sha256',{}).items() if k.endswith('L_TestMap.umap')),None)
    cover=''
    if (folder/'benchmark_result.json').exists():
        cover=json.loads((folder/'benchmark_result.json').read_text()).get('cover_reached_count','')
    elif (ROOT/'Saved/Logs'/f"DSim_Cpp_{provenance['evaluation_run_id']}.log").exists():
        # Reward v2 event is once per episode; label it as event count, not survival efficacy.
        with (ROOT/'Saved/Logs'/f"DSim_Cpp_{provenance['evaluation_run_id']}.log").open(errors='replace') as log:
            cover=sum('[CoverReward] pair=0 ' in line for line in log)
    return dict(Algorithm=provenance['algorithm'],Status='COMPLETED',ModelRole=provenance['model_role'],
        Model=provenance['model'],ModelSHA256=provenance['model_sha256'],EvaluationRunId=provenance['evaluation_run_id'],
        TrainingBudget=provenance['training_budget'],TrainingBudgetUnit=provenance['training_budget_unit'],
        EvaluationEpisodes=len(rows),SeedBase=provenance['evaluation_seed_base'],GitSHA=manifest['git_sha'],MapSHA256=map_hash,
        GoalReachedRate=reasons.count('GoalReached')/len(rows),BotKilledByDroneRate=reasons.count('BotKilledByDrone')/len(rows),
        TimeoutRate=reasons.count('Timeout')/len(rows),DroneCrashedRate=reasons.count('DroneCrashed')/len(rows),
        MeanEpisodeReward=statistics.mean(float(r['TotalReward']) for r in rows),
        MeanEpisodeDuration=statistics.mean(float(r['EpisodeDuration']) for r in rows),
        ExecutedActions=sum(int(r['ExecutedActions']) for r in rows),CoverReachedEvents=cover,
        ModelFileBytes=model.stat().st_size,WallClockSeconds=summary['WallSeconds'])


def report():
    OUTPUT.mkdir(parents=True,exist_ok=True)
    provenances=[json.loads(p.read_text()) for p in OUTPUT.glob('evaluation_*_provenance.json')]
    for path in OUTPUT.glob('ppo_stage_*.json'):
        p=json.loads(path.read_text())
        if p.get('evaluation')!='COMPLETED' or 'checkpoint_sha256' not in p:continue
        provenances.append(dict(algorithm='ppo',model=str(ROOT/'Saved/Experiments'/f"Run_{p['train_run']}"/'ppo_model.zip'),
            model_sha256=p['checkpoint_sha256'],model_role='completed_stage',training_budget=p['steps'],
            training_budget_unit='valid_transitions',evaluation_run_id=p['eval_run'],
            evaluation_seed_base=p['evaluation_seed_base'],evaluation_episodes=p['evaluation_episodes'],status='COMPLETED'))
    records=[];errors=[]
    for p in provenances:
        if p.get('status')!='COMPLETED':continue
        try:records.append(evaluation_record(p))
        except (OSError,ValueError,KeyError,AssertionError) as error:errors.append(str(error))
    for algorithm in ALGORITHMS:
        if not any(r['Algorithm']==algorithm for r in records):
            records.append(dict(Algorithm=algorithm,Status='NOT_EVALUATED'))
    fields=list(dict.fromkeys(k for row in records for k in row))
    with (OUTPUT/'THESIS_FIVE_ALGORITHMS_COMPARISON.csv').open('w',newline='',encoding='utf-8') as file:
        writer=csv.DictWriter(file,fieldnames=fields);writer.writeheader();writer.writerows(records)
    valid=[r for r in records if r['Status']=='COMPLETED']
    if valid:
        import matplotlib.pyplot as plt
        for key in ('GoalReachedRate','MeanEpisodeReward','MeanEpisodeDuration'):
            fig,ax=plt.subplots()
            ax.bar([f"{r['Algorithm']}\nRun {r['EvaluationRunId']}" for r in valid],[r[key] for r in valid])
            ax.set_ylabel(key);fig.tight_layout();fig.savefig(OUTPUT/f'THESIS_ALGORITHMS_{key}.png');plt.close(fig)
    # Each PPO run gets its own curve, never concatenate independent stages.
    for p in provenances:
        if p['algorithm']!='ppo' or p.get('status')!='COMPLETED':continue
        folder=Path(p['model']).parent;monitor=folder/'monitor.monitor.csv'
        if monitor.exists():
            import matplotlib.pyplot as plt
            with monitor.open() as file:points=list(csv.DictReader(line for line in file if not line.startswith('#')))
            if points:
                fig,axes=plt.subplots(2,1,sharex=True)
                axes[0].plot([float(r['r']) for r in points]);axes[0].set_ylabel('Episode reward')
                axes[1].plot([int(r['l']) for r in points]);axes[1].set(ylabel='Episode transitions',xlabel='Completed training episode')
                fig.tight_layout();fig.savefig(OUTPUT/f'PPO_{folder.name}_learning.png');plt.close(fig)
    text=['# Підсумок фактичних результатів',
        f'Завершених перевірених evaluation-моделей: {len(valid)}. Відсутні результати позначено NOT_EVALUATED.',
        'Historical Run_016 не об’єднано з новою серією: інші бюджети та epsilon потребують окремої інтерпретації.',
        'Табличні budgets — completed episodes; PPO — valid executed transitions. Ці одиниці не прирівнюються.',
        'Незалежні PPO stages не є продовженням тієї самої моделі. Однакові holdout seed не гарантують побітової фізики UE.',
        'CoverReachedEvents описує досягнення укриття, а не доказ виживання завдяки укриттю.',
        'Критерій повного завершення ще не виконаний, якщо відсутні будь-які з п’яти evaluation або benchmark 1/2/4.',
        'Помилки перевірки: '+repr(errors)]
    (OUTPUT/'THESIS_FINAL_RESULTS_SUMMARY.md').write_text('\n\n'.join(text),encoding='utf-8')
    atomic_json(OUTPUT/'results_manifest.json',dict(records=records,validation_errors=errors,
        toolkit_sha256={p.name:digest(p) for p in Path(__file__).parent.glob('*benchmark*.py')},
        primary_run_ids=sorted({r['EvaluationRunId'] for r in valid}),historical_runs_not_pooled=[16,946,1000]))
    return valid


def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['status','report','execute']);p.add_argument('--dry-run',action='store_true');p.add_argument('--zip',action='store_true');a=p.parse_args()
    if a.dry_run:print('Read committed evaluation artifacts; create derived CSV/plots and optional timestamped audit ZIP. No UE launch.');return
    if a.mode=='status':
        print((OUTPUT/'results_manifest.json').read_text() if (OUTPUT/'results_manifest.json').exists() else 'No generated results');return
    valid=report()
    if a.zip:
        import datetime
        name=OUTPUT/f'DSim_Final_Results_{datetime.datetime.now():%Y%m%d_%H%M%S}.zip'
        with zipfile.ZipFile(name,'x',zipfile.ZIP_DEFLATED) as archive:
            for path in OUTPUT.iterdir():
                if path.is_file() and path.suffix!='.zip':archive.write(path,path.name)
            for path in Path(__file__).parent.glob('*.py'):archive.write(path,str(path.relative_to(ROOT)))
            for path in Path(__file__).parent.joinpath('configs').glob('*.json'):archive.write(path,str(path.relative_to(ROOT)))
            for row in valid:
                folder=ROOT/'Saved/Experiments'/f"Run_{row['EvaluationRunId']}"
                for path in folder.rglob('*'):
                    if path.is_file() and path.suffix in ('.csv','.json','.jsonl'):archive.write(path,str(path.relative_to(ROOT)))
                model=Path(row['Model']);archive.write(model,str(model.relative_to(ROOT)))
                for name_ in ('manifest.json','training_summary.json','run_summary.json','monitor.monitor.csv','ppo_effective_config.json'):
                    path=model.parent/name_
                    if path.exists():archive.write(path,str(path.relative_to(ROOT)))
                for path in (model.parent/'optimizer_metrics').glob('*.csv'):
                    archive.write(path,str(path.relative_to(ROOT)))
        with zipfile.ZipFile(name) as archive:assert archive.testzip() is None
        print(name)


if __name__=='__main__':main()
