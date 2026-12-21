"""Independent read-only audit of a natural-episode PPO training run."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from ppo_natural_episodes import optimizer_steps, sha
from stable_baselines3 import PPO


def validate(run: Path):
    summary=json.loads((run/'training_summary.json').read_text(encoding='utf-8'))
    ue_summary_path=run/'run_summary.json'
    if ue_summary_path.exists():
        ue_summary=json.loads(ue_summary_path.read_text(encoding='utf-8'))
        if (not ue_summary['Complete'] or ue_summary['ErrorCount'] != 0 or
            ue_summary['CompletedEpisodes'] != summary['completed_natural_episodes'] or
            ue_summary['ExecutedActions'] != summary['accepted_transitions']):
            raise ValueError('UE summary disagrees with PPO natural budget')
    checkpoints=json.loads((run/'checkpoint_episodes.json').read_text(encoding='utf-8'))
    with (run/'python_trace.jsonl').open(encoding='utf-8') as file:
        steps=[json.loads(line) for line in file if '"event": "step"' in line]
    accepted=[s for s in steps if s['info'].get('action_executed') is not False]
    terminal=[s for s in steps if s['terminated'] or s['truncated']]
    with next(run.rglob('episode_summary.csv')).open(newline='',encoding='utf-8') as file:
        episodes=list(csv.DictReader(file))
    if len(accepted)!=summary['accepted_transitions'] or len(terminal)!=summary['completed_natural_episodes'] or len(episodes)!=len(terminal):
        raise ValueError('Executed transition or natural episode count mismatch')
    ids=[(e['RunId'],e['PairIndex'],e['EpisodeId']) for e in episodes]
    if len(set(ids))!=len(ids): raise ValueError('Duplicate episode identity')
    for index,(event,row) in enumerate(zip(terminal,episodes),1):
        if int(row['EpisodeId'])!=index or int(row['ExecutedActions'])!=event['info']['episode_length']:
            raise ValueError('Episode ID/action count mismatch')
        if row['FinishReason'].split('::')[-1]!=event['info']['finish_reason']:
            raise ValueError('Terminal classification mismatch')
        if abs(float(row['TotalReward'])-float(event['info']['total_reward']))>0.00011:
            raise ValueError('Episode reward mismatch')
        traced_reward=sum(float(step['reward']) for step in steps
                          if step['info']['episode_id']==index)
        if abs(traced_reward-float(event['info']['total_reward']))>0.00011:
            raise ValueError('Missing or duplicated transition reward')
        episode_actions=[step['action'] for step in accepted if step['info']['episode_id']==index]
        if (len(episode_actions)!=int(row['ExecutedActions']) or
            episode_actions.count(0)!=int(row['TowardGoalCount']) or
            episode_actions.count(1)!=int(row['TowardCoverCount']) or
            episode_actions.count(2)!=int(row['RandomMoveCount'])):
            raise ValueError('Executed action mapping/counters disagree with Unreal')
    records=checkpoints['checkpoint_records']
    if [r['episode'] for r in records][0]!=0 or [r['episode'] for r in records][-1]!=len(episodes):
        raise ValueError('Incomplete checkpoint series')
    for record in records:
        path=run/record['checkpoint']
        if sha(path)!=record['sha256']: raise ValueError('Checkpoint hash mismatch')
        model=PPO.load(path,device='cpu')
        if model.num_timesteps!=record['accepted_transitions'] or (
            'optimizer_steps' in record and optimizer_steps(model)!=record['optimizer_steps']):
            raise ValueError('Checkpoint model/optimizer counter mismatch')
    return dict(pass_contract=True,run_id=int(episodes[0]['RunId']),episodes=len(episodes),
        accepted_transitions=len(accepted),terminal_reasons=dict(Counter(
            e['info']['finish_reason'] for e in terminal)),checkpoint_hashes=[r['sha256'] for r in records])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);print(json.dumps(validate(p.parse_args().run),indent=2))
