"""Read-only validation of raw training artifacts; write a separate audit JSON."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def finite(value):
    if isinstance(value, float):
        assert math.isfinite(value), value
    elif isinstance(value, dict):
        for item in value.values():
            finite(item)
    elif isinstance(value, list):
        for item in value:
            finite(item)


def validate(run_id, episodes, seed):
    folder = ROOT / 'Saved/Experiments' / f'Run_{run_id:03d}'
    manifest = json.loads((folder / 'manifest.json').read_text())
    summary = json.loads((folder / 'run_summary.json').read_text())
    assert summary['Complete'] and summary['ErrorCount'] == 0, summary
    rows = []
    for path in folder.rglob('episode_summary.csv'):
        rows.extend(csv.DictReader(path.open(encoding='utf-8-sig')))
    assert len(rows) == episodes == summary['CompletedEpisodes']
    assert len({(r['RunId'], r['PairIndex'], r['EpisodeId']) for r in rows}) == episodes
    assert all(r['PairIndex'] == '0' and r['SaveSucceeded'] == '1' and r['ErrorCount'] == '0' for r in rows)
    expected_names = ('TabularRL_2D', 'TD_Q_Learning_2D', 'SARSA_2D', 'Double_Q_Learning_2D')
    source = manifest['algorithm_source']
    assert all(r['AlgorithmName'] == expected_names[source] for r in rows)
    frozen = ROOT/'Python/DSimBridge/configs/thesis_final_v2.json'
    config = json.loads(frozen.read_text())
    assert manifest['config_sha256'] == hashlib.sha256(frozen.read_bytes()).hexdigest()
    assert manifest['sha256']['Content\\Maps\\L_TestMap.umap'] == config['map_sha256']
    assert manifest['reward_schema_version'] == 2 and manifest['stable_cover']
    assert manifest['time_scale'] == 1 and manifest['exact_episode_limit']
    assert [int(r['EpisodeSeed']) for r in rows] == [seed + i * 7919 for i in range(episodes)]
    assert sum(int(r['ExecutedActions']) for r in rows) == summary['ExecutedActions']
    for r in rows:
        for key in ('TotalReward', 'EpisodeDuration', 'EpisodeWallSeconds', 'ActionsPerSecond'):
            assert math.isfinite(float(r[key]))
    for path in folder.rglob('*.json'):
        finite(json.loads(path.read_text(encoding='utf-8-sig')))
    tables = [json.loads(Path(r['OutputTrainingFile']).read_text()) for r in rows]
    for table in tables:
        assert table['numSections'] == 100 and table['numLanes'] == 25 and table['laneHalfWidth'] == 8000
    def values(obj):
        if isinstance(obj, dict):
            if 'qValue' in obj:
                yield obj['qValue']
            for v in obj.values():
                yield from values(v)
        elif isinstance(obj, list):
            for v in obj:
                yield from values(v)
    assert any(v != 0 for v in values(tables[-1])), 'No Q update'
    log = (ROOT / 'Saved/Logs' / f'DSim_Cpp_{run_id:03d}.log').read_text(errors='replace')
    line = next(line for line in log.splitlines() if '[EffectiveTrainingConfig]' in line)
    assert 'timeout=65.000 initial_table= parameters=' in line
    effective = json.loads(line.split('parameters=', 1)[1])
    for key, expected in {'learningRate': .3, 'discountFactor': .95, 'epsilonStart': .2,
                          'epsilonMin': .05, 'epsilonDecay': .99}.items():
        assert math.isclose(effective[key], expected, abs_tol=1e-6)
    assert effective.get('numSections', effective.get('horizontalSections')) == 100
    assert effective.get('numLanes', effective.get('verticalLanes')) == 25
    assert effective['laneHalfWidth'] == 8000
    for key, expected in {'goalReachedTerminalReward': 1, 'botKilledTerminalReward': -1,
                          'droneCrashedTerminalReward': .4, 'timeoutTerminalReward': -.2}.items():
        assert math.isclose(effective[key], expected, abs_tol=1e-6)
    # TD/SARSA/DoubleQ get representation from the pair RuntimeContext.
    assert all(r['StateMode'] == 'EDSimStateRepresentationMode::TwoD' for r in rows)
    if 'stateRepresentationMode' in effective:
        assert effective['stateRepresentationMode'] == 'TwoD'
    assert manifest['seeded_training_rng'] and manifest['parallel_seed_interleave']
    telemetry = list(folder.rglob('telemetry_ep_*.csv'))
    assert len(telemetry) == episodes
    displacement = []
    for path in telemetry:
        samples = list(csv.DictReader(path.open(encoding='utf-8-sig')))
        assert samples, path
        first = samples[0]
        displacement.append(max(math.sqrt(sum((float(s[k])-float(first[k]))**2
            for k in ('drone_x', 'drone_y', 'drone_z'))) for s in samples))
    assert max(displacement) > 10, 'Drone never moved'
    result = {'run_id': run_id, 'pass': True, 'episodes': episodes,
              'max_drone_displacement_cm_per_episode': displacement,
              'effective_config': effective, 'episode_seeds': [int(r['EpisodeSeed']) for r in rows],
              'summary': summary, 'final_table_sha256': hashlib.sha256(Path(rows[-1]['OutputTrainingFile']).read_bytes()).hexdigest()}
    (folder / 'training_validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--run-id', type=int, required=True)
    p.add_argument('--episodes', type=int, required=True)
    p.add_argument('--seed', type=int, required=True)
    a = p.parse_args()
    print(json.dumps(validate(a.run_id, a.episodes, a.seed), indent=2))
