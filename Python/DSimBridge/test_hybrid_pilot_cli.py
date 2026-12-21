import unittest
from argparse import Namespace

from cpp_smoke import valid_hybrid_pilot, valid_tactical_medium_fixed_pilot, validate_tactical_hybrid_geometry


class HybridPilotGuardTests(unittest.TestCase):
    def test_tactical_hybrid_geometry_requires_every_pair_on_every_reset(self):
        candidate = {'pairs': [{'pair_index': i, 'candidate_cover_actor': f'Cover_{i}'} for i in range(2)]}
        lines = [f'[TacticalHybridV1Geometry] pair={i} cover=Cover_{i} projected=1 '
                 f'cover_path=1 exit_path=1 sight_hit=Cover_{i}'
                 for _ in range(2) for i in range(2)]
        validate_tactical_hybrid_geometry(lines, candidate, 2, 2)
        with self.assertRaises(RuntimeError):
            validate_tactical_hybrid_geometry(lines[:-1], candidate, 2, 2)
        with self.assertRaises(RuntimeError):
            validate_tactical_hybrid_geometry(lines[:-1] + [lines[-1].replace('exit_path=1', 'exit_path=0')],
                                              candidate, 2, 2)

    def test_tactical_hybrid_v1_limits_natural_episodes_per_pair(self):
        options = dict(tactical_hybrid_v1_sharedq=True, hybrid_tactical_medium_pilot=True,
            shared_q=True, benchmark_arenas=4, pair_limit=4, goal_only=False,
            difficulty='Medium', difficulty_pairs='0,1,2,3', fixed_simulation_fps=60,
            time_scale=1, max_fps=None, sync_episodes=1, sync_transitions=None,
            fixed_actions=None, shared_q_total_actions=None,
            shared_q_episode_checkpoint_targets=None, shared_q_episode_checkpoints=(1,),
            shared_q_evaluation_checkpoint=None, shared_q_scripted_control=False,
            seeded_training_rng=True, all_pairs_rl=True, reward_version=2,
            observation_version=2, stable_cover=True, drone_physical_collision=True,
            autonomous_hornbeam_probe=True, drone_local_avoidance_probe=True,
            autonomous_cover_attack_probe=True, autonomous_exposed_route_probe=True,
            trace_navigation=True, tactical_goal_v2=True, tactical_goal_distance_cm=3000,
            tactical_lateral_offset_cm=600, tactical_bot_speed=-1, attack_dive_version=2,
            attack_v2_horizon=1.5, attack_v2_correction=0.1, attack_v2_turn_rate=180,
            attack_v2_duration=3, attack_v2_aim_offset_z=-32, deterministic_bt_service=True,
            quantize_fixed_timers=True, quantize_nav_block_detection=True, trace_fixed_steps=True,
            episodes=1, total_episodes=4, parallel_seed_interleave=True, exact_episode_limit=True)
        self.assertTrue(valid_tactical_medium_fixed_pilot(Namespace(**options)))
        reset_probe = options | {'episodes': 2, 'total_episodes': 8,
                                 'shared_q_episode_checkpoints': (1, 2)}
        self.assertTrue(valid_tactical_medium_fixed_pilot(Namespace(**reset_probe)))
        for count in (1, 2):
            self.assertTrue(valid_tactical_medium_fixed_pilot(Namespace(**(options | {
                'benchmark_arenas': count, 'pair_limit': count, 'total_episodes': count,
                'difficulty_pairs': ','.join(map(str, range(count)))}))))
        for field, value in (('benchmark_arenas', 3), ('pair_limit', 2),
                             ('shared_q_episode_checkpoints', (2,)), ('episodes', 2),
                             ('fixed_simulation_fps', 30), ('sync_episodes', 2),
                             ('trace_fixed_steps', False), ('total_episodes', 30)):
            self.assertFalse(valid_tactical_medium_fixed_pilot(Namespace(**(options | {field: value}))), field)
        self.assertFalse(valid_tactical_medium_fixed_pilot(Namespace(**(options | {'parallel_seed_interleave': False}))))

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

    def test_tactical_medium_requires_frozen_single_arena_profile(self):
        options = dict(hybrid_tactical_medium_pilot=True, shared_q=True,
                       benchmark_arenas=1, pair_limit=1, goal_only=False,
                       difficulty='Medium', difficulty_pairs='0', fixed_simulation_fps=60,
                       time_scale=1, max_fps=None, sync_episodes=1, sync_transitions=None,
                       fixed_actions=None, shared_q_total_actions=60,
                       shared_q_episode_checkpoint_targets=None,
                       shared_q_episode_checkpoints=None,
                       shared_q_evaluation_checkpoint=None, shared_q_scripted_control=False,
                       seeded_training_rng=True, all_pairs_rl=True, reward_version=2,
                       observation_version=2, stable_cover=True, drone_physical_collision=True,
                       autonomous_hornbeam_probe=True, drone_local_avoidance_probe=True,
                       autonomous_cover_attack_probe=True, autonomous_exposed_route_probe=True,
                       trace_navigation=True, tactical_goal_v2=True,
                       tactical_goal_distance_cm=3000, tactical_lateral_offset_cm=600,
                       tactical_bot_speed=-1, attack_dive_version=2,
                       attack_v2_horizon=1.5, attack_v2_correction=0.1,
                       attack_v2_turn_rate=180, attack_v2_duration=3,
                       attack_v2_aim_offset_z=-32, deterministic_bt_service=True,
                       quantize_fixed_timers=True, quantize_nav_block_detection=True,
                       trace_fixed_steps=True, episodes=5, exact_episode_limit=False)
        self.assertTrue(valid_tactical_medium_fixed_pilot(Namespace(**options)))
        boundary = options | {'shared_q_total_actions': None,
                              'shared_q_episode_checkpoint_targets': (60, 120), 'episodes': 5,
                              'exact_episode_limit': True}
        self.assertTrue(valid_tactical_medium_fixed_pilot(Namespace(**boundary)))
        episodes = options | {'shared_q_total_actions': None,
                              'shared_q_episode_checkpoints': (2, 5), 'episodes': 5,
                              'exact_episode_limit': True}
        self.assertTrue(valid_tactical_medium_fixed_pilot(Namespace(**episodes)))
        frozen = episodes | {'shared_q_episode_checkpoints': None,
                             'shared_q_evaluation_checkpoint': 'policy.json', 'episodes': 2}
        self.assertTrue(valid_tactical_medium_fixed_pilot(Namespace(**frozen)))
        self.assertFalse(valid_tactical_medium_fixed_pilot(Namespace(**(episodes | {'episodes': 4}))))
        self.assertFalse(valid_tactical_medium_fixed_pilot(Namespace(**(frozen | {'shared_q_episode_checkpoints': (2, 5)}))))
        thirty = episodes | {'shared_q_episode_checkpoints': (10, 30), 'episodes': 30}
        self.assertTrue(valid_tactical_medium_fixed_pilot(Namespace(**thirty)))
        for invalid in ((10, 29), (2, 30), (10, 31)):
            self.assertFalse(valid_tactical_medium_fixed_pilot(
                Namespace(**(thirty | {'shared_q_episode_checkpoints': invalid}))))
        self.assertFalse(valid_tactical_medium_fixed_pilot(Namespace(**(thirty | {'episodes': 29}))))
        for key, invalid in [('episodes', 3), ('shared_q_total_actions', 60),
                             ('exact_episode_limit', False),
                             ('shared_q_episode_checkpoint_targets', (60, 100))]:
            self.assertFalse(valid_tactical_medium_fixed_pilot(Namespace(**(boundary | {key: invalid}))), key)
        for key, invalid in (("benchmark_arenas", 2), ("goal_only", True),
                             ("fixed_simulation_fps", 30), ("shared_q_total_actions", 121),
                             ("sync_episodes", 2), ("tactical_lateral_offset_cm", 0),
                             ("attack_dive_version", 1), ("quantize_fixed_timers", False),
                             ("shared_q_evaluation_checkpoint", "model.json")):
            self.assertFalse(valid_tactical_medium_fixed_pilot(Namespace(**(options | {key: invalid}))), key)
