import unittest
from unittest.mock import patch
import parallel_benchmark as benchmark
import ppo_thesis_stages as ppo
from final_experiment_control import exclusive_experiment, ROOT


class FinalRunnerTests(unittest.TestCase):
    def test_equal_budgets_and_pair_scopes(self):
        config={'seed_bases':[6100,16100,26100],'first_run_id':3000}
        jobs=benchmark.plan(config,3)
        self.assertEqual(len(jobs),9)
        for job in jobs:
            self.assertEqual(job['arenas']*job['episodes_per_arena'],100)
            command=benchmark.command(job)
            self.assertNotIn('--only-pair',command)
            self.assertEqual(command[command.index('--benchmark-arenas')+1],str(job['arenas']))
            self.assertEqual(command[command.index('--difficulty-pairs')+1],','.join(map(str,range(job['arenas']))))

    def test_stages_independent_and_ids_unique(self):
        ids=[]
        for stage in ppo.STEPS:
            for seed in ppo.SEEDS:
                for attempt in range(20):
                    item=ppo.unit(stage,seed,attempt)
                    ids.extend([item['train_run'],item['eval_run']])
                    train,evaluation=ppo.commands(item,50)
                    self.assertIn('--train-only',train)
                    self.assertIn('trained_ppo',evaluation)
                    self.assertNotIn('--resume',train)
        self.assertEqual(len(ids),len(set(ids)))

    def test_live_batch_lock_blocks_without_launch(self):
        # Separate temp lock avoids any interference with the actual active experiment.
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory,patch('final_experiment_control.ROOT',Path(directory)),patch('final_experiment_control.active_unreal',return_value=[]):
            with exclusive_experiment():
                with self.assertRaises(RuntimeError):
                    with exclusive_experiment():
                        self.fail('Second owner acquired the lock')

    def test_interrupted_unit_restarts_with_new_id_preserving_raw_data(self):
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); output=root/'Saved/ThesisFinalResults'
            old=root/'Saved/Experiments/Run_3001';old.mkdir(parents=True)
            raw=old/'episode_summary.csv';raw.write_text('historical,partial\n')
            job=dict(repeat=1,arenas=2,run_id=3001);ledger={}
            with patch.object(benchmark,'ROOT',root),patch.object(benchmark,'OUTPUT',output):
                benchmark.retry_item(job,ledger)
                self.assertGreater(job['run_id'],4000)
                self.assertEqual(raw.read_text(),'historical,partial\n')
                resolved,_=benchmark.resolve_items([dict(repeat=1,arenas=2,run_id=3001)])
                self.assertEqual(resolved[0]['run_id'],job['run_id'])
                self.assertEqual(ledger['1:2']['preserved_attempts'],[3001])

    def test_descendant_gate_requires_identical_runtime(self):
        import tempfile,json
        from pathlib import Path
        from types import SimpleNamespace
        from final_experiment_control import digest
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); output=root/'proof';output.mkdir()
            (root/'Content/Maps').mkdir(parents=True)
            (root/'Content/Maps/L_TestMap.umap').write_bytes(b'map fixture')
            config=root/'config.json';config.write_text('{}')
            runtime=root/'runtime.cpp';runtime.write_text('validated source')
            evidence=dict(passed=True,validated_arena_counts=[1,2,4],git_sha='parent',
                map_sha256=digest(root/'Content/Maps/L_TestMap.umap'),config_sha256=digest(config),
                runtime_sha256={'runtime.cpp':digest(runtime)},evidence_sha256={},probe_runs=[],proof_sha256={})
            (output/'parallel_runtime_gate.json').write_text(json.dumps(evidence))
            with patch.object(benchmark,'ROOT',root),patch.object(benchmark,'OUTPUT',output),patch.object(benchmark,'CONFIG',config),patch.object(benchmark.subprocess,'run',return_value=SimpleNamespace(returncode=0)):
                self.assertTrue(benchmark.validate_gate()['passed'])
                runtime.write_text('changed source')
                with self.assertRaises(AssertionError):benchmark.validate_gate()


if __name__=='__main__':unittest.main()
