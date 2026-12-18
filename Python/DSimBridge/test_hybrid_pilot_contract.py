import unittest

from hybrid_pilot_contract import same_hybrid_source_and_scenario


class HybridPilotContractTests(unittest.TestCase):
    def test_source_and_scenario_identity(self):
        manifest = {"git_sha": "abc", "git_status": "", "scenario_seed": 6100,
                    "difficulty": "Medium", "reward_schema_version": 2, "observation_version": 2,
                    "stable_cover": True, "shared_q_hyperparameters": {"alpha": 0.3},
                    "synchronization_interval": {"episodes_per_arena": 1},
                    "sha256": {"Content\\Maps\\L_TestMap.umap": "map",
                               "Binaries\\Win64\\UnrealEditor-DSim.dll": "binary"}}
        self.assertTrue(same_hybrid_source_and_scenario(manifest, dict(manifest)))
        self.assertFalse(same_hybrid_source_and_scenario(manifest, manifest | {"git_status": "M source.cpp"}))
        self.assertFalse(same_hybrid_source_and_scenario(manifest, manifest | {"scenario_seed": 6200}))
        self.assertFalse(same_hybrid_source_and_scenario(manifest, manifest | {"sha256": manifest["sha256"] |
                                                                        {"Content\\Maps\\L_TestMap.umap": "other"}}))
