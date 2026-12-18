"""Equal-total-budget benchmark. Missing arena validation is a hard gate, not a result."""
import argparse
import csv
import json
import math
import statistics
import subprocess
import sys
from pathlib import Path
from final_experiment_control import ROOT, OUTPUT, atomic_json, digest, exclusive_experiment

from benchmark_contract import episode_budgets, episode_seeds, validate_time_scale, workload_comparison

CONFIG = ROOT / 'Python/DSimBridge/configs/parallel_benchmark_v1.json'


def validate_gate(requested_cases=None):
    evidence = json.loads((OUTPUT/'parallel_runtime_gate.json').read_text())
    assert evidence['passed'] and evidence['validated_arena_counts']
    if requested_cases:
        validated={tuple(c) for c in evidence.get('validated_cases',[(n,1,'learning') for n in (1,2,4)])}
        assert all((i['arenas'],i['time_scale'],i['policy']) in validated for i in requested_cases), 'Unvalidated arena/time-scale/policy combination'
    assert evidence['map_sha256'] == digest(ROOT/'Content/Maps/L_TestMap.umap')
    assert evidence['config_sha256'] == digest(CONFIG)
    # Documentation/commit-only descendants can reuse evidence only when ALL
    # runtime and binary hashes below remain identical. Never rewrite old evidence.
    assert subprocess.run(['git', 'merge-base', '--is-ancestor', evidence['git_sha'], 'HEAD'],
                          cwd=ROOT, capture_output=True).returncode == 0, 'Unrelated validation baseline'
    assert evidence['runtime_sha256'], 'Missing runtime fingerprint'
    for path, sha in evidence['runtime_sha256'].items():
        assert digest(ROOT/path) == sha, f'Runtime changed since validation: {path}'
    for path, sha in evidence['evidence_sha256'].items():
        assert digest(ROOT/path) == sha, f'Validation artifact changed: {path}'
    for run in evidence['probe_runs']:
        proof = OUTPUT/f'parallel_runtime_probe_{run}.json'
        assert digest(proof) == evidence['proof_sha256'][str(run)]
        assert json.loads(proof.read_text())['basic_runtime_probe_passed']
    return evidence


def job_key(item):
    base=f"{item['repeat']}:{item['arenas']}"
    return base if item.get('time_scale',1)==1 and item.get('policy','learning')=='learning' else f"{base}:{item['time_scale']}:{item['policy']}"


def resolve_items(items):
    """Preserve completed units; an interrupted unit restarts fresh under a NEW RunId."""
    ledger_path = OUTPUT/'parallel_benchmark_attempts.json'
    ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {}
    resolved = []
    for item in items:
        key = job_key(item)
        resolved.append(dict(item, run_id=ledger.get(key, {}).get('run_id', item['run_id'])))
    return resolved, ledger


def retry_item(item, ledger):
    key = job_key(item)
    existing = [int(p.name[4:]) for p in (ROOT/'Saved/Experiments').glob('Run_*') if p.name[4:].isdigit()]
    run_id = max([4000, *existing, *(v['run_id'] for v in ledger.values())]) + 1
    previous = ledger.get(key, {})
    ledger[key] = dict(run_id=run_id, preserved_attempts=previous.get('preserved_attempts', []) + [item['run_id']],
                       reason='Incomplete/invalid unit retained; restart from empty Q tables, not checkpoint resume')
    atomic_json(OUTPUT/'parallel_benchmark_attempts.json', ledger)
    item['run_id'] = run_id


