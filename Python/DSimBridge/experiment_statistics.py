"""Seed-level inference helpers."""
import math
import statistics

def wilson(successes, trials, z=1.959963984540054):
    if not isinstance(successes, int) or not isinstance(trials, int) or trials <= 0 or not 0 <= successes <= trials:
        raise ValueError('Invalid Bernoulli counts')
    p=successes/trials; d=1+z*z/trials
    center=(p+z*z/(2*trials))/d
    margin=z*math.sqrt(p*(1-p)/trials+z*z/(4*trials*trials))/d
    return max(0.0,center-margin),min(1.0,center+margin)

def seed_summary(values):
    if len(values)<2 or not all(math.isfinite(x) for x in values):
        raise ValueError('Need two or more finite independent seed-level estimates')
    n=len(values);mean=statistics.mean(values);sd=statistics.stdev(values);se=sd/math.sqrt(n)
    return {'n_seeds':n,'mean':mean,'sd':sd,'normal_approx_95_ci':[mean-1.959963984540054*se,mean+1.959963984540054*se]}
