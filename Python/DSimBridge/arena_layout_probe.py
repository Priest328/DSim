"""Read-only map diagnostics run by Unreal's Python script commandlet.

After all training/evaluation UE processes have stopped, run:
  uv run --with-requirements Python/DSimBridge/requirements.txt python Python/DSimBridge/arena_layout_audit.py
This reports actor locations and enabled PairConfig flags where exposed, but does NOT
certify collision/nav equivalence and never creates parallel_runtime_gate.json.
"""
import json
from pathlib import Path
import unreal

MAP = "/Game/Maps/L_TestMap"
unreal.EditorLevelLibrary.load_level(MAP)
actors = list(unreal.EditorLevelLibrary.get_all_level_actors())


def name(obj):
    try:
        return obj.get_name()
    except Exception:
        return str(obj)


def prop(obj, candidates):
    for key in candidates:
        try:
            value = obj.get_editor_property(key)
            if value is not None:
                return value, key
        except Exception:
            pass
    return None, None


def loc(actor):
    try:
        v = actor.get_actor_location()
        return [round(float(v.x), 3), round(float(v.y), 3), round(float(v.z), 3)]
    except Exception:
        return None


def field(obj, keys):
    value, key = prop(obj, keys)
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return name(value) if hasattr(value, "get_name") else str(value)


records = []
for actor in actors:
    records.append({
        "name": name(actor),
        "class": name(actor.get_class()),
        "location_cm": loc(actor),
    })

managers = []
for actor in actors:
    if "simmanager" not in name(actor).lower() and "simulationmanager" not in name(actor.get_class()).lower():
        continue
    manager = {"name": name(actor), "class": name(actor.get_class()), "location_cm": loc(actor)}
    configs, prop_name = prop(actor, ("pair_configs", "pairconfigs", "pairs", "agent_pairs", "simulation_pairs"))
    manager["pair_property"] = prop_name
    manager["pairs"] = []
    if configs is not None:
        try:
            for i, pair in enumerate(configs):
                manager["pairs"].append({
                    "index": i,
                    "enabled": field(pair, ("enabled", "is_enabled", "b_enabled", "b_is_enabled")),
                    "arena_id": field(pair, ("arena_id", "arenaid")),
                    "output_name": field(pair, ("output_name", "outputname")),
                    "bot_actor": field(pair, ("bot", "bot_actor", "bot_pawn", "bot_character")),
                    "drone_actor": field(pair, ("drone", "drone_actor", "drone_pawn")),
                    "algorithm_config": field(pair, ("algorithm_config", "config", "rl_config")),
                })
        except Exception as exc:
            manager["pair_inspection_error"] = repr(exc)
    managers.append(manager)

output = {
    "map": MAP,
    "actor_count": len(actors),
    "managers": managers,
    "actors": records,
    "NOT_CERTIFIED": "Read-only actor/pair snapshot. Collision, navigation, geometry equality and concurrent execution still require runtime verification."
}
path = Path(unreal.Paths.project_saved_dir()) / "ThesisFinalResults" / "arena_layout_runtime_audit.json"
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
unreal.log("[DSimAudit] Wrote %s; managers=%s; actors=%s" % (str(path), len(managers), len(actors)))
