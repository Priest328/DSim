"""Bounded fixed-action diagnostics. Abort on the first invalid run; never overwrite a RunId."""
import argparse,csv,hashlib,json,math,statistics,subprocess,sys
from pathlib import Path
from benchmark_contract import episode_budgets
from final_experiment_control import ROOT,exclusive_experiment

CONFIG=Path(__file__).with_name('configs')/'fixed_workload_v1.json'
def planned(config):
    first=config['first_run_id'];items=[]
    for arenas in config['arena_counts']:
        for fps in config['fps_caps']:
            items.append(dict(run_id=first+len(items),arenas=arenas,fps=fps,actions=config['warmup_executed_actions'],warmup=True))
            for i in range(config['measured_repetitions']):
                items.append(dict(run_id=first+len(items),arenas=arenas,fps=fps,actions=config['fixed_executed_actions_per_run'],warmup=False,repeat=i+1))
    return items

def command(item,config):
    n=item['arenas'];return [sys.executable,str(Path(__file__).with_name('cpp_smoke.py')),'--run-id',str(item['run_id']),
        '--pair-limit',str(n),'--benchmark-arenas',str(n),'--fixed-actions',str(item['actions']),
        '--episodes','1000000','--all-pairs-rl','--scripted-policy',config['policy'],'--time-scale',str(config['time_scale']),
        '--difficulty',config['scenario'],'--difficulty-pairs',','.join(map(str,range(n))),
        '--scenario-seed',str(config['seed_base']),'--reward-version',str(config['reward_schema']),
        '--stable-cover','--seeded-training-rng','--parallel-seed-interleave','--exact-episode-limit',
        '--max-fps',str(item['fps']),'--config-sha256',hashlib.sha256(CONFIG.read_bytes()).hexdigest(),'--timeout','600']

def validate(item,config):
    p=ROOT/'Saved/Experiments'/f"Run_{item['run_id']}";s=json.loads((p/'run_summary.json').read_text());m=json.loads((p/'manifest.json').read_text());
    rows=[r for f in p.glob('Arena_*/episode_summary.csv') for r in csv.DictReader(f.open(encoding='utf-8-sig'))]
    assert s['Complete'] and s['ErrorCount']==0 and s['FixedActionBudgetMode'] and s['ActiveArenaCount']==item['arenas']
    assert s['ExecutedActions']==item['actions']==sum(int(r['ExecutedActions']) for r in rows)
    assert s['FixedWorldSteps']>0 and s['FixedSimulatedSeconds']>0 and s['WallSeconds']>0
    assert m['fixed_action_budgets']==episode_budgets(item['actions'],item['arenas'])
    assert m['config_sha256']==hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    assert m['fps_cap_request']==item['fps'] and m['source_snapshot_sha256'] and m['hardware']
    assert next(v for k,v in m['sha256'].items() if k.replace(chr(92),'/').endswith('Content/Maps/L_TestMap.umap'))==config['map_sha256']
    assert len({(r['PairIndex'],r['EpisodeId']) for r in rows})==len(rows)
    assert [sum(int(r['ExecutedActions']) for r in rows if int(r['PairIndex'])==pair)
            for pair in range(item['arenas'])]==m['fixed_action_budgets']
    assert all(r['FinishReason'].endswith(('GoalReached','BotKilledByDrone','DroneCrashed','Timeout','StoppedManually')) for r in rows)
    return dict(**item,episodes=len(rows),world_steps=s['FixedWorldSteps'],simulated_seconds=s['FixedSimulatedSeconds'],
                wall_seconds=s['WallSeconds'],actions_per_second=item['actions']/s['WallSeconds'],
                sim_seconds_per_second=s['FixedSimulatedSeconds']/s['WallSeconds'],cpu_percent=s['AverageCpuPercent'],
                peak_ram_mb=s['PeakRamMB'],outcomes={k:s[k] for k in ('GoalReached','BotKilledByDrone','DroneCrashed','Timeout')})

def main():
    global CONFIG
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('plan','execute','report'))
    p.add_argument('--config',type=Path,default=CONFIG)
    a=p.parse_args();CONFIG=a.config.resolve();config=json.loads(CONFIG.read_text());items=planned(config)
    if a.mode=='plan':print(json.dumps([dict(**i,command=command(i,config)) for i in items],indent=2));return
    out=ROOT/'Saved/ReliabilityValidation'
    if CONFIG.name!='fixed_workload_v1.json':out=out/CONFIG.stem
    out.mkdir(parents=True,exist_ok=True)
    if a.mode=='execute':
        with exclusive_experiment():
            for item in items:
                folder=ROOT/'Saved/Experiments'/f"Run_{item['run_id']}"
                if folder.exists():validate(item,config);continue
                with (out/f"fixed_{item['run_id']}.log").open('x') as log:
                    subprocess.run(command(item,config),cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
                validate(item,config);print('completed',item['run_id'],flush=True)
    records=[validate(i,config) for i in items if (ROOT/'Saved/Experiments'/f"Run_{i['run_id']}"/'run_summary.json').exists()]
    (out/'fixed_workload_results.json').write_text(json.dumps(records,indent=2))
    if records:
        import matplotlib.pyplot as plt
        for key in ('actions_per_second','cpu_percent','world_steps','sim_seconds_per_second'):
            fig,ax=plt.subplots()
            for fps in config['fps_caps']:
                group=[r for r in records if r['fps']==fps and not r['warmup']]
                ax.plot([r['repeat'] for r in group],[r[key] for r in group],'o-',label=f'FPS cap {fps}')
            ax.set(xlabel='Independent process repeat',ylabel=key);ax.legend();fig.tight_layout();fig.savefig(out/f'fixed_{key}.png');plt.close(fig)
    print(json.dumps({'completed_measured':sum(not r['warmup'] for r in records),'planned_measured':sum(not i['warmup'] for i in items)},indent=2))
if __name__=='__main__':main()
