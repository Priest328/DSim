"""Predeclared, sequential 30-natural-episode shared-Q pilot; no implicit reruns."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from shared_q_contract import validate_run
from tactical_extended_frozen import ROOT, SMOKE, command as frozen_command, digest, ensure_ue_absent

CONFIG = Path(__file__).with_name('configs') / 'tactical_30_episode_pilot_v1.json'
TRAIN_IDS = list(range(8900, 8906))
EVAL_SEEDS = (9720, 9721, 9722, 9730, 9820)


def training_command(run_id, seed, version):
    args = frozen_command(run_id, seed, 8610 if version == 1 else 8612)
    cp_index = args.index('--shared-q-evaluation-checkpoint')
    del args[cp_index:cp_index+2]
    epsilon_index = args.index('--shared-q-epsilon')
    args[epsilon_index+1] = '0.2'
    args[args.index('--episodes')+1] = '30'
    args[args.index('--timeout')+1] = '3600'
    args += ['--shared-q-episode-checkpoints', '10,30']
    return args


def evaluation_command(run_id, seed, checkpoint, version):
    args = frozen_command(run_id, seed, 8610 if version == 1 else 8612)
    args[args.index('--shared-q-evaluation-checkpoint')+1] = str(checkpoint)
    return args


def validate_training(run_id, seed, version):
    run = ROOT/'Saved/Experiments'/f'Run_{run_id}'
    summary = json.loads((run/'run_summary.json').read_text(encoding='utf-8'))
    manifest = json.loads((run/'manifest.json').read_text(encoding='utf-8'))
    index = json.loads((run/'checkpoint_episodes.json').read_text(encoding='utf-8'))
    if not (summary['Complete'] and summary['ErrorCount']==0 and summary['CompletedEpisodes']==30 and
            summary['GlobalQUpdates']==summary['ExecutedActions'] and
            manifest['scenario_seed']==seed and manifest['shared_q_state_version']==version and
            [s['completed_episodes'] for s in index['snapshots']]==[10,30]):
        raise RuntimeError(f'Run_{run_id}: training contract failed')
    initial = run/'shared_q_policy_v0000.json'
    if not initial.is_file():
        raise RuntimeError(f'Run_{run_id}: missing initial Q')
    for snap in index['snapshots']:
        if digest(run/snap['checkpoint']) != snap['checkpoint_sha256'].upper():
            raise RuntimeError(f'Run_{run_id}: changed checkpoint')
    validate_run(run)
    return summary['ExecutedActions']


def validate_evaluation(run_id, seed, checkpoint, expected_sha):
    run=ROOT/'Saved/Experiments'/f'Run_{run_id}'
    summary=json.loads((run/'run_summary.json').read_text(encoding='utf-8'))
    manifest=json.loads((run/'manifest.json').read_text(encoding='utf-8'))
    episode_files=list(run.rglob('episode_summary.csv'))
    import csv
    with episode_files[0].open(newline='',encoding='utf-8') as file:
        episodes=list(csv.DictReader(file))
    if not (len(episode_files)==1 and len(episodes)==1 and int(episodes[0]['EpisodeSeed'])==seed and
            summary['Complete'] and summary['ErrorCount']==0 and summary['GlobalQUpdates']==0 and
            manifest['shared_q_evaluation_checkpoint_sha256'].upper()==expected_sha and
            digest(checkpoint)==expected_sha):
        raise RuntimeError(f'Run_{run_id}: frozen contract failed')
    validate_run(run)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('status','train','evaluate'))
    parser.add_argument('--dry-run',action='store_true')
    args=parser.parse_args()
    config=json.loads(CONFIG.read_text(encoding='utf-8'))
    if digest(ROOT/'Content/Maps/L_TestMap.umap')!=config['map_sha256'] or \
       digest(ROOT/'Python/DSimBridge/configs/tactical_medium_v2.json')!=config['scenario_sha256']:
        raise RuntimeError('Frozen map/scenario changed')
    if args.mode in ('status','train'):
        for i,run_id in enumerate(TRAIN_IDS):
            seed=config['training']['seed_bases'][i//2]
            version=1+i%2
            run=ROOT/'Saved/Experiments'/f'Run_{run_id}'
            if run.exists():
                print(f'TRAIN COMPLETE Run_{run_id} updates={validate_training(run_id,seed,version)}',flush=True)
            elif args.mode=='train' and not args.dry_run:
                ensure_ue_absent()
                print(f'TRAIN START Run_{run_id} seed={seed} v{version}',flush=True)
                subprocess.run(training_command(run_id,seed,version),cwd=ROOT,check=True)
                print(f'TRAIN COMPLETE Run_{run_id} updates={validate_training(run_id,seed,version)}',flush=True)
            else:
                print(f'TRAIN PENDING Run_{run_id} seed={seed} v{version}',flush=True)
    if args.mode in ('status','evaluate'):
        for i,run_id in enumerate(TRAIN_IDS):
            version=1+i%2
            train=ROOT/'Saved/Experiments'/f'Run_{run_id}'
            for cp_offset,episode in enumerate((10,30)):
                checkpoint=train/f'shared_q_policy_v{episode:04d}.json'
                for seed_index,seed in enumerate(EVAL_SEEDS):
                    eval_id=8910+5*(2*i+cp_offset)+seed_index
                    run=ROOT/'Saved/Experiments'/f'Run_{eval_id}'
                    if not checkpoint.is_file():
                        if args.mode=='evaluate': raise RuntimeError(f'Missing training checkpoint {checkpoint}')
                        print(f'EVAL WAIT Run_{eval_id}',flush=True)
                        continue
                    before=digest(checkpoint)
                    if run.exists():
                        validate_evaluation(eval_id,seed,checkpoint,before)
                        print(f'EVAL COMPLETE Run_{eval_id}',flush=True)
                    elif args.mode=='evaluate' and not args.dry_run:
                        ensure_ue_absent()
                        print(f'EVAL START Run_{eval_id} checkpoint={run_id}/{episode} seed={seed}',flush=True)
                        subprocess.run(evaluation_command(eval_id,seed,checkpoint,version),cwd=ROOT,check=True)
                        validate_evaluation(eval_id,seed,checkpoint,before)
                        print(f'EVAL COMPLETE Run_{eval_id}',flush=True)
                    else:
                        print(f'EVAL PENDING Run_{eval_id}',flush=True)
        for version in (1,2):
            train=ROOT/'Saved/Experiments'/f'Run_{8900+version-1}'
            checkpoint=train/'shared_q_policy_v0000.json'
            for seed_index,seed in enumerate(EVAL_SEEDS):
                eval_id=8970+5*(version-1)+seed_index
                run=ROOT/'Saved/Experiments'/f'Run_{eval_id}'
                if not checkpoint.is_file():
                    if args.mode=='evaluate': raise RuntimeError(f'Missing initial checkpoint {checkpoint}')
                    print(f'EMPTY WAIT Run_{eval_id}',flush=True)
                    continue
                before=digest(checkpoint)
                if run.exists():
                    validate_evaluation(eval_id,seed,checkpoint,before)
                    print(f'EMPTY COMPLETE Run_{eval_id}',flush=True)
                elif args.mode=='evaluate' and not args.dry_run:
                    ensure_ue_absent()
                    print(f'EMPTY START Run_{eval_id} v{version} seed={seed}',flush=True)
                    subprocess.run(evaluation_command(eval_id,seed,checkpoint,version),cwd=ROOT,check=True)
                    validate_evaluation(eval_id,seed,checkpoint,before)
                    print(f'EMPTY COMPLETE Run_{eval_id}',flush=True)
                else:
                    print(f'EMPTY PENDING Run_{eval_id}',flush=True)


if __name__=='__main__':
    main()
