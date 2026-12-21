import json
import unittest
from pathlib import Path

from benchmark_contract import episode_budgets
from cpp_smoke import validate_tactical_hybrid_geometry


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


if __name__ == '__main__':
    unittest.main()
