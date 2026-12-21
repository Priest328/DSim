"""Exercise the Gym adapter against a minimal Unreal-side WebSocket peer."""
import asyncio
import json
import socket
import threading
import unittest

from websockets.asyncio.client import connect

from gym_env import DSimGymEnv, DSimBridgeError, FEATURES, SCALES, FEATURES_V2, SCALES_V2


class GymEnvTests(unittest.TestCase):
    def test_v2_reset_and_observation_validation(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = DSimGymEnv(port=port, timeout=5, observation_version=2)
        errors = []
        observation = [1.2, 0.1, -0.07, 0.02, 0, 0, 1, 0.1, -0.2,
                       (0.1**2 + 0.2**2)**0.5, 1, (0.07**2 + 0.02**2)**0.5, 0]

        async def unreal():
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type": "hello", "protocol_version": 1}))
                await ws.recv()
                base = {"protocol_version": 1, "schema_version": 2, "run_id": 42,
                        "pair_index": 0, "episode_id": 1, "step_index": 0}
                await ws.send(json.dumps({**base, "type": "episode_start",
                                          "observation_features": FEATURES_V2,
                                          "observation_scales": SCALES_V2,
                                          "reward_schema_version": 2}))
                assert json.loads(await ws.recv())["schema_version"] == 2
                await ws.send(json.dumps({**base, "type": "action_request",
                                          "observation": observation, "feature_names": FEATURES_V2,
                                          "allowed_actions": [1, 2, 3]}))
                assert json.loads(await ws.recv())["schema_version"] == 2
                await ws.send(json.dumps({**base, "type": "transition",
                                          "observation": observation, "next_observation": observation,
                                          "action": {"kind": "discrete", "value": 1}, "reward": 1.0,
                                          "cover_reached": True,
                                          "terminated": True, "truncated": False, "aborted": False}))
                await ws.send(json.dumps({**base, "type": "episode_end",
                                          "finish_reason": "GoalReached", "total_reward": 1.0,
                                          "unassigned_reward": 0.0, "aborted": False}))

        def run_peer():
            try:
                asyncio.run(unreal())
            except BaseException as exc:
                errors.append(exc)

        peer = threading.Thread(target=run_peer)
        peer.start()
        try:
            initial, info = env.reset()
            self.assertEqual((initial.shape, info["schema_version"]), ((13,), 2))
            self.assertEqual(info["reward_schema_version"], 2)
            self.assertTrue(env.observation_space.contains(initial))
            result = env.step(0)
            self.assertEqual((result[1], result[2], result[3]), (1.0, True, False))
            self.assertTrue(result[4]["cover_reached"])
            with self.assertRaises(DSimBridgeError):
                env._observation(observation[:9] + [float("nan")] + observation[10:])
            with self.assertRaises(DSimBridgeError):
                env._observation(observation[:11] + [float("inf")] + observation[12:])
            with self.assertRaises(DSimBridgeError):
                env._observation(observation[:9] + [0.0] + observation[10:])
        finally:
            env.close()
            peer.join(timeout=5)
        if errors:
            raise errors[0]

    def test_terminal_before_action_is_applied(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = DSimGymEnv(port=port, timeout=5)
        errors = []

        async def unreal():
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type": "hello", "protocol_version": 1}))
                await ws.recv()
                base = {"protocol_version": 1, "schema_version": 1, "run_id": 21,
                        "pair_index": 0, "episode_id": 1, "step_index": 0}
                await ws.send(json.dumps({**base, "type": "episode_start",
                                          "observation_features": FEATURES,
                                          "observation_scales": SCALES}))
                assert json.loads(await ws.recv())["type"] == "reset_request"
                observation = [0.0] * 6 + [1.0]
                await ws.send(json.dumps({**base, "type": "action_request",
                                          "observation": observation,
                                          "feature_names": FEATURES,
                                          "allowed_actions": [1, 2, 3]}))
                assert json.loads(await ws.recv())["action"]["value"] == 1
                await ws.send(json.dumps({**base, "type": "episode_end",
                                          "finish_reason": "BotKilledByDrone", "total_reward": -1.0,
                                          "unassigned_reward": -1.0, "action_count": 0,
                                          "aborted": False}))

        def run_peer():
            try:
                asyncio.run(unreal())
            except BaseException as exc:
                errors.append(exc)

        peer = threading.Thread(target=run_peer)
        peer.start()
        try:
            initial, _ = env.reset()
            final, reward, terminated, truncated, info = env.step(0)
            self.assertEqual(final.tolist(), initial.tolist())
            self.assertEqual((reward, terminated, truncated), (-1.0, True, False))
            self.assertFalse(info["action_executed"])
            self.assertEqual(info["episode_length"], 0)
        finally:
            env.close()
            peer.join(timeout=5)
        if errors:
            raise errors[0]

    def test_two_episodes_and_reward_accounting(self):
        self._two_episodes_and_reward_accounting(False)

    def test_natural_timeout_is_terminal_for_finite_horizon_ppo(self):
        self._two_episodes_and_reward_accounting(True)

    def _two_episodes_and_reward_accounting(self, natural_timeout_terminal):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        env = DSimGymEnv(port=port, timeout=5, natural_timeout_terminal=natural_timeout_terminal)
        errors = []

        async def unreal():
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({"type": "hello", "protocol_version": 1}))
                assert json.loads(await ws.recv())["type"] == "hello_ack"
                for episode in (1, 2):
                    base = {"protocol_version": 1, "schema_version": 1, "run_id": 20,
                            "pair_index": 0, "episode_id": episode, "step_index": 0}
                    if episode == 2:
                        reset = json.loads(await ws.recv())
                        assert reset["type"] == "reset_request"
                        assert reset["episode_id"] == episode
                    await ws.send(json.dumps({**base, "type": "episode_start",
                                              "observation_features": FEATURES,
                                              "observation_scales": SCALES,
                                              "terminal_rewards": {"goal_reached": 1.0}}))
                    if episode == 1:
                        reset = json.loads(await ws.recv())
                        assert reset["type"] == "reset_request"
                        assert reset["episode_id"] == episode
                    observation = [0.1] * 6 + [1.0]
                    await ws.send(json.dumps({**base, "type": "action_request",
                                              "observation": observation,
                                              "feature_names": FEATURES,
                                              "allowed_actions": [1, 2, 3]}))
                    action = json.loads(await ws.recv())
                    assert action["action"]["value"] == episode
                    await ws.send(json.dumps({**base, "type": "transition",
                                              "observation": observation,
                                              "next_observation": [0.2] * 6 + [1.0],
                                              "action": action["action"], "reward": 0.25,
                                              "terminated": episode == 1,
                                              "truncated": episode == 2, "aborted": False}))
                    await ws.send(json.dumps({**base, "type": "episode_end",
                                              "finish_reason": "GoalReached" if episode == 1 else "Timeout",
                                              "total_reward": 1.25, "unassigned_reward": 1.0,
                                              "aborted": False}))

        def run_peer():
            try:
                asyncio.run(unreal())
            except BaseException as exc:
                errors.append(exc)

        peer = threading.Thread(target=run_peer)
        peer.start()
        try:
            for episode in (1, 2):
                observation, info = env.reset()
                self.assertEqual(observation.shape, (7,))
                self.assertEqual(info["episode_id"], episode)
                _, reward, terminated, truncated, info = env.step(episode - 1)
                self.assertAlmostEqual(reward, 1.25)
                self.assertEqual((terminated, truncated),
                                 (True, False) if natural_timeout_terminal else (episode == 1, episode == 2))
                self.assertEqual(info["episode_length"], 1)
                with self.assertRaises(DSimBridgeError):
                    env.step(0)
        finally:
            env.close()
            peer.join(timeout=5)
        self.assertFalse(peer.is_alive())
        if errors:
            raise errors[0]


if __name__ == "__main__":
    unittest.main()
