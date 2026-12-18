import unittest
from fixed_workload_benchmark import planned, command
from benchmark_contract import episode_budgets

class FixedWorkloadContractTests(unittest.TestCase):
    def test_exact_action_distribution_and_unique_ids(self):
        c={'first_run_id':90,'arena_counts':[1,2,4],'fps_caps':[30,0],
           'warmup_executed_actions':4,'fixed_executed_actions_per_run':17,'measured_repetitions':5}
        p=planned(c);self.assertEqual(len(p),36);self.assertEqual(len({x['run_id'] for x in p}),36)
        for item in p:
            self.assertEqual(sum(episode_budgets(item['actions'],item['arenas'])),item['actions'])
            self.assertGreaterEqual(min(episode_budgets(item['actions'],item['arenas'])),1)
    def test_command_does_not_mix_episode_budget(self):
        from fixed_workload_benchmark import CONFIG
        import json
        c=json.loads(CONFIG.read_text());cmd=command(planned(c)[0],c)
        self.assertIn('--fixed-actions',cmd);self.assertNotIn('--total-episodes',cmd)
        self.assertIn('--scripted-policy',cmd);self.assertIn('--max-fps',cmd)
if __name__=='__main__':unittest.main()
