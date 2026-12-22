"""Pure contract checks; the required physical smoke is separate."""
import json
from datetime import datetime

from thesis_overnight_controller import CONFIG, RESUME_CONFIG, digest, job_command, protocol


def test_frozen_commands_are_paced_and_bounded():
    config = protocol()
    jobs = [config['smoke'], *config['primary_queue']]
    for job in jobs:
        command = job_command(job, config)
        assert '--fixed-clock-mode' in command or job['kind'] == 'ppo_single'
        assert '--uncapped' not in command
        assert '--run-id' in command
        assert str(job['run_id']) in command
        if job['kind'] != 'ppo_single':
            assert '--thesis-overnight-300' in command
            assert command[command.index('--shared-q-episode-checkpoints')+1].split(',')[-1] == (
                '75' if job['kind'].startswith('hybrid_') else
                str(job.get('natural_episodes', 300)))
        if job['kind'].startswith('hybrid_'):
            assert command[command.index('--total-episodes')+1] == '300'


def test_unique_runs_and_reserved_seeds():
    config = protocol()
    jobs = [config['smoke'], *config['primary_queue']]
    assert len({job['run_id'] for job in jobs}) == len(jobs)
    assert {job['training_seed'] for job in jobs}.isdisjoint(
        config['reserved_final_holdout_episode_seeds'])
    assert sum(config['four_arena_episode_budgets']) == 300


def test_resume_authorization_preserves_original_protocol():
    settings = json.loads(RESUME_CONFIG.read_text(encoding='utf-8'))
    assert settings['original_protocol_sha256'].upper() == digest(CONFIG)
    assert settings['held_out_episode_seeds'] == [19900, 29900]
    assert datetime.fromisoformat(settings['new_run_cutoff_local']).tzinfo is not None
