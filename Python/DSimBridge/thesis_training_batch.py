"""Sequential approved matrix over existing runners, with fail-closed artifact checks.

No resume: an existing RunId stops execution. Holdout/performance are plans only.
"""
import argparse
import csv
import hashlib
import json
import subprocess
import sys
import shutil
import platform
from importlib.metadata import version
from statistics import mean, median
from pathlib import Path

from validate_thesis_training import ROOT, finite, validate

CONFIG = ROOT / 'Python/DSimBridge/configs/thesis_final_v2.json'
ALGORITHMS = ('episodic_q', 'td_q', 'sarsa', 'double_q')


def matrix():
    runs = []
    for i, algorithm in enumerate(ALGORITHMS):
        for j, seed in enumerate((6100, 16100, 26100)):
            runs.append(dict(run_id=1000+i*3+j, algorithm=algorithm, seed=seed, episodes=300, steps=0))
    runs.extend(dict(run_id=1012+j, algorithm='ppo', seed=seed, episodes=0, steps=10240)
                for j, seed in enumerate((6100, 16100)))
    return runs


def ppo_validate(run_id, steps):
    folder = ROOT / 'Saved/Experiments' / f'Run_{run_id}'
    summary = json.loads((folder/'run_summary.json').read_text())
    training = json.loads((folder/'training_summary.json').read_text())
    finite(summary); finite(training)
    assert summary['Complete'] and summary['ErrorCount'] == 0
    assert summary['ExecutedActions'] == training['valid_executed_steps'] == steps
    assert training['observations_and_rewards_finite'] and training['policy_parameters_finite']
    assert (folder/'ppo_model.zip').is_file()
    checkpoint_hash=hashlib.sha256((folder/'ppo_model.zip').read_bytes()).hexdigest()
    events=[json.loads(line) for line in (folder/'python_trace.jsonl').read_text().splitlines()]
    finite(events)
    transitions=[event for event in events if event['event']=='step']
    # Gym adapter marks unexecuted episode_end explicitly false; ordinary
    # nonterminal transition messages omit the flag (collector uses same rule).
    assert sum(event['info'].get('action_executed') is not False for event in transitions)==steps
    assert all(len(event['observation'])==13 for event in events)
    manifest=json.loads((folder/'manifest.json').read_text())
    config=json.loads(CONFIG.read_text())
    assert manifest['config_sha256']==hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    assert manifest['map_sha256']==config['map_sha256']
    assert manifest['world_time_scale']==1 and manifest['observation_version']==2 and manifest['reward_schema_version']==2
    episodes=[]
    for path in folder.rglob('episode_summary.csv'):
        episodes.extend(csv.DictReader(path.open(encoding='utf-8-sig')))
    assert [int(r['EpisodeSeed']) for r in episodes]==[manifest['seed']+i*7919 for i in range(len(episodes))]
    # A separate Python process loads the actual checkpoint, without learn().
    subprocess.run([sys.executable, '-c',
        'from stable_baselines3 import PPO; import sys,torch,json; from pathlib import Path; '
        'm=PPO.load(sys.argv[1],device="cpu"); '
        'assert all(torch.isfinite(p).all() for p in m.policy.parameters()); '
        'assert m.observation_space.shape==(13,) and m.action_space.n==3; '
        'd={k:getattr(m,k) for k in ("learning_rate","gamma","gae_lambda","n_steps","batch_size",'
        '"n_epochs","ent_coef","vf_coef","max_grad_norm","target_kl","normalize_advantage","seed","num_timesteps")}; '
        'd["clip_range"]=m.clip_range(1.0); d["policy"]=str(m.policy); '
        'Path(sys.argv[2]).write_text(json.dumps(d,indent=2)); print("checkpoint load PASS")',
        str(folder/'ppo_model.zip'),str(folder/'ppo_effective_parameters.json')], check=True)
    assert hashlib.sha256((folder/'ppo_model.zip').read_bytes()).hexdigest()==checkpoint_hash
    (folder/'checkpoint_load_validation.json').write_text(json.dumps({
        'pass':True,'separate_process':True,'learn_called':False,'sha256_before':checkpoint_hash,
        'sha256_after':checkpoint_hash}),encoding='utf-8')
    return summary


