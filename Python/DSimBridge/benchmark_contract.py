"""Pure workload contracts; no Unreal launch and no historical-file mutation."""
import math
import platform
import psutil


def episode_budgets(total, arenas):
    if type(total) is not int or type(arenas) is not int or not 1 <= arenas <= 16 or total < arenas:
        raise ValueError('Require integer total >= arenas and 1 <= arenas <= 16')
    q, remainder = divmod(total, arenas)
    return [q + (i < remainder) for i in range(arenas)]


def episode_seeds(base, budgets):
    if type(base) is not int or not budgets or any(type(n) is not int or n <= 0 for n in budgets):
        raise ValueError('Invalid seed/budgets')
    # Leading arenas receive the remainder: the flattened seed SET is contiguous.
    result = [[base + (ep * len(budgets) + pair) * 7919 for ep in range(count)]
              for pair, count in enumerate(budgets)]
    if max(map(max, result)) > 2147483647 or min(map(min, result)) < 0:
        raise ValueError('Episode seed exceeds signed UE int32 range')
    return result


def validate_time_scale(value):
    if isinstance(value, bool) or not math.isfinite(value) or value <= 0:
        raise ValueError('TimeScale must be finite and positive')
    return float(value)


def workload_comparison(baseline, run):
    """Same-policy, same-scale baseline; normalized ratios are not causal speedup."""
    for key in ('TimeScale', 'PolicyMode', 'Seed', 'TotalCompletedEpisodes', 'MapSHA256', 'ConfigSHA256', 'GitSHA'):
        if baseline.get(key) != run.get(key):
            raise ValueError(f'Incomparable workload: {key}')
    if baseline['ArenaCount'] != 1:
        raise ValueError('Baseline must have one arena')
    bt, rt = baseline['WallClockSeconds'], run['WallClockSeconds']
    if not all(math.isfinite(x) and x > 0 for x in (bt, rt)):
        raise ValueError('Invalid wall-clock interval')
    speedup = bt / rt
    result = dict(Speedup=speedup, EfficiencyPercent=speedup / run['ArenaCount'] * 100)
    for source, target in [('TotalExecutedActions', 'ActionThroughputRatio'), ('SimulatedSeconds', 'SimulatedThroughputRatio')]:
        b, r = baseline[source], run[source]
        result[target] = (r / rt) / (b / bt) if b > 0 and r >= 0 else None
    return result


def hardware_metadata():
    return dict(os=platform.platform(), python=platform.python_version(), machine=platform.machine(),
                logical_cpus=psutil.cpu_count(), physical_cpus=psutil.cpu_count(logical=False),
                ram_bytes=psutil.virtual_memory().total,
                gpu_metrics=dict(available=False, reason='Current runner uses Unreal -nullrhi; no GPU rendering workload. CPU/RAM samples refer to UE process.'))
