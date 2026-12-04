"""Run inside Unreal Python commandlet to export actor placement read-only."""
import json
from pathlib import Path

import unreal

unreal.EditorLevelLibrary.load_level("/Game/Maps/L_TestMap")
records = []
for actor in unreal.EditorLevelLibrary.get_all_level_actors():
    name = actor.get_name()
    klass = actor.get_class().get_name()
    tags = [str(tag) for tag in actor.get_editor_property("tags")]
    location = actor.get_actor_location()
    records.append({"name": name, "class": klass, "tags": tags,
                    "location": [location.x, location.y, location.z]})
path = Path(unreal.Paths.project_saved_dir()) / "scene_audit.json"
path.write_text(json.dumps(records, indent=2), encoding="utf-8")
unreal.log(f"DSim scene audit wrote {len(records)} actors to {path}")