def write_rows(path, rows, fields):
    with path.open('w', encoding='utf-8', newline='') as file:
        writer=csv.DictWriter(file,fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def report():
    rows=[]
    for item in matrix():
        folder=ROOT/'Saved/Experiments'/f"Run_{item['run_id']}"
        row={**item,'status':'NOT_STARTED','completed_episodes':'','executed_actions':'','wall_seconds':'',
             'goal_reached':'','deaths':'','timeouts':'','mean_reward':'','median_reward':'','mean_episode_duration':'',
             'ue_cpu_average':'','ue_ram_peak_mb':'','git_sha':'','config_sha256':''}
        if folder.exists():
            row['status']='IN_PROGRESS_OR_INCOMPLETE'
            if (folder/'batch_validation.json').exists():
                row['status']='VALIDATED'
            if (folder/'manifest.json').exists():
                m=json.loads((folder/'manifest.json').read_text())
                row.update(git_sha=m['git_sha'],config_sha256=m.get('config_sha256',''))
            if (folder/'run_summary.json').exists():
                s=json.loads((folder/'run_summary.json').read_text())
                row.update(completed_episodes=s['CompletedEpisodes'],executed_actions=s['ExecutedActions'],
                           wall_seconds=s['WallSeconds'],goal_reached=s['GoalReached'],
                           deaths=s['BotKilledByDrone'],timeouts=s['Timeout'])
                row.update(ue_cpu_average=s.get('AverageCpuPercent',s.get('UEProcess',{}).get('average_cpu_percent')),
                           ue_ram_peak_mb=s.get('PeakRamMB',s.get('UEProcess',{}).get('peak_ram_mb')))
                episodes=[]
                for path in folder.rglob('episode_summary.csv'):
                    episodes.extend(csv.DictReader(path.open(encoding='utf-8-sig')))
                if episodes:
                    rewards=[float(r['TotalReward']) for r in episodes]
                    row.update(mean_reward=mean(rewards),median_reward=median(rewards),
                               mean_episode_duration=mean(float(r['EpisodeDuration']) for r in episodes))
        rows.append(row)
    write_rows(ROOT/'THESIS_TRAINING_RUNS.csv',rows,list(rows[0]))
    return rows


def execute():
    config_hash=hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    config=json.loads(CONFIG.read_text())
    assert config['tabular_training_seeds']==[6100,16100,26100]
    assert config['ppo_training_seeds']==[6100,16100]
    assert config['planned_budgets']['tabular_episodes_per_seed']==300
    assert config['planned_budgets']['ppo_valid_transitions_per_seed']==10240
    assert hashlib.sha256((CONFIG.parent/'thesis_final_v1.json').read_bytes()).hexdigest()==config['previous_config_sha256']
    code_sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    # Every pilot must have passed before any final Run is created.
    for run in range(930,934):
        validate(run,5,6100)
    ppo_validate(934,512)
    execution=ROOT/'Saved/ThesisTrainingExecution'
    execution.mkdir(exist_ok=True)
    with (execution/'execution_manifest.json').open('x',encoding='utf-8') as file:
        json.dump({'git_sha':code_sha,'config_sha256':config_hash,'platform':platform.platform(),
            'python':sys.version,'packages':{name:version(name) for name in
                ('stable-baselines3','gymnasium','numpy','torch','websockets','psutil')},
            'matrix':matrix()},file,indent=2)
    for item in matrix():
        if shutil.disk_usage(ROOT).free < 25 * 1024**3:
            raise RuntimeError('Less than 25 GiB free; preserving raw data and stopping before next Run')
        assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()==code_sha
        assert hashlib.sha256(CONFIG.read_bytes()).hexdigest()==config_hash
        subprocess.run(['git','diff','--exit-code','HEAD','--','Source','Python','Config','Content','DSim.uproject'],
                       cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
        folder=ROOT/'Saved/Experiments'/f"Run_{item['run_id']}"
        if folder.exists():
            raise RuntimeError(f'No automatic resume or overwrite: {folder}')
        command=[sys.executable,str(Path(__file__).with_name('thesis_experiments.py')),'train',
                 '--config',str(CONFIG),'--algorithm',item['algorithm'],'--run-id',str(item['run_id']),
                 '--seed',str(item['seed'])]
        print('START',item,flush=True)
        (execution/'status.json').write_text(json.dumps({'status':'RUNNING','current':item}),encoding='utf-8')
        log=ROOT/'Saved/Logs'/f"ThesisTraining_{item['run_id']}.log"
        with log.open('x',encoding='utf-8') as output:
            process=subprocess.Popen(command,cwd=ROOT,stdout=output,stderr=subprocess.STDOUT)
            while True:
                try:
                    result=process.wait(timeout=30)
                    if result:
                        raise subprocess.CalledProcessError(result, command)
                    break
                except subprocess.TimeoutExpired:
                    report()
        if item['algorithm']=='ppo':
            s=ppo_validate(item['run_id'],item['steps'])
        else:
            s=validate(item['run_id'],item['episodes'],item['seed'])['summary']
        (folder/'batch_validation.json').write_text(json.dumps({'pass':True,'config_sha256':config_hash,
            'git_sha':code_sha,'summary':s},indent=2),encoding='utf-8')
        from thesis_training_analysis import main as analyze
        analyze()
        print('VALIDATED',item['run_id'],flush=True)
    (execution/'status.json').write_text(json.dumps({'status':'COMPLETED','validated_runs':14}),encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=('execute','report'))
    a=p.parse_args()
    if a.mode=='execute':
        try:
            execute()
        except Exception as error:
            report()
            status=ROOT/'Saved/ThesisTrainingExecution/status.json'
            status.parent.mkdir(exist_ok=True)
            status.write_text(json.dumps({'status':'STOPPED','error':repr(error)}),encoding='utf-8')
            print('STOPPED: technical failure',repr(error),flush=True)
            raise
    else:
        report()
