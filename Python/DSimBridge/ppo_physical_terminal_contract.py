"""Independent source-attribution audit for opt-in physical UE→Gym→PPO probes."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from ppo_natural_contract import validate as validate_ppo


def audit(run: Path, mode: str) -> dict:
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    run_id = manifest['run_id']
    if f'-DSimPPOPhysicalTerminalProbe={mode}' not in manifest['command']:
        raise ValueError('Physical probe mode absent from UE command')
    ppo = validate_ppo(run)
    log = (run.parents[1] / 'Logs' / f'DSim_PPO_{run_id:03d}.log').read_text(encoding='utf-8', errors='replace')
    episode = (run / 'Arena_00_Benchmark_00' / 'episode_summary.csv').read_text(encoding='utf-8').splitlines()[1].split(',')
    expected_reason = 'DroneCrashed' if mode == 'Crash' else 'BotKilledByDrone'
    if not episode[6].endswith(expected_reason):
        raise ValueError('First UE episode has wrong natural terminal')
    source = f'[DroneTerminalSource] arena=0 reason={expected_reason} source=' + (
        'EnvironmentCollision' if mode == 'Crash' else 'PassiveBotOverlap')
    if log.count(source) != 1:
        raise ValueError('Missing or duplicated source-attributed terminal')
    notify = f'[DroneTerminalNotify] reason={expected_reason} pair=0 episode=1 running=1'
    if log.count(notify) != 1:
        raise ValueError('Missing or duplicated terminal notification')
    agent = re.findall(r'\[BotAgent\] Episode run=' + str(run_id) +
                       r' pair=0 id=1 reason=\S+ actions=(\d+)/(\d+) '
                       r'transitionReward=([-\d.]+) unassignedReward=([-\d.]+) totalReward=([-\d.]+)', log)
    if len(agent) != 1 or agent[0][0] != agent[0][1] or float(agent[0][3]) != 0:
        raise ValueError('PPO action/reward accounting failed')
    if mode == 'Crash':
        if not re.search(r'\[DronePhysicalHit\].*blocking=1.*actor=Actor_0|'
                         r'\[DronePhysicalHit\].*actor=Actor_0.*blocking=1', log):
            # Actual hit log places actor before blocking in current UE output.
            raise ValueError('No genuine blocking environment hit')
        probe = re.search(r'\[PPOPhysicalProbe\] mode=Crash .*bot_distance=([\d.]+).*blocking=1.*terminal=1', log)
        if not probe or float(probe.group(1)) < 1000:
            raise ValueError('Crash did not keep bot outside damage area')
    else:
        if not re.search(r'\[PPOPhysicalProbe\] mode=Passive phase=approach_start .*attack_active=0', log):
            raise ValueError('Post-dive passive approach not proven')
        if not re.search(r'\[PPOPhysicalProbe\] mode=Passive phase=step .*saw_dive=1 attack_active=0.*terminal=1', log):
            raise ValueError('No genuine post-dive terminal contact')
        if not re.search(r'\[DroneDamageSource\] arena=0 source=PassiveBotOverlap .*attack_active=0', log):
            raise ValueError('Passive damage source missing')
    return {'pass_contract': True, 'run_id': run_id, 'mode': mode,
            'first_episode_reason': expected_reason, 'first_episode_actions': int(agent[0][0]),
            'ppo_episodes': ppo['episodes'], 'ppo_accepted_transitions': ppo['accepted_transitions']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('run', type=Path)
    parser.add_argument('mode', choices=('Crash', 'Passive'))
    args = parser.parse_args()
    print(json.dumps(audit(args.run, args.mode), indent=2))
