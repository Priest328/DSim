"""Sequential, fail-closed local supervisor for the frozen paced thesis batch.

No incomplete RunId is reused. Model snapshots support frozen inference, not exact
process resume. A stop request terminates the current process tree and marks it
incomplete; completed runs remain independently usable.
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

from cpp_smoke import ROOT
from hybrid_medium_30_pilot import command as hybrid_command
from hybrid_medium_30_pilot import evaluation_command as hybrid_evaluation_command
from shared_q_contract import validate_run
from tactical_30_pilot import evaluation_command as q_evaluation_command, training_command

CONFIG = ROOT / 'Python/DSimBridge/configs/thesis_overnight_training_v1.json'
RESUME_CONFIG = ROOT / 'Python/DSimBridge/configs/thesis_overnight_resume_v1.json'
SAVED = ROOT / 'Saved/ThesisOvernight'
STATUS = SAVED / 'batch_status.json'
STOP = SAVED / 'stop.request'
LOCK = SAVED / 'controller.lock'
EXPERIMENTS = ROOT / 'Saved/Experiments'


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def protocol() -> dict:
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    if digest(ROOT / 'Content/Maps/L_TestMap.umap') != config['map_sha256'].upper():
        raise RuntimeError('Frozen map hash changed')
    for key, name in (('single_arena_scenario_sha256', 'tactical_medium_v2.json'),
                      ('hybrid_scenario_sha256', 'tactical_medium_hybrid_v1.json')):
        if digest(ROOT / 'Python/DSimBridge/configs' / name) != config[key].upper():
            raise RuntimeError(f'Frozen scenario hash changed: {name}')
    return config


def resume_protocol() -> dict:
    settings = json.loads(RESUME_CONFIG.read_text(encoding='utf-8'))
    if digest(CONFIG) != settings['original_protocol_sha256'].upper():
        raise RuntimeError('Original overnight protocol hash changed')
    if settings['original_training_source_sha'] != 'f1dc3bd1045f879749b8c40b71ba2679d048b8f1':
        raise RuntimeError('Unexpected original training source revision')
    changed = subprocess.check_output(['git', 'diff', '--name-only',
        settings['original_training_source_sha'], 'HEAD'], cwd=ROOT, text=True).splitlines()
    allowed = {'Python/DSimBridge/thesis_overnight_controller.py',
               'Python/DSimBridge/test_thesis_overnight_controller.py',
               'Python/DSimBridge/configs/thesis_overnight_resume_v1.json',
               'docs/thesis_overnight_training_results.md'}
    if set(changed) - allowed:
        raise RuntimeError(f'Simulator/source changed since original training: {set(changed)-allowed}')
    if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip():
        raise RuntimeError('Resume requires a clean working tree')
    cutoff = datetime.fromisoformat(settings['new_run_cutoff_local'])
    if cutoff.tzinfo is None or cutoff <= datetime.now(cutoff.tzinfo):
        raise RuntimeError('Resume cutoff is absent or elapsed')
    if settings['held_out_episode_seeds'] != [19900, 29900]:
        raise RuntimeError('Final holdout seed restriction changed')
    return settings


def resources(config: dict) -> dict:
    memory = psutil.virtual_memory()
    class MemoryStatus(ctypes.Structure):
        _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                    ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                    ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                    ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                    ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
    status = MemoryStatus()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError('GlobalMemoryStatusEx failed')
    free_commit = status.ullAvailPageFile
    disk = psutil.disk_usage(str(ROOT.anchor))
    measured = {'available_ram_gb': round(memory.available / 2**30, 3),
                'available_commit_gb': round(free_commit / 2**30, 3),
                'free_disk_gb': round(disk.free / 2**30, 3)}
    if (measured['available_ram_gb'] < config['memory_min_available_gb'] or
            measured['available_commit_gb'] < config['commit_min_available_gb'] or
            measured['free_disk_gb'] < config['disk_min_free_gb']):
        raise RuntimeError(f'Insufficient resources: {measured}')
    return measured


def assert_idle() -> None:
    for process in psutil.process_iter(['name']):
        if (process.info['name'] or '').lower() in {'unrealeditor.exe', 'unrealeditor-cmd.exe'}:
            raise RuntimeError(f'UE already active: {process.pid}')


def job_command(job: dict, config: dict) -> list[str]:
    kind, run_id, seed = job['kind'], job['run_id'], job['training_seed']
    if kind == 'ppo_single':
        return [sys.executable, str(ROOT/'Python/DSimBridge/ppo_natural_episodes.py'),
                'train', '--run-id', str(run_id), '--seed', str(seed), '--episodes', '300',
                '--checkpoints', *map(str, config['q_checkpoint_minimum_completed_episodes'][1:]),
                '--active-timer-clock']
    if kind.startswith('hybrid_'):
        version = 1 if 'v1' in kind else 2
        cmd = hybrid_command({'run_id': run_id, 'seed': seed, 'version': version,
                              'arenas': 4, 'budgets': config['four_arena_episode_budgets']})
        cmd.remove('--tactical-hybrid-v1-30-pilot')
        cmd += ['--thesis-overnight-300']
        cmd[cmd.index('--episodes')+1] = '75'
        cmd[cmd.index('--total-episodes')+1] = '300'
        cmd[cmd.index('--timeout')+1] = '30000'
        cmd[cmd.index('--shared-q-episode-checkpoints')+1] = ','.join(map(str,config['four_arena_checkpoint_policy_versions'][1:]))
        return cmd
    version = 1 if 'v1' in kind else 2
    cmd = training_command(run_id, seed, version)
    cmd += ['--thesis-overnight-300']
    cmd[cmd.index('--episodes')+1] = str(job.get('natural_episodes', 300))
    cmd[cmd.index('--timeout')+1] = '30000'
    checkpoints = (job['natural_episodes'],) if job.get('natural_episodes') == 2 else config['q_checkpoint_minimum_completed_episodes'][1:]
    cmd[cmd.index('--shared-q-episode-checkpoints')+1] = ','.join(map(str, checkpoints))
    return cmd


def validate(job: dict, config: dict) -> dict:
    run = EXPERIMENTS / f"Run_{job['run_id']}"
    expected = job.get('natural_episodes', 300)
    if job['kind'] == 'ppo_single':
        from ppo_natural_contract import validate as validate_ppo
        result = validate_ppo(run)
        if result['episodes'] != expected:
            raise RuntimeError('PPO natural episode budget mismatch')
        summary = json.loads((run/'training_summary.json').read_text(encoding='utf-8'))
        return {'episodes': expected, 'actions': summary['accepted_transitions'],
                'updates': summary['optimizer_steps'], 'contract': result}
    result = validate_run(run)
    summary = json.loads((run/'run_summary.json').read_text(encoding='utf-8'))
    manifest = json.loads((run/'manifest.json').read_text(encoding='utf-8'))
    rows = []
    for path in run.rglob('episode_summary.csv'):
        with path.open(newline='', encoding='utf-8') as stream:
            rows.extend(csv.DictReader(stream))
    if (result['episodes'] != expected or summary['GlobalQUpdates'] != result['actions'] or
            manifest['scenario_seed'] != job['training_seed'] or
            manifest['shared_q_state_version'] != (1 if 'v1' in job['kind'] else 2) or
            any(row['FinishReason'].split('::')[-1] not in
                ('GoalReached', 'BotKilledByDrone', 'DroneCrashed', 'Timeout') for row in rows)):
        raise RuntimeError('Q training budget, seed, update or natural terminal mismatch')
    if job['kind'].startswith('hybrid_'):
        counts = [sum(int(row['PairIndex']) == pair for row in rows) for pair in range(4)]
        if counts != config['four_arena_episode_budgets']:
            raise RuntimeError(f'Hybrid per-arena natural budgets differ: {counts}')
        versions = config['four_arena_checkpoint_policy_versions']
        if any(not (run/f'shared_q_policy_v{version:04d}.json').is_file() for version in versions):
            raise RuntimeError('Missing Hybrid barrier checkpoint')
    else:
        index = json.loads((run/'checkpoint_episodes.json').read_text(encoding='utf-8'))
        actual = [record['completed_episodes'] for record in index['snapshots']]
        planned = [expected] if expected == 2 else config['q_checkpoint_minimum_completed_episodes'][1:]
        if actual != planned:
            raise RuntimeError(f'Q checkpoint schedule differs: {actual}')
        for record in index['snapshots']:
            if digest(run/record['checkpoint']) != record['checkpoint_sha256'].upper():
                raise RuntimeError('Q checkpoint hash changed')
    if not (run/'shared_q_policy_v0000.json').is_file():
        raise RuntimeError('Missing initial Q snapshot')
    return {'episodes': expected, 'actions': result['actions'],
            'updates': summary['GlobalQUpdates'], 'contract': result}


def evaluation_command(job: dict, run_id: int, seed: int) -> tuple[list[str], Path]:
    train = EXPERIMENTS/f"Run_{job['run_id']}"
    if job['kind'] == 'ppo_single':
        checkpoint = train/'ppo_ep300.zip'
        command = [sys.executable, str(ROOT/'Python/DSimBridge/ppo_natural_episodes.py'),
                   'evaluate', '--run-id', str(run_id), '--seed', str(seed),
                   '--episodes', '1', '--checkpoint', str(checkpoint), '--active-timer-clock']
    elif job['kind'].startswith('hybrid_'):
        checkpoint = train/'shared_q_policy_v0075.json'
        command = hybrid_evaluation_command({'run_id': run_id, 'seed': seed,
                                              'training': {'version': 1 if 'v1' in job['kind'] else 2}}, checkpoint)
    else:
        checkpoint = train/'shared_q_policy_v0300.json'
        command = q_evaluation_command(run_id, seed, checkpoint, 1 if 'v1' in job['kind'] else 2)
    if not checkpoint.is_file():
        raise RuntimeError(f'Missing final checkpoint: {checkpoint}')
    return command, checkpoint


def validate_evaluation(run_id: int, seed: int, checkpoint: Path, before: str, kind: str) -> dict:
    run = EXPERIMENTS/f'Run_{run_id}'
    if digest(checkpoint) != before:
        raise RuntimeError('Frozen evaluation changed source checkpoint')
    if kind == 'ppo_single':
        artifact = json.loads((run/'evaluation.json').read_text(encoding='utf-8'))
        if (not artifact['complete'] or len(artifact['episodes']) != 1 or
                artifact['episodes'][0]['episode_seed'] != seed or
                artifact['optimizer_steps_before'] != artifact['optimizer_steps_after'] or
                artifact['checkpoint_sha256_before'] != before or
                artifact['checkpoint_sha256_after'] != before):
            raise RuntimeError('PPO frozen evaluation contract failed')
        return artifact['episodes'][0]
    result = validate_run(run)
    manifest = json.loads((run/'manifest.json').read_text(encoding='utf-8'))
    with next(run.rglob('episode_summary.csv')).open(newline='',encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    if (not result['evaluation'] or result['episodes'] != 1 or len(rows) != 1 or
            int(rows[0]['EpisodeSeed']) != seed or
            manifest['shared_q_evaluation_checkpoint_sha256'].upper() != before or
            json.loads((run/'run_summary.json').read_text(encoding='utf-8'))['GlobalQUpdates'] != 0):
        raise RuntimeError('Q frozen evaluation contract failed')
    return rows[0]


def state(**updates) -> dict:
    old = json.loads(STATUS.read_text(encoding='utf-8')) if STATUS.exists() else {}
    if updates.get('state') == 'RUNNING':
        for stale in ('measured_at_utc', 'available_ram_gb', 'available_commit_gb',
                      'free_disk_gb', 'required_ram_gb', 'required_commit_gb',
                      'required_disk_gb', 'completed_new_training_runs'):
            old.pop(stale, None)
    old.update(updates)
    old['updated_utc'] = datetime.now(timezone.utc).isoformat()
    atomic(STATUS, old)
    return old


def stop_tree(process: subprocess.Popen) -> None:
    try:
        root = psutil.Process(process.pid)
        children = root.children(recursive=True)
        for child in children:
            child.terminate()
        root.terminate()
        _, alive = psutil.wait_procs(children + [root], timeout=10)
        for item in alive:
            item.kill()
    except psutil.NoSuchProcess:
        pass


def run_job(job: dict, config: dict, command_override=None, validation=None) -> dict:
    run = EXPERIMENTS/f"Run_{job['run_id']}"
    if run.exists():
        raise RuntimeError(f'RunId already exists: {run}')
    assert_idle()
    resources(config)
    command = command_override if command_override is not None else job_command(job, config)
    log = SAVED/f"Run_{job['run_id']}.controller.log"
    with log.open('x', encoding='utf-8') as output:
        output.write('COMMAND ' + subprocess.list2cmdline(command) + '\n')
        output.flush()
        started = time.monotonic()
        process = subprocess.Popen(command, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
        samples_path = SAVED/f"Run_{job['run_id']}.process_samples.csv"
        samples = samples_path.open('x', newline='', encoding='utf-8')
        writer = csv.writer(samples)
        writer.writerow(['elapsed_seconds','controller_pid','child_pids','cpu_time_seconds',
                         'resident_gb','private_commit_gb','available_ram_gb','available_commit_gb','free_disk_gb'])
        state(state='RUNNING', active_run_id=job['run_id'], child_pid=process.pid,
              blockers=[],
              controller_pid=os.getpid(), active_log=str(log), active_kind=job['kind'],
              git_sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
              protocol_sha256=digest(CONFIG), resources=resources(config))
        try:
            while process.poll() is None:
                if STOP.exists():
                    stop_tree(process)
                    raise RuntimeError('Operator stop requested; incomplete RunId preserved')
                current = resources(config)
                parent = psutil.Process(process.pid)
                family = [parent, *parent.children(recursive=True)]
                infos = [p.memory_info() for p in family if p.is_running()]
                max_commit = max((getattr(info, 'private', info.vms) for info in infos), default=0) / 2**30
                if max_commit > config['max_ue_process_commit_gb']:
                    stop_tree(process)
                    raise RuntimeError(f'Process commit safety limit exceeded: {max_commit:.2f} GiB')
                cpu_time = sum(sum(p.cpu_times()[:2]) for p in family if p.is_running())
                writer.writerow([round(time.monotonic()-started, 3), os.getpid(),
                                 ';'.join(str(p.pid) for p in family), round(cpu_time, 3),
                                 round(sum(info.rss for info in infos)/2**30, 3), round(max_commit, 3),
                                 current['available_ram_gb'], current['available_commit_gb'],current['free_disk_gb']])
                samples.flush()
                if int(time.monotonic()-started) % 30 == 0:
                    state(resources=current, child_pids=[p.pid for p in family],
                          elapsed_seconds=round(time.monotonic()-started, 1))
                time.sleep(2)
            if process.returncode != 0:
                raise RuntimeError(f'Runner exit code {process.returncode}')
            result = validation() if validation is not None else validate(job, config)
            result['run_id'] = job['run_id']
            result['kind'] = job['kind']
            result['seed'] = job['training_seed']
            result['wall_seconds'] = round(time.monotonic()-started, 3)
            return result
        finally:
            samples.close()
            if process.poll() is None:
                stop_tree(process)


def report() -> dict:
    config = protocol()
    jobs = [config['smoke'], *config['primary_queue']]
    complete, incomplete = [], []
    for job in jobs:
        run = EXPERIMENTS/f"Run_{job['run_id']}"
        if not run.exists():
            continue
        try:
            complete.append({'run_id': job['run_id'], 'kind': job['kind'], **validate(job, config)})
        except Exception as error:
            incomplete.append({'run_id': job['run_id'], 'kind': job['kind'], 'reason': str(error)})
    evaluations = []
    for ordinal, job in enumerate(config['primary_queue']):
        if not (EXPERIMENTS/f"Run_{job['run_id']}").exists():
            continue
        for seed_index, seed in enumerate(config['development_evaluation_episode_seeds']):
            run_id = config['evaluation_first_run_id'] + 5*ordinal + seed_index
            if not (EXPERIMENTS/f'Run_{run_id}').exists():
                continue
            try:
                _, checkpoint = evaluation_command(job, run_id, seed)
                row = validate_evaluation(run_id, seed, checkpoint, digest(checkpoint), job['kind'])
                evaluations.append({'run_id': run_id, 'training_run_id': job['run_id'],
                                    'kind': job['kind'], 'episode_seed': seed,
                                    'finish_reason': row.get('FinishReason', row.get('reason')),
                                    'return': row.get('TotalReward', row.get('return_value')),
                                    'executed_actions': row.get('ExecutedActions', row.get('executed_actions')),
                                    'checkpoint_sha256': digest(checkpoint)})
            except Exception as error:
                incomplete.append({'run_id': run_id, 'kind': job['kind']+'_frozen', 'reason': str(error)})
    result = {'complete': complete, 'evaluations': evaluations,
              'incomplete': incomplete, 'protocol_sha256': digest(CONFIG)}
    atomic(SAVED/'morning_report.json', result)
    with (SAVED/'training_runs.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=['run_id','kind','episodes','actions','updates'])
        writer.writeheader()
        for item in complete:
            writer.writerow({key:item[key] for key in writer.fieldnames})
    with (SAVED/'evaluation_runs.csv').open('w',newline='',encoding='utf-8') as stream:
        fields=['run_id','training_run_id','kind','episode_seed','finish_reason','return','executed_actions','checkpoint_sha256']
        writer=csv.DictWriter(stream,fieldnames=fields)
        writer.writeheader()
        writer.writerows(evaluations)
    lines = ['# Thesis overnight training status', '',
             f"Protocol SHA-256: `{result['protocol_sha256']}`", '',
             '| RunId | Kind | Episodes | Actions | Status |', '|---|---|---:|---:|---|']
    for item in complete:
        lines.append(f"| {item['run_id']} | {item['kind']} | {item['episodes']} | {item['actions']} | COMPLETE |")
    for item in incomplete:
        lines.append(f"| {item['run_id']} | {item['kind']} | — | — | INCOMPLETE: {item['reason']} |")
    lines.extend(['', 'Completed episodes are not equal transition budgets. Checkpoints support frozen inference, not exact full-process resume. The fixed development seeds have an empty-Q GoalReached ceiling; no superiority claim follows from training completion.', ''])
    (SAVED/'thesis_overnight_training_results.md').write_text('\n'.join(lines), encoding='utf-8')
    (SAVED/'thesis_experimental_claims_summary.md').write_text(
        '# Experimental claims from the overnight batch\n\n'
        f"Independently validated complete training runs: {len(complete)}. "
        f"Incomplete or invalid attempts: {len(incomplete)}. "
        'Use raw run manifests, natural terminal rows, and frozen evaluations before making learning-quality claims.\n',
        encoding='utf-8')
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('preflight', 'smoke', 'start', 'resume', 'status', 'stop', 'report'))
    args = parser.parse_args()
    SAVED.mkdir(parents=True, exist_ok=True)
    if args.action == 'status':
        print(STATUS.read_text(encoding='utf-8') if STATUS.exists() else '{}')
        return
    if args.action == 'stop':
        STOP.write_text(datetime.now(timezone.utc).isoformat(), encoding='utf-8')
        print('Stop requested; controller will terminate its child process and preserve the incomplete RunId')
        return
    if args.action == 'report':
        print(json.dumps(report(), indent=2))
        return
    config = protocol()
    resume = resume_protocol() if args.action == 'resume' else None
    measured = resources(config)
    assert_idle()
    if args.action == 'preflight':
        print(json.dumps({'pass': True, 'resources': measured, 'protocol_sha256': digest(CONFIG)}, indent=2))
        return
    if LOCK.exists():
        pid = int(LOCK.read_text(encoding='utf-8'))
        if psutil.pid_exists(pid):
            raise RuntimeError(f'Controller already active: {pid}')
        raise RuntimeError('Stale controller lock; inspect before recovery')
    if STOP.exists():
        raise RuntimeError('Stop request exists; inspect before restarting')
    LOCK.write_text(str(os.getpid()), encoding='utf-8')
    try:
        jobs = [config['smoke']] if args.action == 'smoke' else config['primary_queue']
        if args.action in ('start', 'resume'):
            smoke = validate(config['smoke'], config)
            if smoke['episodes'] != 2:
                raise RuntimeError('Real controller smoke missing')
        if resume:
            state(state='RESUME_VALIDATING', original_protocol_sha256=digest(CONFIG),
                  resume_protocol_sha256=digest(RESUME_CONFIG),
                  original_training_source_sha=resume['original_training_source_sha'],
                  resume_source_sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  new_run_cutoff_local=resume['new_run_cutoff_local'])
        completed = []
        for job in jobs:
            if args.action == 'start' and datetime.now().strftime('%H:%M') >= config['stop_starting_new_runs_after_local_time'] or (
                    resume and datetime.now(datetime.fromisoformat(resume['new_run_cutoff_local']).tzinfo) >=
                    datetime.fromisoformat(resume['new_run_cutoff_local'])):
                state(state='STOPPED_AT_CUTOFF', active_run_id=None)
                break
            if resume and (EXPERIMENTS/f"Run_{job['run_id']}").exists():
                result = validate(job, config)
                result.update(run_id=job['run_id'], kind=job['kind'], seed=job['training_seed'],
                              resumed_skip=True)
            else:
                result = run_job(job, config)
            completed.append(result)
            state(state='RUN_COMPLETE', active_run_id=None, child_pid=None, child_pids=[],
                  completed_runs=completed, last_completed_run_id=job['run_id'])
            report()
            if args.action in ('start','resume'):
                ordinal = config['primary_queue'].index(job)
                for seed_index, seed in enumerate(config['development_evaluation_episode_seeds']):
                    eval_id = config['evaluation_first_run_id'] + 5 * ordinal + seed_index
                    if resume and datetime.now(datetime.fromisoformat(resume['new_run_cutoff_local']).tzinfo) >= datetime.fromisoformat(resume['new_run_cutoff_local']):
                        state(state='STOPPED_AT_CUTOFF', active_run_id=None, child_pid=None,
                              next_run_id=eval_id)
                        return
                    command, checkpoint = evaluation_command(job, eval_id, seed)
                    before = digest(checkpoint)
                    evaluation_job = {'run_id': eval_id, 'kind': job['kind'] + '_frozen',
                                      'training_seed': seed, 'natural_episodes': 1}
                    if resume and (EXPERIMENTS/f'Run_{eval_id}').exists():
                        validate_evaluation(eval_id, seed, checkpoint, before, job['kind'])
                    else:
                        run_job(evaluation_job, config, command,
                                lambda r=eval_id, s=seed, c=checkpoint, h=before, k=job['kind']:
                                validate_evaluation(r, s, c, h, k))
                    state(state='EVALUATION_COMPLETE', active_run_id=None, child_pid=None, child_pids=[],
                          last_evaluation_run_id=eval_id)
                    report()
        else:
            state(state='QUEUE_COMPLETE', active_run_id=None, child_pid=None,
                  completed_runs=completed)
    except Exception as error:
        state(state='STOPPED_ERROR', error=str(error), child_pid=None)
        report()
        raise
    finally:
        LOCK.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
