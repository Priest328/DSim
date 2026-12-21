import json
import unittest
from pathlib import Path

from benchmark_contract import episode_budgets
from cpp_smoke import validate_tactical_hybrid_geometry
from hybrid_medium_30_pilot import plan, evaluation_plan, evaluation_command, control_plan, control_command


ROOT = Path(__file__).resolve().parents[2]


class HybridMedium30ProtocolTests(unittest.TestCase):
    def test_predeclared_budgets_and_run_ids(self):
        protocol = json.loads((ROOT / 'Python/DSimBridge/configs/hybrid_medium_30_pilot_v1.json').read_text())
        self.assertEqual(protocol['training_seeds'], [11600, 11601, 11602])
        self.assertEqual(protocol['state_versions'], [1, 2])
        ids = []
        for arenas in (1, 2, 4):
            budgets = episode_budgets(30, arenas)
            self.assertEqual(budgets, protocol['episode_budgets_by_arena_count'][str(arenas)])
            self.assertEqual(sum(budgets), 30)
            for version in (1, 2):
                ids += protocol['training_run_ids'][f'v{version}_a{arenas}']
        self.assertEqual(len(ids), 18)
        self.assertEqual(len(set(ids)), 18)
        self.assertTrue(set(protocol['evaluation']['episode_seeds']).isdisjoint(protocol['reserved_holdout_episode_seeds']))

    def test_uneven_geometry_evidence_is_not_assumed_equal(self):
        candidate = {'pairs': [{'pair_index': i, 'candidate_cover_actor': f'Cover_{i}'} for i in range(4)]}
        budgets = [8, 8, 7, 7]
        lines = [f'[TacticalHybridV1Geometry] pair={i} cover=Cover_{i} projected=1 cover_path=1 exit_path=1 sight_hit=Cover_{i}'
                 for i, count in enumerate(budgets) for _ in range(count)]
        validate_tactical_hybrid_geometry(lines, candidate, 4, 8, budgets)
        with self.assertRaises(RuntimeError):
            validate_tactical_hybrid_geometry(lines[:-1], candidate, 4, 8, budgets)

    def test_frozen_evaluation_uses_predeclared_ids_and_one_episode(self):
        protocol = json.loads((ROOT / 'Python/DSimBridge/configs/hybrid_medium_30_pilot_v1.json').read_text())
        items = list(evaluation_plan(protocol))
        self.assertEqual(len(items), 90)
        self.assertEqual([item['run_id'] for item in items], list(range(9500, 9590)))
        self.assertEqual(items[0]['training'], list(plan(protocol))[0])
        cmd = evaluation_command(items[0], ROOT / 'checkpoint.json')
        self.assertEqual(cmd[cmd.index('--total-episodes') + 1], '1')
        self.assertEqual(cmd[cmd.index('--shared-q-epsilon') + 1], '0')
        self.assertNotIn('--tactical-hybrid-v1-30-pilot', cmd)
        self.assertNotIn('--shared-q-episode-checkpoints', cmd)

    def test_control_matrix_keeps_fixed_scenario_and_distinct_policies(self):
        protocol = json.loads((ROOT / 'Python/DSimBridge/configs/hybrid_medium_30_pilot_v1.json').read_text())
        items = list(control_plan(protocol))
        self.assertEqual([item['run_id'] for item in items], list(range(9590, 9595)) + [9605] + list(range(9596, 9605)))
        empty = control_command(items[0])
        goal = control_command(items[5])
        cover = control_command(items[10])
        self.assertIn('--shared-q-evaluation-checkpoint', empty)
        self.assertNotIn('--shared-q-evaluation-checkpoint', goal)
        self.assertEqual(goal[goal.index('--scripted-policy') + 1], 'TowardGoal')
        self.assertEqual(cover[cover.index('--scripted-policy') + 1], 'CoverThenGoal')


if __name__ == '__main__':
    unittest.main()