def plan(config, repeats):
    if repeats < 1 or repeats > len(config['seed_bases']):
        raise ValueError('Not enough independent seed bases')
    counts=config.get('arena_counts',[1,2,4]);scales=config.get('time_scales',[config.get('time_scale',1)])
    if len(set(counts))!=len(counts) or len(set(scales))!=len(scales):
        raise ValueError('Duplicate arena counts/time scales')
    result=[]
    for r in range(repeats):
        for scale in scales:
            for n in counts:
                total=config.get('total_completed_episodes_per_run',100)
                budgets=episode_budgets(total,n);episode_seeds(config['seed_bases'][r],budgets)
                result.append(dict(repeat=r+1,arenas=n,episodes_per_arena=max(budgets),episode_budgets=budgets,
                    total_episodes=total,seed=config['seed_bases'][r],run_id=config['first_run_id']+len(result),
                    time_scale=validate_time_scale(scale),policy=config.get('policy','learning'),
                    scene_constraint=None if n<=config.get('scene_configured_pairs',4) else 'Insufficient configured physical pairs; no automatic cloning'))
    return result


def command(item):
    pairs=','.join(map(str, range(item['arenas'])))
    # No --only-pair: it would disable all extra arenas.
    result = [sys.executable, str(Path(__file__).with_name('cpp_smoke.py')),
        '--run-id',str(item['run_id']), '--pair-limit',str(item['arenas']),
        '--benchmark-arenas',str(item['arenas']),
        '--episodes',str(item['episodes_per_arena']), '--total-episodes',str(item['total_episodes']), '--all-pairs-rl', '--time-scale',str(item['time_scale']),
        '--timeout','10800', '--scenario-seed',str(item['seed']), '--difficulty','Medium',
        '--difficulty-pairs',pairs, '--reward-version','2', '--stable-cover',
        '--seeded-training-rng', '--parallel-seed-interleave', '--exact-episode-limit',
        '--memory-audit', '--memory-headroom-gb','4', '--process-commit-limit-gb','10',
        '--config-sha256',digest(CONFIG)]
    if item['policy']=='learning':result.append('--save-training')
    else:result.extend(['--scripted-policy',item['policy']])
    if item['time_scale']!=1:result.append('--diagnostic-time-scale')
    return result


