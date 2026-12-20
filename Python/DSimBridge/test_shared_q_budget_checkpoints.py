import json
import tempfile
import unittest
from pathlib import Path

from shared_q_budget_checkpoints import (select_boundary_checkpoints, write_boundary_index,
                                          select_episode_checkpoints, write_episode_index)


class BoundaryCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name)
        (self.run / 'run_summary.json').write_text(json.dumps({
            'Complete': True, 'ErrorCount': 0, 'ActiveArenaCount': 1,
            'RunId': 1, 'GitSHA': 'example', 'CompletedEpisodes': 5}))
        for version, updates in [(0, 0), (1, 31), (2, 73), (3, 137)]:
            (self.run / f'shared_q_policy_v{version:04d}.json').write_text(json.dumps({
                'AppliedTransitions': updates, 'PolicyVersion': version, 'QHashSHA1': str(updates),
                'Collectors': [{'CommittedUpdates': updates, 'ExecutedActions': updates,
                                'LastTerminal': version > 0, 'LastEpisode': version,
                                'CompletedEpisodes': version, 'PolicyVersion': version}]}))

    def test_selects_first_published_natural_boundaries(self):
        index = select_boundary_checkpoints(self.run, (60, 120))
        self.assertEqual([x['actual_committed_updates'] for x in index['snapshots']], [73, 137])
        self.assertEqual([x['episode_id'] for x in index['snapshots']], [2, 3])
        self.assertTrue(all(x['published_to_actors'] for x in index['snapshots']))
        path = write_boundary_index(self.run, (60, 120))
        self.assertEqual(json.loads(path.read_text()), index)
        with self.assertRaises(FileExistsError):
            write_boundary_index(self.run, (60, 120))

    def test_rejects_missing_target_or_uncommitted_snapshot(self):
        with self.assertRaises(ValueError):
            select_boundary_checkpoints(self.run, (60, 200))
        path = self.run / 'shared_q_policy_v0002.json'
        data = json.loads(path.read_text())
        data['Collectors'][0]['CommittedUpdates'] = 72
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            select_boundary_checkpoints(self.run, (60, 120))

    def test_allows_empty_episode_without_extra_q_update(self):
        (self.run / 'shared_q_policy_v0004.json').write_text(json.dumps({
            'AppliedTransitions': 137, 'PolicyVersion': 4, 'QHashSHA1': '137',
            'Collectors': [{'CommittedUpdates': 137, 'ExecutedActions': 137,
                            'LastTerminal': True, 'LastEpisode': 4,
                            'CompletedEpisodes': 4, 'PolicyVersion': 4}]}))
        index = select_boundary_checkpoints(self.run, (60, 120))
        self.assertEqual([x['policy_version'] for x in index['snapshots']], [2, 3])

    def test_selects_exact_episode_boundaries_without_touching_q(self):
        for version, updates in [(4, 150), (5, 175)]:
            (self.run / f'shared_q_policy_v{version:04d}.json').write_text(json.dumps({
                'AppliedTransitions': updates, 'PolicyVersion': version, 'QHashSHA1': str(updates),
                'Collectors': [{'CommittedUpdates': updates, 'ExecutedActions': updates,
                                'LastTerminal': True, 'LastEpisode': version,
                                'CompletedEpisodes': version, 'PolicyVersion': version}]}))
        before = {path.name: path.read_bytes() for path in self.run.glob('shared_q_policy_v*.json')}
        index = select_episode_checkpoints(self.run, (2, 5))
        self.assertEqual([item['actual_committed_updates'] for item in index['snapshots']], [73, 175])
        self.assertEqual(index, json.loads(write_episode_index(self.run, (2, 5)).read_text()))
        self.assertEqual(before, {path.name: path.read_bytes() for path in self.run.glob('shared_q_policy_v*.json')})
        with self.assertRaises(FileExistsError):
            write_episode_index(self.run, (2, 5))
