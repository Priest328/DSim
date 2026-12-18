"""Read-only PPO contract/reward audit. Writes only a new diagnostic artifact."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import numpy as np


def audit_trace(events):
    actions=Counter();covers=Counter();rewards=Counter();terminal=Counter()
    unavailable=0;steps=0;excluded=0;last=None;reset_observations=[];errors=[]
    for event in events:
        obs=np.asarray(event.get('observation',[]),dtype=np.float32)
        if obs.shape!=(13,) or not np.isfinite(obs).all():
            errors.append('Invalid v2 observation');continue
        info=event.get('info',{});episode=info.get('episode_id',event.get('episode'))
        if event['event']=='reset':
            last=obs;reset_observations.append(obs.tolist());continue
        if event['event']!='step':continue
        action=event['action'];reward=event['reward']
        if action not in (0,1,2) or not np.isfinite(reward):errors.append('Invalid action/reward');continue
        rewards[episode]+=reward
        if info.get('action_executed') is False:excluded+=1
        else:
            steps+=1;actions[action]+=1
            if action==1 and last is not None and last[10]==0:unavailable+=1
        if info.get('cover_reached'):covers[episode]+=1
        if event.get('terminated') or event.get('truncated'):
            terminal[info.get('finish_reason','unspecified')]+=1
        last=obs
    return dict(valid_executed_steps=steps,unexecuted_messages=excluded,action_counts=dict(actions),
        cover_selected_while_unavailable=unavailable,cover_events=sum(covers.values()),
        repeated_cover_events=sum(max(0,n-1) for n in covers.values()),terminal_counts=dict(terminal),
        episode_rewards=dict(rewards),mean_reward_without_cover_bonus=float(np.mean([v-.1*covers[k] for k,v in rewards.items()])) if rewards else None,
        reset_observations=reset_observations,errors=errors)


def main():
    p=argparse.ArgumentParser();p.add_argument('--training-run',type=int,default=2100);p.add_argument('--evaluation-run',type=int,default=2101)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('Output exists; preserve the previous audit')
    root=Path(__file__).resolve().parents[2];results={}
    for role,run in [('training',a.training_run),('evaluation',a.evaluation_run)]:
        folder=root/'Saved/Experiments'/f'Run_{run}'
        with (folder/'python_trace.jsonl').open() as f:result=audit_trace(json.loads(line) for line in f)
        rows=[r for path in folder.glob('Arena_*/episode_summary.csv') for r in csv.DictReader(path.open(encoding='utf-8-sig'))]
        differences=[abs(float(r['TotalReward'])-result['episode_rewards'].get(int(r['EpisodeId']),0)) for r in rows]
        result.update(run_id=run,completed_episode_rows=len(rows),max_ue_python_reward_difference=max(differences,default=None),
                      source=str(folder),manifest=json.loads((folder/'manifest.json').read_text()))
        results[role]=result
    from stable_baselines3 import PPO
    import torch
    model_path=root/'Saved/Experiments'/f'Run_{a.training_run}'/'ppo_model.zip'
    model=PPO.load(model_path,device='cpu')
    with torch.no_grad():
        obs=torch.as_tensor(results['evaluation']['reset_observations'],dtype=torch.float32)
        probs=model.policy.get_distribution(obs).distribution.probs.cpu().numpy()
    results['checkpoint']=dict(sha256=hashlib.sha256(model_path.read_bytes()).hexdigest(),num_timesteps=model.num_timesteps,
        mean_reset_action_probabilities=probs.mean(axis=0).tolist(),reset_argmax_counts=dict(Counter(map(int,probs.argmax(axis=1)))),
        normalization='UE feature scaling; no VecNormalize in this runner',action_mapping={'0':'TowardGoal (UE 1)','1':'TowardCover (UE 2)','2':'RandomMove (UE 3)'})
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x',encoding='utf-8') as f:json.dump(results,f,indent=2)
    print(json.dumps({k:{n:v[n] for n in ('valid_executed_steps','cover_events','repeated_cover_events','max_ue_python_reward_difference')} for k,v in results.items() if k!='checkpoint'},indent=2))
    print(json.dumps(results['checkpoint'],indent=2))


if __name__=='__main__':main()