def load_result(item):
    folder=ROOT/'Saved/Experiments'/f"Run_{item['run_id']}"
    summary=json.loads((folder/'run_summary.json').read_text())
    manifest=json.loads((folder/'manifest.json').read_text())
    paths=sorted(folder.glob('Arena_*/episode_summary.csv'))
    assert len(paths)==item['arenas'], 'Requested arenas were disabled or missing'
    rows=[]
    for path in paths:
        part=list(csv.DictReader(path.open(encoding='utf-8-sig')))
        assert part and len(part)==item['episode_budgets'][int(part[0]['PairIndex'])]
        assert len(list(path.parent.glob('telemetry_ep_*.csv')))==len(part)
        rows+=part
    assert summary['Complete'] and summary['ErrorCount']==0
    assert summary['ActiveArenaCount']==item['arenas']
    assert len(rows)==summary['CompletedEpisodes']==item['total_episodes']
    assert len({(r['PairIndex'],r['EpisodeId']) for r in rows})==item['total_episodes']
    if item['policy']=='learning':assert len({r['OutputTrainingFile'] for r in rows})==item['total_episodes']
    assert len({r['AlgorithmName'] for r in rows})==1
    assert all(r['SaveSucceeded']=='1' and r['ErrorCount']=='0' for r in rows)
    assert all(r['FinishReason'].split('::')[-1] in ('GoalReached','BotKilledByDrone','DroneCrashed','Timeout') for r in rows)
    assert sorted(int(r['EpisodeSeed']) for r in rows)==[item['seed']+i*7919 for i in range(item['total_episodes'])]
    assert manifest['config_sha256']==digest(CONFIG) and manifest['time_scale']==item['time_scale']
    # Reports validate stored results, not today's source or rebuilt DLL. Execution
    # still requires validate_gate() against the current runtime before launching UE.
    assert manifest.get('git_sha') and manifest.get('sha256'), 'Missing runtime provenance'
    assert manifest.get('benchmark_arenas') == item['arenas']
    audit=json.loads((folder/'benchmark_arena_audit.json').read_text())
    assert len(audit['pairs']) == item['arenas']
    assert all(p['geometry_matches_pair0_2cm'] and p['goal_path'] and p['cover_path'] for p in audit['pairs'])
    actions=sum(int(r['ExecutedActions']) for r in rows)
    assert actions==summary['ExecutedActions']
    mem=list(csv.DictReader((folder/'memory_samples.csv').open()))
    durations=[float(r['EpisodeDuration']) for r in rows]
    wall=summary['WallSeconds']
    # A power loss after UE wrote Complete=true may precede the Python sidecar.
    # Preserve the completed unit; do not invent its startup/shutdown measurement.
    metrics_path=folder/'run_metrics.json'
    metrics=json.loads(metrics_path.read_text()) if metrics_path.exists() else {}
    record=dict(RunId=item['run_id'],Repeat=item['repeat'],GitSHA=manifest['git_sha'],
        MapSHA256=next(v for k,v in manifest['sha256'].items() if k.endswith('L_TestMap.umap')),
        ConfigSHA256=manifest['config_sha256'],Algorithm=rows[0]['AlgorithmName'],Seed=item['seed'],
        ArenaCount=item['arenas'],TimeScale=item['time_scale'],PolicyMode=item['policy'],TotalCompletedEpisodes=item['total_episodes'],WallClockSeconds=wall,
        SimulatedSeconds=sum(durations),TotalExecutedActions=actions,EpisodesPerSecond=item['total_episodes']/wall,
        ActionsPerSecond=actions/wall,MeanEpisodeDuration=statistics.mean(durations),
        CpuMean=summary['AverageCpuPercent'],CpuPeak=summary['PeakCpuPercent'],
        PeakWorkingSetMiB=max(float(r['WorkingSetMB']) for r in mem),
        PeakPrivateCommitMiB=max(float(r['PrivateCommitMB']) for r in mem),ExitStatus='COMPLETED',
        StartupAndShutdownSeconds=metrics['wall_seconds']-wall if 'wall_seconds' in metrics else None)
    assert all(math.isfinite(v) for v in record.values() if isinstance(v,float))
    return record


