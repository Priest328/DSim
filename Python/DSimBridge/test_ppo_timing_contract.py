import csv
import tempfile
import unittest
from pathlib import Path

from ppo_timing_contract import audit


class PPOClockContractTests(unittest.TestCase):
    def test_timer_clock_and_unmatched_pause(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ledger, summary = root/'ledger.csv', root/'episode.csv'
            with ledger.open('w',newline='',encoding='utf-8') as file:
                writer=csv.writer(file)
                writer.writerow(('event','timer_elapsed_seconds','active_world_seconds'))
                writer.writerow(('pause','0','0'))
                writer.writerow(('resume','0','0'))
                writer.writerow(('terminal','64.983333333','67.2168'))
            with summary.open('w',newline='',encoding='utf-8') as file:
                writer=csv.writer(file)
                writer.writerow(('RunId','FinishReason','EpisodeDuration'))
                writer.writerow((1,'EDSimEpisodeFinishReason::Timeout','65.0'))
            result=audit(ledger,summary)
            self.assertEqual((result['pauses'],result['resumes']), (1,1))
            self.assertAlmostEqual(result['active_timer_seconds'],65.0)
            with ledger.open('w',newline='',encoding='utf-8') as file:
                writer=csv.writer(file)
                writer.writerow(('event','timer_elapsed_seconds','active_world_seconds'))
                writer.writerow(('pause','0','0'))
                writer.writerow(('terminal','64.983333333','67.2168'))
            with self.assertRaisesRegex(ValueError,'unmatched'):
                audit(ledger,summary)


if __name__=='__main__': unittest.main()
