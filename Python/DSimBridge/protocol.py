"""DSim bridge protocol v1. All IDs are explicit to reject stale replies."""
from __future__ import annotations

import json
from typing import Any

VERSION = 1
SCHEMA_VERSION = 1
SUPPORTED_SCHEMAS = (1, 2)
ACTIONS = {1: "TowardGoal", 2: "TowardCover", 3: "RandomMove"}
REQUIRED_IDS = ("run_id", "pair_index", "episode_id", "step_index")


class ProtocolError(ValueError):
    pass


def decode(raw: str) -> dict[str, Any]:
    try:
        message = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise ProtocolError("invalid_json") from exc
    if not isinstance(message, dict) or not isinstance(message.get("type"), str):
        raise ProtocolError("invalid_message")
    if type(message.get("protocol_version")) is not int or message["protocol_version"] != VERSION:
        raise ProtocolError("unsupported_protocol_version")
    return message


def ids(message: dict[str, Any]) -> tuple[int, int, int, int]:
    values = []
    for key in REQUIRED_IDS:
        value = message.get(key)
        if type(value) is not int or value < 0:
            raise ProtocolError(f"invalid_{key}")
        values.append(value)
    return tuple(values)


def action_request(message: dict[str, Any]) -> tuple[tuple[int, int, int, int], list[int]]:
    if message.get("type") != "action_request":
        raise ProtocolError("unexpected_type")
    key = ids(message)
    if type(message.get("schema_version")) is not int or message["schema_version"] not in SUPPORTED_SCHEMAS:
        raise ProtocolError("unsupported_schema_version")
    observation = message.get("observation")
    allowed = message.get("allowed_actions")
    if not isinstance(observation, list) or not observation or any(
        type(value) not in (int, float) or not -1e8 < value < 1e8 for value in observation
    ):
        raise ProtocolError("invalid_observation")
    if not isinstance(allowed, list) or not allowed or any(type(value) is not int or value not in ACTIONS for value in allowed):
        raise ProtocolError("invalid_allowed_actions")
    if len(set(allowed)) != len(allowed):
        raise ProtocolError("duplicate_allowed_action")
    return key, allowed


def episode_message(message: dict[str, Any], expected_type: str) -> tuple[int, int, int, int]:
    if message.get("type") != expected_type:
        raise ProtocolError("unexpected_type")
    if type(message.get("schema_version")) is not int or message["schema_version"] not in SUPPORTED_SCHEMAS:
        raise ProtocolError("unsupported_schema_version")
    return ids(message)


def transition(message: dict[str, Any]) -> tuple[int, int, int, int]:
    key = episode_message(message, "transition")
    if type(message.get("reward")) not in (int, float) or not -1e8 < message["reward"] < 1e8:
        raise ProtocolError("invalid_reward")
    if any(type(message.get(field)) is not bool for field in ("terminated", "truncated", "aborted")):
        raise ProtocolError("invalid_transition_flags")
    if "cover_reached" in message and type(message["cover_reached"]) is not bool:
        raise ProtocolError("invalid_cover_reached")
    for field in ("observation", "next_observation"):
        values = message.get(field)
        if not isinstance(values, list) or not values or any(
            type(value) not in (int, float) or not -1e8 < value < 1e8 for value in values
        ):
            raise ProtocolError(f"invalid_{field}")
    action = message.get("action")
    if not isinstance(action, dict) or action.get("kind") != "discrete" or type(action.get("value")) not in (int, float) or action["value"] not in ACTIONS:
        raise ProtocolError("invalid_action")
    return key


def episode_end(message: dict[str, Any]) -> tuple[int, int, int, int]:
    key = episode_message(message, "episode_end")
    if type(message.get("total_reward")) not in (int, float) or not -1e12 < message["total_reward"] < 1e12:
        raise ProtocolError("invalid_total_reward")
    if not isinstance(message.get("finish_reason"), str) or not message["finish_reason"]:
        raise ProtocolError("invalid_finish_reason")
    if type(message.get("aborted")) is not bool:
        raise ProtocolError("invalid_aborted")
    return key


def response(message: dict[str, Any], value: int) -> dict[str, Any]:
    if value not in ACTIONS:
        raise ProtocolError("invalid_action")
    return {"type": "action_response", "protocol_version": VERSION,
            "schema_version": message["schema_version"],
            **{name: message[name] for name in REQUIRED_IDS},
            "action": {"kind": "discrete", "value": value, "name": ACTIONS[value]}}


def error(code: str, message: dict[str, Any] | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"type": "error", "protocol_version": VERSION, "code": code}
    if message:
        result.update({key: message[key] for key in REQUIRED_IDS if key in message})
    return result
