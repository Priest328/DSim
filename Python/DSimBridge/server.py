"""Local test policy server. Run with: uv run --with websockets==17.3 server.py"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from policies.random_policy import RandomPolicy
from protocol import VERSION, SCHEMA_VERSION, ProtocolError, action_request, decode, episode_message, error, response, transition

LOG = logging.getLogger("dsim.bridge")


async def handle(websocket, policy: RandomPolicy) -> None:
    try:
        await _handle_messages(websocket, policy)
    except ConnectionClosed as exc:
        LOG.info("client disconnected: %s", exc)


async def _handle_messages(websocket, policy: RandomPolicy) -> None:
    acknowledged = False
    seen: dict[tuple[int, int, int, int], dict] = {}
    completed: set[tuple[int, int, int, int]] = set()
    active_episode: tuple[int, int, int] | None = None
    async for raw in websocket:
        message = None
        try:
            message = decode(raw)
            kind = message["type"]
            if kind == "hello":
                acknowledged = True
                await websocket.send(json.dumps({"type": "hello_ack", "protocol_version": VERSION, "schema_version": SCHEMA_VERSION}))
                continue
            if not acknowledged:
                raise ProtocolError("hello_required")
            if kind == "episode_start":
                key = episode_message(message, "episode_start")
                if active_episode is not None:
                    raise ProtocolError("episode_already_active")
                active_episode = key[:3]
                seen.clear()
                completed.clear()
                policy.begin_episode(active_episode)
                LOG.info("episode_start %s", active_episode)
            elif kind == "action_request":
                key, allowed = action_request(message)
                if key[:3] != active_episode:
                    raise ProtocolError("inactive_episode")
                if key[3] > 0 and (key[0], key[1], key[2], key[3] - 1) not in completed:
                    raise ProtocolError("missing_previous_transition")
                if key not in seen:
                    seen[key] = response(message, policy.choose(allowed, key[3]))
                await websocket.send(json.dumps(seen[key]))
                LOG.info("action %s -> %s observation=%s", key, seen[key]["action"]["name"], message["observation"])
            elif kind == "transition":
                key = transition(message)
                if key[:3] != active_episode or key not in seen:
                    raise ProtocolError("unexpected_transition")
                if key not in completed:
                    completed.add(key)
                    policy.on_transition(message)
                    LOG.info("transition %s reward=%s action=%s", key, message["reward"], message["action"])
            elif kind == "episode_end":
                key = episode_message(message, "episode_end")
                if key[:3] != active_episode:
                    raise ProtocolError("inactive_episode")
                policy.end_episode(message)
                LOG.info("episode_end %s reason=%s reward=%s", key[:3], message.get("finish_reason"), message.get("total_reward"))
                active_episode = None
            elif kind == "error":
                LOG.warning("UE error: %s", message)
            else:
                raise ProtocolError("unknown_type")
        except ProtocolError as exc:
            await websocket.send(json.dumps(error(str(exc), message)))
            LOG.warning("protocol error: %s", exc)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--deterministic", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    async with serve(lambda ws: handle(ws, RandomPolicy(args.deterministic)), args.host, args.port):
        LOG.info("listening on ws://%s:%d", args.host, args.port)
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
