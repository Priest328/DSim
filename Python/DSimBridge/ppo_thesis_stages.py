"""Independent, completed PPO training/evaluation units using existing runners.

No exact resume claim. An interrupted attempt is preserved; --new-attempt creates a fresh model.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from final_experiment_control import ROOT,OUTPUT,atomic_json,digest,exclusive_experiment

STEPS={'A':512,'B':2048,'C':4096,'D':10240}
SEEDS=(6100,16100)


def unit(stage,seed,attempt):
    base=2000+list(STEPS).index(stage)*100+SEEDS.index(seed)*40+attempt*2
    return dict(stage=stage,seed=seed,attempt=attempt,steps=STEPS[stage],train_run=base,eval_run=base+1,
                interpretation='Independent fresh-model run, not continuation of earlier stages')


def commands(item,eval_episodes):
    train=[sys.executable,str(Path(__file__).with_name('ppo_smoke.py')),'--train-only',
           '--train-run',str(item['train_run']),'--steps',str(item['steps']),'--n-steps','256',
           '--time-scale','1','--train-seed',str(item['seed']),'--checkpoint-every','2048']
    evaluate=[sys.executable,str(Path(__file__).with_name('benchmark_policies.py')),
        '--first-run',str(item['eval_run']-3),'--policies','trained_ppo','--episodes',str(eval_episodes),
        '--scenario-seed','9900','--policy-seed',str(item['seed']),'--slomo','1','--difficulty','Medium',
        '--observation-version','2','--reward-version','2','--stable-cover',
        '--checkpoint',str(ROOT/'Saved/Experiments'/f"Run_{item['train_run']}"/'ppo_model.zip')]
    return train,evaluate


def training_valid(item):
    folder=ROOT/'Saved/Experiments'/f"Run_{item['train_run']}"
    result=json.loads((folder/'training_summary.json').read_text())
    assert result['valid_executed_steps']==item['steps']
    assert result['observations_and_rewards_finite'] and result['policy_parameters_finite']
    assert (folder/'ppo_model.zip').is_file()
    summary=json.loads((folder/'run_summary.json').read_text())
    assert summary['Complete'] and summary['ErrorCount']==0
    return result


def describe(item):
    state=dict(item,training='NOT_STARTED',evaluation='NOT_STARTED')
    train=ROOT/'Saved/Experiments'/f"Run_{item['train_run']}"
    evaluation=ROOT/'Saved/Experiments'/f"Run_{item['eval_run']}"
    if train.exists():
        try:training_valid(item);state['training']='COMPLETED'
        except (OSError,ValueError,KeyError,AssertionError):state['training']='INCOMPLETE_OR_ACTIVE'
        trace=train/'python_trace.jsonl'
        if trace.exists():
            count=0
            with trace.open(encoding='utf-8') as file:
                for line in file:
                    try:event=json.loads(line)
                    except json.JSONDecodeError:continue  # uncommitted trailing line after interruption
                    count+=event.get('event')=='step' and event.get('info',{}).get('action_executed') is not False
            state['observed_valid_transition_messages']=count
            state['counter_scope']='Observed bridge messages; completed training budget requires validated training_summary'
    if evaluation.exists():
        state['evaluation']='COMPLETED' if (evaluation/'benchmark_result.json').exists() else 'INCOMPLETE_OR_ACTIVE'
    return state


def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['execute','status','report'])
    p.add_argument('--stage',choices=STEPS,default='B');p.add_argument('--seed',type=int,choices=SEEDS,default=6100)
    p.add_argument('--attempt',type=int,default=0);p.add_argument('--new-attempt',action='store_true')
    p.add_argument('--eval-run-id',type=int,help='Fresh evaluation RunId; reuse an already completed training checkpoint')
    p.add_argument('--eval-episodes',type=int,default=50);p.add_argument('--dry-run',action='store_true')
    args=p.parse_args()
    if not 0<=args.attempt<20 or not 1<=args.eval_episodes<=100:p.error('Invalid attempt/evaluation budget')
    item=unit(args.stage,args.seed,args.attempt)
    if args.eval_run_id is not None:
        if args.new_attempt or args.eval_run_id==item['train_run']:p.error('Invalid evaluation retry combination')
        item['eval_run']=args.eval_run_id
    train_command,eval_command=commands(item,args.eval_episodes)
    if args.dry_run:
        print(json.dumps(dict(**item,training_command=train_command,evaluation_command=eval_command,
            observation=2,reward=2,episode_timeout_simulated_seconds=65,exact_resume=False,
            effective_defaults_to_verify=dict(gamma=.99,learning_rate=.0003,clip_range=.2,batch_size=64,device='cpu')),indent=2));return
    if args.mode in ('status','report'):
        value=describe(item);print(json.dumps(value,indent=2))
        if args.mode=='report':atomic_json(OUTPUT/f"ppo_stage_status_{args.stage}_{args.seed}_{args.attempt}.json",value)
        return
    with exclusive_experiment():
        if args.new_attempt:
            while any((ROOT/'Saved/Experiments'/f"Run_{item[k]}").exists() for k in ('train_run','eval_run')):
                args.attempt+=1
                if args.attempt>=20:raise RuntimeError('No free attempt IDs')
                item=unit(args.stage,args.seed,args.attempt)
            train_command,eval_command=commands(item,args.eval_episodes)
        train=ROOT/'Saved/Experiments'/f"Run_{item['train_run']}"
        evaluation=ROOT/'Saved/Experiments'/f"Run_{item['eval_run']}"
        control=OUTPUT/f"ppo_stage_{args.stage}_{args.seed}_{args.attempt}_{item['eval_run']}_control.json"
        atomic_json(control,dict(**item,status='RUNNING',git_sha=subprocess.check_output(
            ['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            map_sha256=digest(ROOT/'Content/Maps/L_TestMap.umap'),
            runner_sha256=digest(__file__),training_command=train_command,evaluation_command=eval_command))
        if not train.exists():
            with (ROOT/'Saved/Logs'/f"PPOStage_{item['train_run']}.log").open('x') as log:
                subprocess.run(train_command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
        training_valid(item)  # Existing interrupted runs never become implicit resume.
        checkpoint=train/'ppo_model.zip';before=digest(checkpoint)
        subprocess.run([sys.executable,'-c',
            'import json,sys; from pathlib import Path; from stable_baselines3 import PPO; '
            'm=PPO.load(sys.argv[1],device="cpu"); '
            'd={k:getattr(m,k) for k in ("gamma","learning_rate","n_steps","batch_size","num_timesteps")}; '
            'd.update(clip_range=m.clip_range(1.0),device=str(m.device),observation_size=m.observation_space.shape[0]); '
            'assert d["gamma"]==.99 and d["learning_rate"]==.0003 and d["clip_range"]==.2; '
            'assert d["n_steps"]==256 and d["batch_size"]==64 and d["observation_size"]==13; '
            'Path(sys.argv[2]).write_text(json.dumps(d,indent=2))',
            str(checkpoint),str(train/'ppo_effective_config.json')],check=True,cwd=ROOT)
        if not evaluation.exists():
            with (ROOT/'Saved/Logs'/f"PPOStageEval_{item['eval_run']}.log").open('x') as log:
                subprocess.run(eval_command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
        assert (evaluation/'benchmark_result.json').is_file(), 'Partial evaluation preserved; use a new attempt'
        assert json.loads((evaluation/'benchmark_result.json').read_text())['episodes']==args.eval_episodes
        summary=json.loads((evaluation/'run_summary.json').read_text())
        assert summary['Complete'] and summary['ErrorCount']==0
        assert digest(checkpoint)==before, 'Evaluation modified the model'
        atomic_json(OUTPUT/f"ppo_stage_{args.stage}_{args.seed}_{args.attempt}_{item['eval_run']}.json",
            dict(**describe(item),checkpoint_sha256=before,evaluation_separate_process=True,learn_in_evaluation=False,
                 evaluation_episodes=args.eval_episodes,evaluation_seed_base=9900))


if __name__=='__main__':main()
