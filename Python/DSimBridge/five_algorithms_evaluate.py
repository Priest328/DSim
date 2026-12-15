"""Frozen single-arena evaluations; explicit model provenance is required."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from final_experiment_control import ROOT,OUTPUT,digest,atomic_json,exclusive_experiment

ALGORITHMS=('episodic_q','td_q','sarsa','double_q','ppo')


def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['execute','status','report'])
    p.add_argument('--algorithm',choices=ALGORITHMS,required=True);p.add_argument('--model',type=Path,required=True)
    p.add_argument('--run-id',type=int,required=True);p.add_argument('--seed-base',type=int,choices=[9900,19900],default=9900)
    p.add_argument('--episodes',type=int,default=50);p.add_argument('--training-budget',type=int,required=True)
    p.add_argument('--model-role',choices=['final_training','completed_stage','historical','pilot'],required=True)
    p.add_argument('--dry-run',action='store_true');args=p.parse_args()
    if not args.model.is_file():p.error('Model file does not exist')
    if not 1<=args.episodes<=100:p.error('Evaluation budget must be 1..100')
    if args.algorithm=='ppo':
        command=[sys.executable,str(Path(__file__).with_name('benchmark_policies.py')),
            '--first-run',str(args.run_id-3),'--policies','trained_ppo','--checkpoint',str(args.model.resolve()),
            '--episodes',str(args.episodes),'--scenario-seed',str(args.seed_base),'--slomo','1','--difficulty','Medium',
            '--observation-version','2','--reward-version','2','--stable-cover']
    else:
        command=[sys.executable,str(Path(__file__).with_name('cpp_smoke.py')),'--run-id',str(args.run_id),
            '--pair-limit','1','--only-pair','0','--algorithm-source',str(ALGORITHMS.index(args.algorithm)),
            '--evaluation-table',str(args.model.resolve()),'--episodes',str(args.episodes),'--time-scale','1',
            '--timeout','10800','--scenario-seed',str(args.seed_base),'--difficulty','Medium','--difficulty-pairs','0',
            '--reward-version','2','--stable-cover','--exact-episode-limit','--seeded-training-rng',
            '--parallel-seed-interleave','--memory-audit','--memory-headroom-gb','4','--process-commit-limit-gb','10']
    provenance=dict(algorithm=args.algorithm,model=str(args.model.resolve()),model_sha256=digest(args.model),
        model_role=args.model_role,training_budget=args.training_budget,
        training_budget_unit='valid_transitions' if args.algorithm=='ppo' else 'completed_episodes',
        evaluation_run_id=args.run_id,evaluation_seed_base=args.seed_base,evaluation_episodes=args.episodes,
        deterministic=True,updates_enabled=False,command=command)
    file=OUTPUT/f'evaluation_{args.run_id}_provenance.json'
    if args.dry_run:print(json.dumps(provenance,indent=2));return
    folder=ROOT/'Saved/Experiments'/f'Run_{args.run_id}'
    if args.mode in ('report','status'):
        print(json.dumps(dict(**provenance,artifacts_exist=folder.exists()),indent=2));return
    with exclusive_experiment():
        if folder.exists():raise RuntimeError('Existing evaluation preserved; choose a fresh RunId')
        atomic_json(file,dict(**provenance,status='RUNNING'))
        with (ROOT/'Saved/Logs'/f'EvaluationFinal_{args.run_id}.log').open('x') as log:
            subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
        assert digest(args.model)==provenance['model_sha256']
        summary=json.loads((folder/'run_summary.json').read_text())
        assert summary['Complete'] and summary['ErrorCount']==0 and summary['CompletedEpisodes']==args.episodes
        atomic_json(file,dict(**provenance,status='COMPLETED',model_sha256_after=digest(args.model)))


if __name__=='__main__':main()
