"""Frozen matrix and safety guards for bounded Medium clock comparisons."""
import json
import unittest

from hybrid_medium_acceleration import CONFIG, command as training_command, evaluation_jobs, jobs
from hybrid_medium_fixed_workload import command as workload_command, jobs as workload_jobs


class HybridMediumAccelerationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads(CONFIG.read_text(encoding='utf-8'))

    def test_paired_training_matrix_and_holdout_separation(self):
        planned = list(jobs(self.config))
        self.assertEqual(len(planned), 24)
        self.assertEqual([job['run_id'] for job in planned], list(range(9700, 9724)))
        for paced, uncapped in zip(planned[::2], planned[1::2]):
            self.assertEqual(paced['mode'], 'paced')
            self.assertEqual(uncapped['mode'], 'uncapped')
            self.assertEqual((paced['version'], paced['arenas'], paced['seed']),
                             (uncapped['version'], uncapped['arenas'], uncapped['seed']))
        evaluations = list(evaluation_jobs(self.config))
        self.assertEqual(len(evaluations), 72)
        self.assertFalse(set(job['seed'] for job in evaluations) &
                         set(self.config['reserved_holdout_episode_seeds']))

    def test_training_command_keeps_natural_episode_barrier(self):
        args = training_command(next(jobs(self.config)))
        self.assertIn('--shared-q', args)
        self.assertIn('--tactical-hybrid-v1-sharedq', args)
        self.assertNotIn('--fixed-actions', args)
        self.assertNotIn('--tactical-hybrid-v1-30-pilot', args)
        self.assertEqual(args[args.index('--shared-q-episode-checkpoints') + 1], '1,2')
        self.assertEqual(args[args.index('--total-episodes') + 1], '2')

    def test_fixed_workload_matrix_is_scripted_and_exact(self):
        planned = list(workload_jobs(self.config))
        self.assertEqual(len(planned), 30)
        self.assertEqual([job['run_id'] for job in planned], list(range(9800, 9830)))
        for job in planned:
            args = workload_command(job)
            self.assertIn('--tactical-hybrid-v1-fixed-workload', args)
            self.assertEqual(args[args.index('--fixed-actions') + 1], '120')
            self.assertEqual(args[args.index('--scripted-policy') + 1], 'TowardGoal')
            self.assertNotIn('--shared-q', args)
            self.assertNotIn('--total-episodes', args)
            self.assertNotIn('--goal-only', args)


if __name__ == '__main__':
    unittest.main()
