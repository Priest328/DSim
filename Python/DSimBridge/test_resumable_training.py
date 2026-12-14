import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import resumable_training as recovery


class RecoveryLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'Saved/Experiments').mkdir(parents=True)
        self.patch = patch.object(recovery, 'ROOT', self.root)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def segment(self, run, start, end):
        folder = self.root / 'Saved/Experiments' / f'Run_{run}'
        folder.mkdir()
        (folder / 'manifest.json').write_text(json.dumps({'checkpoint_identity': 'model'}))
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=['EpisodeId', 'EpisodeSeed', 'SaveSucceeded', 'ErrorCount', 'FinishReason'])
        writer.writeheader()
        for episode in range(start, end+1):
            writer.writerow(dict(EpisodeId=episode, EpisodeSeed=6100+(episode-1)*7919,
                                 SaveSucceeded=1, ErrorCount=0, FinishReason='Timeout'))
        (folder / f'checkpoint_ep_{end:03}.json').write_text(json.dumps({'resume_state': {
            'identity': 'model', 'version': 1, 'last_completed_episode': end,
            'committed_episode_csv': stream.getvalue()}}))
        return folder

    def test_partial_raw_episode_is_not_counted(self):
        folder = self.segment(1300, 1, 10)
        (folder / 'episode_summary.csv').write_text('uncommitted episode 11')
        (folder / 'checkpoint_ep_011.json.pending').write_text('{partial')
        self.segment(1301, 11, 12)
        count, _, rows = recovery.committed_progress('model', 6100)
        self.assertEqual(count, 12)
        self.assertEqual(sorted(rows), list(range(1, 13)))

    def test_duplicate_committed_episode_rejected(self):
        self.segment(1300, 1, 10)
        self.segment(1301, 10, 11)
        with self.assertRaises(AssertionError):
            recovery.committed_progress('model', 6100)

    def test_gap_rejected(self):
        self.segment(1300, 1, 10)
        self.segment(1301, 12, 12)
        with self.assertRaises(AssertionError):
            recovery.committed_progress('model', 6100)

    def test_changed_seed_rejected(self):
        self.segment(1300, 1, 10)
        with self.assertRaises(AssertionError):
            recovery.committed_progress('model', 16100)


if __name__ == '__main__':
    unittest.main()
