"""One-pair Gymnasium adapter. Unreal is the WebSocket client and keeps ticking."""
from __future__ import annotations

import asyncio
import json
import queue
import threading
from typing import Any

import gymnasium as gym
import numpy as np
from gymnasium import spaces
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from protocol import VERSION, SCHEMA_VERSION, ProtocolError, action_request, decode, episode_end, episode_message, transition

FEATURES = ("goal_dx", "goal_dy", "drone_dx", "drone_dy", "velocity_x", "velocity_y", "drone_valid")
SCALES = (10000.0, 10000.0, 10000.0, 10000.0, 1000.0, 1000.0, 1.0)
FEATURES_V2 = FEATURES + ("cover_dx", "cover_dy", "cover_distance", "cover_available",
                          "drone_distance", "cover_between")
SCALES_V2 = SCALES + (10000.0, 10000.0, 10000.0, 1.0, 10000.0, 1.0)
GYM_TO_DSIM_ACTION = (1, 2, 3)


class DSimBridgeError(RuntimeError):
    """Transport, protocol, or aborted-episode error; never an RL terminal result."""


class DSimGymEnv(gym.Env[np.ndarray, int]):
    metadata = {"render_modes": []}

    def __init__(self, host: str = "127.0.0.1", port: int = 8765, timeout: float = 120.0,
                 observation_version: int = 1, natural_timeout_terminal: bool = False):
        super().__init__()
        if observation_version not in (1, 2):
            raise ValueError("observation_version must be 1 or 2")
        self.observation_version = observation_version
        self.natural_timeout_terminal = natural_timeout_terminal
        self.features = FEATURES if observation_version == 1 else FEATURES_V2
        self.scales = SCALES if observation_version == 1 else SCALES_V2
        self.action_space = spaces.Discrete(3)
        low = [-np.inf] * len(self.features)
        high = [np.inf] * len(self.features)
        for flag_index in ((6,) if observation_version == 1 else (6, 10, 12)):
            low[flag_index], high[flag_index] = 0.0, 1.0
        if observation_version == 2:
            low[9], low[11] = 0.0, 0.0
        self.observation_space = spaces.Box(
            low=np.array(low, dtype=np.float32),
            high=np.array(high, dtype=np.float32),
            dtype=np.float32,
        )
        self.timeout = timeout
        self._host, self._port = host, port
        self._events: queue.Queue[dict[str, Any]] = queue.Queue()
        self._ready = threading.Event()
        self._loop = asyncio.new_event_loop()
        self._server = None
        self._socket = None
        self._start_error: BaseException | None = None
        self._thread = threading.Thread(target=self._serve, name="DSimGymWebSocket", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            raise DSimBridgeError("WebSocket server did not start")
        if self._start_error:
            raise DSimBridgeError(f"WebSocket server failed: {self._start_error}") from self._start_error
        self._run_id: int | None = None
        self._pair_index: int | None = None
        self._episode_id: int | None = None
        self._request: dict[str, Any] | None = None
        self._done = True
        self._episode_reward = 0.0
        self._episode_steps = 0
        self.terminal_rewards: dict[str, float] = {}
        self.reward_schema_version = 1

    def _serve(self) -> None:
        asyncio.set_event_loop(self._loop)

        async def start() -> None:
            self._server = await serve(self._handle, self._host, self._port)

        try:
            self._loop.run_until_complete(start())
        except BaseException as exc:
            self._start_error = exc
            self._ready.set()
            return
        self._ready.set()
        self._loop.run_forever()
        self._loop.close()

    async def _handle(self, websocket) -> None:
        if self._socket is not None:
            await websocket.close(code=1008, reason="one Unreal pair only")
            return
        self._socket = websocket
        self._events.put({"type": "connected"})
        try:
            async for raw in websocket:
                try:
                    message = decode(raw)
                except ProtocolError as exc:
                    self._events.put({"type": "bridge_error", "code": str(exc)})
                    await websocket.close(code=1002, reason=str(exc))
                    return
                if message["type"] == "hello":
                    await websocket.send(json.dumps({"type": "hello_ack", "protocol_version": VERSION,
                                                     "schema_version": SCHEMA_VERSION}))
                else:
                    self._events.put(message)
        except ConnectionClosed:
            pass
        finally:
            self._socket = None
            self._events.put({"type": "disconnected"})

    def _send(self, message: dict[str, Any]) -> None:
        if self._socket is None:
            raise DSimBridgeError("Unreal WebSocket is disconnected")
        future = asyncio.run_coroutine_threadsafe(self._socket.send(json.dumps(message)), self._loop)
        try:
            future.result(timeout=self.timeout)
        except Exception as exc:
            raise DSimBridgeError(f"WebSocket send failed: {exc}") from exc

    def _next(self) -> dict[str, Any]:
        try:
            message = self._events.get(timeout=self.timeout)
        except queue.Empty as exc:
            raise DSimBridgeError("Timed out waiting for Unreal") from exc
        if message["type"] in ("disconnected", "bridge_error", "error"):
            raise DSimBridgeError(f"Unreal bridge error: {message.get('code', message['type'])}")
        return message

    def _wait(self, kind: str, expected: tuple[int, int, int] | None = None,
              allow_episode_end: bool = False) -> dict[str, Any]:
        while True:
            message = self._next()
            if message["type"] == "connected":
                continue
            if message["type"] == "episode_end" and kind == "episode_start":
                # reset() may have interrupted a previous episode.
                episode_end(message)
                continue
            if message["type"] != kind and not (allow_episode_end and message["type"] == "episode_end"):
                raise DSimBridgeError(f"Expected {kind}, got {message['type']}")
            if message["type"] == "episode_end":
                key = episode_end(message)
            elif kind == "action_request":
                key, allowed = action_request(message)
                if allowed != [1, 2, 3]:
                    raise DSimBridgeError(f"Unexpected action spec: {allowed}")
            elif kind == "transition":
                key = transition(message)
            elif kind == "episode_end":
                key = episode_end(message)
            else:
                key = episode_message(message, kind)
            if message["schema_version"] != self.observation_version:
                raise DSimBridgeError("Unreal observation version differs from Gym adapter")
            if expected is not None and key[:3] != expected:
                raise DSimBridgeError(f"Episode ID mismatch: expected {expected}, got {key[:3]}")
            return message

    def _observation(self, values: Any) -> np.ndarray:
        result = np.asarray(values, dtype=np.float32)
        if result.shape != (len(self.features),) or not np.isfinite(result).all() or not self.observation_space.contains(result):
            raise DSimBridgeError(f"Invalid observation: {values}")
        if self.observation_version == 2:
            if any(result[index] not in (0.0, 1.0) for index in (6, 10, 12)):
                raise DSimBridgeError("Invalid observation flag")
            if result[10] == 0 and np.any(result[[7, 8, 9, 12]] != 0):
                raise DSimBridgeError("Unavailable cover must have zero cover features")
            if result[10] == 1 and not np.isclose(result[9], np.hypot(result[7], result[8]), atol=1e-3):
                raise DSimBridgeError("Cover distance differs from relative position")
            if not np.isclose(result[11], np.hypot(result[2], result[3]), atol=1e-3):
                raise DSimBridgeError("Drone distance differs from relative position")
        return result

    def reset(self, *, seed: int | None = None, options: dict[str, Any] | None = None):
        super().reset(seed=seed)
        if seed is not None:
            self.action_space.seed(seed)
        options = options or {}
        if self._run_id is None:
            start = self._wait("episode_start")
            key = episode_message(start, "episode_start")
            self._run_id, self._pair_index, self._episode_id = key[:3]
            desired_run, desired_episode = self._run_id, self._episode_id
            if "run_id" in options and options["run_id"] != desired_run:
                raise DSimBridgeError("First reset must use the active Unreal RunId")
            self._send({"type": "reset_request", "protocol_version": VERSION,
                        "schema_version": self.observation_version, "run_id": desired_run,
                        "pair_index": self._pair_index, "episode_id": desired_episode, "step_index": 0})
        else:
            desired_run = options.get("run_id", self._run_id)
            if type(desired_run) is not int or desired_run < self._run_id:
                raise DSimBridgeError("run_id must be an integer not lower than the active RunId")
            desired_episode = self._episode_id + 1 if desired_run == self._run_id else 1
            self._send({"type": "reset_request", "protocol_version": VERSION,
                        "schema_version": self.observation_version, "run_id": desired_run,
                        "pair_index": self._pair_index, "episode_id": desired_episode, "step_index": 0})
            start = self._wait("episode_start", (desired_run, self._pair_index, desired_episode))
        self._run_id, self._episode_id = desired_run, desired_episode
        if start.get("observation_features") != list(self.features) or start.get("observation_scales") != list(self.scales):
            raise DSimBridgeError("Unreal observation schema does not match Gym adapter")
        self.terminal_rewards = dict(start.get("terminal_rewards", {}))
        self.reward_schema_version = int(start.get("reward_schema_version", 1))
        self._request = self._wait("action_request", (desired_run, self._pair_index, desired_episode))
        if self._request.get("feature_names") != list(self.features):
            raise DSimBridgeError("Action request feature order mismatch")
        if self._request["step_index"] != 0:
            raise DSimBridgeError("Episode did not start at step 0")
        self._episode_reward = 0.0
        self._episode_steps = 0
        self._done = False
        return self._observation(self._request["observation"]), self._info()

    def _info(self) -> dict[str, Any]:
        return {"run_id": self._run_id, "pair_index": self._pair_index,
                "episode_id": self._episode_id, "schema_version": self.observation_version,
                "reward_schema_version": self.reward_schema_version}

    def step(self, action: int):
        if self._done or self._request is None:
            raise DSimBridgeError("Call reset() before step()")
        if not self.action_space.contains(action):
            raise ValueError(f"Action must be 0, 1, or 2; got {action}")
        request = self._request
        key = (self._run_id, self._pair_index, self._episode_id, request["step_index"])
        self._send({"type": "action_response", "protocol_version": VERSION,
                    "schema_version": self.observation_version,
                    **{name: request[name] for name in ("run_id", "pair_index", "episode_id", "step_index")},
                    "action": {"kind": "discrete", "value": GYM_TO_DSIM_ACTION[int(action)]}})
        result = self._wait("transition", key[:3], allow_episode_end=True)
        if result["type"] == "episode_end":
            # Unreal may finish while the reply is in flight, before BT accepts it.
            if result.get("action_count") != self._episode_steps or result["aborted"]:
                raise DSimBridgeError("Episode ended without a matching executed-action count")
            reason = result["finish_reason"].split("::")[-1]
            terminated = reason in ("GoalReached", "BotKilledByDrone", "DroneCrashed") or (
                self.natural_timeout_terminal and reason == "Timeout")
            truncated = not self.natural_timeout_terminal and reason == "Timeout"
            if not (terminated or truncated):
                raise DSimBridgeError(f"Unexpected finish reason: {reason}")
            reward = float(result.get("unassigned_reward", 0.0))
            if not np.isfinite(reward) or not np.isclose(
                self._episode_reward + reward, float(result["total_reward"]), atol=1e-3
            ):
                raise DSimBridgeError("Early episode end rewards do not reconcile")
            self._episode_reward += reward
            self._request = None
            self._done = True
            info = self._info()
            info.update(finish_reason=reason, unassigned_reward=reward,
                        total_reward=float(result["total_reward"]),
                        episode_length=self._episode_steps, action_executed=False,
                        terminal_rewards=self.terminal_rewards)
            return self._observation(request["observation"]), reward, terminated, truncated, info
        if result["step_index"] != key[3]:
            raise DSimBridgeError("Transition step ID differs from action request")
        if result["action"]["value"] != GYM_TO_DSIM_ACTION[int(action)]:
            raise DSimBridgeError("Executed action differs from requested action")
        if not np.array_equal(self._observation(result["observation"]),
                              self._observation(request["observation"])):
            raise DSimBridgeError("StartObservation differs from action_request observation")
        observation = self._observation(result["next_observation"])
        reward = float(result["reward"])
        terminated, truncated = result["terminated"], result["truncated"]
        if result["aborted"]:
            raise DSimBridgeError("Unreal aborted the transition")
        info = self._info()
        info["cover_reached"] = bool(result.get("cover_reached", False))
        info['action_executed'] = True
        if self.observation_version == 2:
            available=bool(self._observation(request['observation'])[10])
            info['cover_available_at_action']=available
            info['selected_action_available']=int(action)!=1 or available
        self._episode_steps += 1
        if terminated or truncated:
            end = self._wait("episode_end", key[:3])
            if end["aborted"]:
                raise DSimBridgeError("Unreal aborted the episode")
            reason = end["finish_reason"].split("::")[-1]
            if (reason == "Timeout") != bool(truncated) or (
                reason in ("GoalReached", "BotKilledByDrone", "DroneCrashed")) != bool(terminated):
                raise DSimBridgeError(f"Inconsistent finish reason: {reason}")
            if self.natural_timeout_terminal and reason == "Timeout":
                terminated, truncated = True, False
            unassigned = float(end.get("unassigned_reward", 0.0))
            if not np.isfinite(unassigned):
                raise DSimBridgeError("Invalid unassigned reward")
            reward += unassigned
            info.update(finish_reason=reason, unassigned_reward=unassigned,
                        total_reward=float(end["total_reward"]), episode_length=self._episode_steps,
                        terminal_rewards=self.terminal_rewards, action_executed=True)
            if not np.isclose(self._episode_reward + reward, float(end["total_reward"]), atol=1e-3):
                raise DSimBridgeError("Transition rewards do not reconcile with episode total")
            self._request = None
            self._done = True
        else:
            next_request = self._wait("action_request", key[:3])
            if next_request.get("feature_names") != list(self.features):
                raise DSimBridgeError("Action request feature order mismatch")
            if next_request["step_index"] != key[3] + 1 or not np.array_equal(
                observation, self._observation(next_request["observation"])
            ):
                raise DSimBridgeError("Next action_request differs from transition next_observation")
            self._request = next_request
        self._episode_reward += reward
        return observation, reward, terminated, truncated, info

    def close(self) -> None:
        if self._thread.is_alive():
            async def shutdown() -> None:
                if self._socket is not None:
                    await self._socket.close()
                if self._server is not None:
                    self._server.close()
                    await self._server.wait_closed()

            try:
                asyncio.run_coroutine_threadsafe(shutdown(), self._loop).result(timeout=5)
            finally:
                self._loop.call_soon_threadsafe(self._loop.stop)
                self._thread.join(timeout=5)
        super().close()
