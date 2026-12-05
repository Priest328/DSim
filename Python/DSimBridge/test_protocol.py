import json
import unittest

from policies.random_policy import RandomPolicy
from protocol import ProtocolError, action_request, decode, episode_end, response, transition


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.request = {"type": "action_request", "protocol_version": 1, "run_id": 5,
                        "schema_version": 1,
                        "pair_index": 0, "episode_id": 2, "step_index": 3,
                        "observation": [0.1, 0.0], "allowed_actions": [1, 2, 3]}

    def test_round_trip(self):
        message = decode(json.dumps(self.request))
        key, allowed = action_request(message)
        self.assertEqual(key, (5, 0, 2, 3))
        answer = response(message, RandomPolicy(deterministic=True).choose(allowed, key[3]))
        self.assertEqual(answer["action"]["value"], 1)
        self.assertEqual(answer["episode_id"], 2)
        v2 = {**message, "schema_version": 2, "observation": [0.0] * 13}
        self.assertEqual(response(v2, 1)["schema_version"], 2)
        self.assertEqual(action_request(v2)[0], key)

    def test_rejects_invalid_inputs(self):
        for raw in ("{", "[]", json.dumps({**self.request, "protocol_version": 2})):
            with self.assertRaises(ProtocolError):
                decode(raw)
        for key, value in (("allowed_actions", [0]), ("allowed_actions", [1, 1]),
                           ("observation", [float("nan")]), ("episode_id", True)):
            with self.subTest(key=key, value=value), self.assertRaises(ProtocolError):
                action_request({**self.request, key: value})

    def test_transition_validation(self):
        message = {**self.request, "type": "transition", "reward": 0.5,
                   "terminated": False, "truncated": False, "aborted": False,
                   "observation": [0.1], "next_observation": [0.2],
                   "action": {"kind": "discrete", "value": 1}}
        self.assertEqual(transition(message), (5, 0, 2, 3))
        for field, value in (("reward", float("nan")), ("terminated", 1),
                             ("action", {"kind": "discrete", "value": 0}), ("cover_reached", 1)):
            with self.subTest(field=field), self.assertRaises(ProtocolError):
                transition({**message, field: value})

    def test_episode_end_validation(self):
        message = {**self.request, "type": "episode_end", "total_reward": 0.4,
                   "finish_reason": "GoalReached", "aborted": False}
        self.assertEqual(episode_end(message), (5, 0, 2, 3))
        with self.assertRaises(ProtocolError):
            episode_end({**message, "aborted": "false"})


if __name__ == "__main__":
    unittest.main()
