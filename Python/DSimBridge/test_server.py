"""Socket-level bridge test with two episodes on one connection."""
import asyncio
import json
import unittest

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from policies.random_policy import RandomPolicy
from server import handle


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_episodes_and_duplicate_request(self):
        policy = RandomPolicy(deterministic=True)
        async with serve(lambda ws: handle(ws, policy), "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type": "hello", "protocol_version": 1}))
                ack = json.loads(await ws.recv())
                self.assertEqual(ack["type"], "hello_ack")
                for episode in (1, 2):
                    base = {"protocol_version": 1, "schema_version": 1, "run_id": 9,
                            "pair_index": 0, "episode_id": episode, "step_index": 0}
                    await ws.send(json.dumps({**base, "type": "episode_start"}))
                    request = {**base, "type": "action_request", "observation": [0.1] * 7,
                               "allowed_actions": [1, 2, 3]}
                    await ws.send(json.dumps(request))
                    first = json.loads(await ws.recv())
                    self.assertEqual(first["action"]["value"], 1)
                    await ws.send(json.dumps(request))
                    self.assertEqual(json.loads(await ws.recv()), first)
                    await ws.send(json.dumps({**base, "type": "transition", "reward": 0.4,
                                              "action": {"kind": "discrete", "value": 1},
                                              "observation": [0.1] * 7, "next_observation": [0.2] * 7,
                                              "terminated": True, "truncated": False, "aborted": False}))
                    await ws.send(json.dumps({**base, "type": "episode_end", "total_reward": 0.4,
                                              "finish_reason": "GoalReached", "aborted": False}))
                    # A second request for an ended episode must be rejected.
                    await ws.send(json.dumps(request))
                    self.assertEqual(json.loads(await ws.recv())["code"], "inactive_episode")
                await asyncio.sleep(0.01)
        self.assertEqual(len(policy.episode_ends), 2)


if __name__ == "__main__":
    unittest.main()
