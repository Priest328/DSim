"""Local test policy server. Run with: uv run --with websockets==17.3 server.py"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging

from websockets.asyncio.server import serve

from policies.random_policy import RandomPolicy
from protocol import VERSION, ProtocolError, action_request, decode, error, ids, response

LOG = logging.getLogger("dsim.bridge")


async def handle(websocket, policy: RandomPolicy) -> None:
    acknowledged = False
    seen: dict[tuple[int, int, int, int], dict] = {}
    async for raw in websocket:
        message = None
        try:
            message = decode(raw)
            kind = message["type"]
            if kind == "hello":
                acknowledged = True
                await websocket.send(json.dumps({"type": "hello_ack", "protocol_version": VERSION}))
                continue
            if not acknowledged:
                raise ProtocolError("hello_required")
            if kind == "episode_start":
                key = ids(message)
                seen = {k: v for k, v in seen.items() if k[:3] != key[:3]}
                LOG.info("episode_start %s", key[:3])
            elif kind == "action_request":
                key, allowed = action_request(message)
                if key not in seen:
                    seen[key] = response(message, policy.choose(allowed, key[3]))
                await websocket.send(json.dumps(seen[key]))
                LOG.info("action %s -> %s observation=%s", key, seen[key]["action"]["name"], message["observation"])
            elif kind == "transition":
                LOG.info("transition %s reward=%s action=%s", ids(message), message.get("reward"), message.get("action"))
            elif kind == "episode_end":
                LOG.info("episode_end %s reason=%s reward=%s", ids(message)[:3], message.get("finish_reason"), message.get("total_reward"))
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
    policy = RandomPolicy(args.deterministic)
    async with serve(lambda ws: handle(ws, policy), args.host, args.port):
        LOG.info("listening on ws://%s:%d", args.host, args.port)
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
