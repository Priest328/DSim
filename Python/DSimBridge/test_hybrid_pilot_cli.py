import unittest
from argparse import Namespace

from cpp_smoke import valid_hybrid_pilot


class HybridPilotGuardTests(unittest.TestCase):
    def test_only_one_arena_episode_barrier_fixed_clock(self):
        options = dict(shared_q=True, benchmark_arenas=1, pair_limit=1,
                       goal_only=True, fixed_simulation_fps=60, sync_episodes=1,
                       sync_transitions=None, fixed_actions=None,
                       shared_q_total_actions=None, shared_q_evaluation_checkpoint=None,
                       shared_q_scripted_control=False, deterministic_bt_service=True,
                       quantize_fixed_timers=True, quantize_nav_block_detection=True,
                       trace_fixed_steps=True, max_fps=None, episodes=2)
        self.assertTrue(valid_hybrid_pilot(Namespace(**options)))
        two = options | {'benchmark_arenas': 2, 'pair_limit': 2,
                         'hybrid_goalonly_two_arena_pilot': True}
        self.assertTrue(valid_hybrid_pilot(Namespace(**two)))
        four = options | {'benchmark_arenas': 4, 'pair_limit': 4,
                          'hybrid_goalonly_four_arena_pilot': True}
        self.assertTrue(valid_hybrid_pilot(Namespace(**four)))
        for key, invalid in (("benchmark_arenas", 2), ("pair_limit", 3),
                             ("sync_episodes", 2), ("goal_only", False),
                             ("fixed_simulation_fps", 30), ("trace_fixed_steps", False)):
            self.assertFalse(valid_hybrid_pilot(Namespace(**(four | {key: invalid}))), key)
        for key, invalid in (("benchmark_arenas", 4), ("pair_limit", 1),
                             ("sync_episodes", 2), ("goal_only", False)):
            self.assertFalse(valid_hybrid_pilot(Namespace(**(two | {key: invalid}))), key)
        for key, invalid in (("benchmark_arenas", 2), ("fixed_simulation_fps", 30),
                             ("sync_transitions", 1), ("sync_episodes", None),
                             ("goal_only", False), ("deterministic_bt_service", False),
                             ("quantize_fixed_timers", False),
                             ("quantize_nav_block_detection", False),
                             ("trace_fixed_steps", False),
                             ("shared_q_evaluation_checkpoint", "model.json")):
            self.assertFalse(valid_hybrid_pilot(Namespace(**(options | {key: invalid}))), key)
