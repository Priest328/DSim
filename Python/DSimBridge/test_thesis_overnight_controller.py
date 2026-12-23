"""Pure contract checks; the required physical smoke is separate."""
import json
import unittest
from datetime import datetime

from thesis_overnight_controller import CONFIG, RESUME_CONFIG, digest, job_command, protocol


class OvernightControllerProtocolTests(unittest.TestCase):
    def test_frozen_commands_are_paced_and_bounded(self):
        config = protocol()
        jobs = [config['smoke'], *config['primary_queue']]
        for job in jobs:
            command = job_command(job, config)
            self.assertTrue('--fixed-clock-mode' in command or job['kind'] == 'ppo_single')
            self.assertNotIn('--uncapped', command)
            self.assertIn('--run-id', command)
            self.assertIn(str(job['run_id']), command)
            if job['kind'] != 'ppo_single':
                self.assertIn('--thesis-overnight-300', command)
                self.assertEqual(command[command.index('--shared-q-episode-checkpoints')+1].split(',')[-1],
                                 '75' if job['kind'].startswith('hybrid_') else
                                 str(job.get('natural_episodes', 300)))
            if job['kind'].startswith('hybrid_'):
                self.assertEqual(command[command.index('--total-episodes')+1], '300')


    def test_unique_runs_and_reserved_seeds(self):
        config = protocol()
        jobs = [config['smoke'], *config['primary_queue']]
        self.assertEqual(len({job['run_id'] for job in jobs}), len(jobs))
        self.assertTrue({job['training_seed'] for job in jobs}.isdisjoint(
            config['reserved_final_holdout_episode_seeds']))
        self.assertEqual(sum(config['four_arena_episode_budgets']), 300)


    def test_resume_authorization_preserves_original_protocol(self):
        settings = json.loads(RESUME_CONFIG.read_text(encoding='utf-8'))
        self.assertEqual(settings['original_protocol_sha256'].upper(), digest(CONFIG))
        self.assertEqual(settings['held_out_episode_seeds'], [19900, 29900])
        self.assertIsNotNone(datetime.fromisoformat(settings['new_run_cutoff_local']).tzinfo)