def report(items):
    OUTPUT.mkdir(parents=True,exist_ok=True)
    records=[]; missing=[]
    for item in items:
        try: records.append(load_result(item))
        except (OSError,ValueError,KeyError,AssertionError) as error:
            missing.append(dict(**item,status='MISSING_OR_INVALID',reason=str(error)))
    for row in records:
        baseline=next((v for v in records if v['Repeat']==row['Repeat'] and v['ArenaCount']==1 and v['TimeScale']==row['TimeScale'] and v['PolicyMode']==row['PolicyMode']),None)
        row.update(Speedup='',EfficiencyPercent='',ActionThroughputRatio='',SimulatedThroughputRatio='')
        if baseline:
            try:row.update(workload_comparison(baseline,row))
            except ValueError:pass
    with (OUTPUT/'THESIS_PARALLEL_BENCHMARK.csv').open('w',newline='',encoding='utf-8') as file:
        fields=list(records[0]) if records else ['RunId','ArenaCount','TotalCompletedEpisodes','ExitStatus']
        writer=csv.DictWriter(file,fieldnames=fields);writer.writeheader();writer.writerows(records)
    atomic_json(OUTPUT/'parallel_benchmark_status.json',dict(completed=records,missing=missing))
    lines=['# Parallel benchmark',f'Validated completed runs: {len(records)}/{len(items)}.',
        'PolicyMode identifies learning versus fixed/scripted policies. Equal episode budgets do not imply equal actions or simulated seconds.',
        'Speedup uses the common run wall-clock interval, never the sum of parallel episode durations.',
        'Comparisons are grouped by policy and time scale. Action and simulated-time throughput ratios normalize measured workload; they do not prove causal hardware scaling.',
        'CPU% is normalized by logical cores. RAM/commit describe the whole UE process. GPU measurements are unavailable with -nullrhi.',
        'Only measured complete runs appear in plots; missing configurations are not zeros.']
    for n,scale,policy in sorted({(r['ArenaCount'],r['TimeScale'],r['PolicyMode']) for r in records}):
        group=[r for r in records if (r['ArenaCount'],r['TimeScale'],r['PolicyMode'])==(n,scale,policy)]
        values=[r['WallClockSeconds'] for r in group]
        lines.append(f'{n} arenas, x{scale}, {policy}: n={len(group)}, wall mean={statistics.mean(values):.3f}, min={min(values):.3f}, max={max(values):.3f}, sd={statistics.stdev(values) if len(values)>1 else "N/A"}.')
    (OUTPUT/'THESIS_PARALLEL_BENCHMARK_SUMMARY.md').write_text('\n\n'.join(lines),encoding='utf-8')
    if records:
        import matplotlib.pyplot as plt
        for name,key in [('SPEEDUP','Speedup'),('EFFICIENCY','EfficiencyPercent'),('THROUGHPUT','ActionsPerSecond'),('MEMORY','PeakPrivateCommitMiB')]:
            usable=[r for r in records if r[key]!='']
            if not usable:continue
            fig,ax=plt.subplots()
            for repeat,scale,policy in sorted({(r['Repeat'],r['TimeScale'],r['PolicyMode']) for r in usable}):
                group=sorted((r for r in usable if (r['Repeat'],r['TimeScale'],r['PolicyMode'])==(repeat,scale,policy)),key=lambda r:r['ArenaCount'])
                ax.plot([r['ArenaCount'] for r in group],[r[key] for r in group],'o-',label=f'Repeat {repeat}, x{scale}, {policy}')
            ax.set(xlabel='Active arenas',ylabel=key);ax.legend();fig.tight_layout()
            fig.savefig(OUTPUT/f'THESIS_PARALLEL_{name}.png');plt.close(fig)
    return dict(valid=len(records),planned=len(items),missing=missing)


def main():
    global CONFIG, OUTPUT
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['status','execute','report'])
    parser.add_argument('--dry-run',action='store_true');parser.add_argument('--repeats',type=int,choices=[1,2,3],default=3)
    parser.add_argument('--config',type=Path,default=CONFIG)
    args=parser.parse_args();CONFIG=args.config.resolve()
    if CONFIG.name!='parallel_benchmark_v1.json':OUTPUT=OUTPUT/CONFIG.stem
    config=json.loads(CONFIG.read_text());items,ledger=resolve_items(plan(config,args.repeats))
    if args.dry_run:
        ready=False
        try:validate_gate(items);ready=True
        except (OSError,ValueError,KeyError,AssertionError):pass
        print(json.dumps(dict(ready=ready,validation_required=not ready,config=config,runs=[dict(**i,command=command(i)) for i in items]),indent=2));return
    if args.mode in ('report','status'):
        print(json.dumps(report(items),indent=2));return
    with exclusive_experiment():
        # Must be produced by an actual runtime arena/config audit, not guessed from CLI.
        validate_gate(items)
        for item in items:
            folder=ROOT/'Saved/Experiments'/f"Run_{item['run_id']}"
            if folder.exists():
                try:
                    load_result(item)
                    print(f"Preserving completed Run_{item['run_id']}", flush=True)
                    continue
                except (OSError,ValueError,KeyError,AssertionError):
                    retry_item(item,ledger)
                    print(f"Restarting incomplete unit as fresh Run_{item['run_id']}", flush=True)
            print(f"Starting Run_{item['run_id']}: {item['arenas']} arenas", flush=True)
            with (ROOT/'Saved/Logs'/f"ParallelFinal_{item['run_id']}.log").open('x') as log:
                subprocess.run(command(item),cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,check=True)
            load_result(item);report(items)
        print(json.dumps(report(items),indent=2))


if __name__=='__main__':main()
