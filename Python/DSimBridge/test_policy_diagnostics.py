import unittest
from policy_diagnostics import audit_trace
from gym_env import GYM_TO_DSIM_ACTION


class PolicyDiagnosticsTests(unittest.TestCase):
    def test_unavailable_cover_and_repeated_bonus_are_visible(self):
        obs=[0.0]*13
        events=[dict(event='reset',observation=obs,info={'episode_id':1})]
        for _ in range(2):
            events.append(dict(event='step',observation=obs,action=1,reward=.1,terminated=False,truncated=False,
                               info={'episode_id':1,'cover_reached':True,'action_executed':True}))
        result=audit_trace(events)
        self.assertEqual(result['cover_selected_while_unavailable'],2)
        self.assertEqual(result['repeated_cover_events'],1)
        self.assertEqual(result['valid_executed_steps'],2)
        self.assertAlmostEqual(result['mean_reward_without_cover_bonus'],0)

    def test_unexecuted_terminal_reward_is_not_an_action(self):
        obs=[0.0]*13
        result=audit_trace([dict(event='step',observation=obs,action=0,reward=-1,terminated=True,
                                info={'episode_id':1,'action_executed':False,'finish_reason':'BotKilledByDrone'})])
        self.assertEqual(result['valid_executed_steps'],0)
        self.assertEqual(result['unexecuted_messages'],1)
        self.assertEqual(result['episode_rewards'][1],-1)
        self.assertEqual(result['terminal_counts']['BotKilledByDrone'],1)

    def test_invalid_observation_and_legacy_action_mapping(self):
        for obs in ([0]*7,[float('nan')]*13):
            self.assertTrue(audit_trace([dict(event='reset',observation=obs)])['errors'])
        self.assertEqual([GYM_TO_DSIM_ACTION[i] for i in range(3)],[1,2,3])


if __name__=='__main__':unittest.main()
