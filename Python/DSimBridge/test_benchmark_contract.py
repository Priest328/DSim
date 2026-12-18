import unittest
from benchmark_contract import episode_budgets, episode_seeds, validate_time_scale, workload_comparison
import parallel_benchmark as benchmark


class BenchmarkContractTests(unittest.TestCase):
    def test_exact_budget_and_contiguous_unique_seeds(self):
        for arenas in range(1,17):
            for total in (arenas,100,103):
                budgets=episode_budgets(total,arenas)
                self.assertEqual(sum(budgets),total)
                self.assertLessEqual(max(budgets)-min(budgets),1)
                seeds=episode_seeds(6100,budgets)
                self.assertEqual(sorted(s for pair in seeds for s in pair),[6100+i*7919 for i in range(total)])
                self.assertEqual(seeds,episode_seeds(6100,budgets))

    def test_invalid_budget_seed_scale(self):
        for total,n in ((0,1),(3,4),(100,0),(100,17),(True,1),(100,2.0)):
            with self.assertRaises(ValueError):episode_budgets(total,n)
        for seed in (-1,2147483647):
            with self.assertRaises(ValueError):episode_seeds(seed,[2])
        for scale in (0,-1,float('nan'),float('inf'),True):
            with self.assertRaises(ValueError):validate_time_scale(scale)
        for scale in (1,5,10):self.assertEqual(validate_time_scale(scale),scale)

    def test_shorter_trajectories_are_not_computational_speedup(self):
        base=dict(ArenaCount=1,WallClockSeconds=100,TimeScale=1,PolicyMode='TowardGoal',Seed=6100,
            TotalCompletedEpisodes=100,TotalExecutedActions=1000,SimulatedSeconds=1000,MapSHA256='m',ConfigSHA256='c',GitSHA='g')
        run=dict(base,ArenaCount=2,WallClockSeconds=50,TotalExecutedActions=500,SimulatedSeconds=500)
        result=workload_comparison(base,run)
        self.assertEqual(result['Speedup'],2)
        self.assertEqual(result['ActionThroughputRatio'],1)
        self.assertEqual(result['SimulatedThroughputRatio'],1)
        for field,value in [('TimeScale',5),('Seed',1),('PolicyMode','learning'),('MapSHA256','other')]:
            with self.assertRaises(ValueError):workload_comparison(base,dict(run,**{field:value}))

    def test_matrix_case_identity_and_scene_constraint(self):
        cfg=dict(seed_bases=[6100,16100,26100],first_run_id=6000,arena_counts=[1,2,4,8,16],
                 time_scales=[1,5,10],policy='TowardGoal',total_completed_episodes_per_run=100)
        jobs=benchmark.plan(cfg,3)
        self.assertEqual(len(jobs),45)
        self.assertEqual(len({j['run_id'] for j in jobs}),45)
        self.assertEqual(len({benchmark.job_key(j) for j in jobs}),45)
        for job in jobs:
            cmd=benchmark.command(job)
            self.assertNotIn('--save-training',cmd)
            self.assertIn('--scripted-policy',cmd)
            self.assertEqual(sum(job['episode_budgets']),100)
            self.assertEqual(bool(job['scene_constraint']),job['arenas']>4)
            self.assertEqual('--diagnostic-time-scale' in cmd,job['time_scale']!=1)


if __name__=='__main__':unittest.main()
