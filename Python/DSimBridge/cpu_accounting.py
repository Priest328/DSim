"""Per-process CPU accounting independent of thread creation/exit."""
def normalized_cpu_percent(previous_cpu_seconds, cpu_seconds, elapsed_seconds, logical_cores):
    if elapsed_seconds <= 0 or logical_cores <= 0 or cpu_seconds < previous_cpu_seconds:
        return None
    return 100 * (cpu_seconds - previous_cpu_seconds) / elapsed_seconds / logical_cores
