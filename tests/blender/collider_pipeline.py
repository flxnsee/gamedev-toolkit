"""Collider smoke test driver: makes every shape of collider through the live-Blender API, then
exports with export_for_engine.py, the way an agent would through MCP.
blender -b props.blend --python collider_pipeline.py -- <engine> <export path>
Prints the reports between PIPELINE_JSON_BEGIN and PIPELINE_JSON_END.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "plugins/blender/skills"
engine, out = sys.argv[sys.argv.index("--") + 1:][:2]

ns: dict = {"__name__": "collider_pipeline"}
exec((SKILLS / "blender-collision-from-mesh/scripts/make_colliders.py").read_text(encoding="utf-8"), ns)
exec((SKILLS / "blender-export-to-engine/scripts/export_for_engine.py").read_text(encoding="utf-8"), ns)

reports = {
    "convex": ns["make_colliders"](engine=engine, shape="convex", objects=["SM_Crate", "SM_Rock", "SM_Floor"]),
    "parts": ns["make_colliders"](engine=engine, shape="parts", objects=["SM_Table"]),
    "box": ns["make_colliders"](engine=engine, shape="box", objects=["SM_Floor"]),
    "again": ns["make_colliders"](engine=engine, shape="convex", objects=["SM_Crate"]),
    "groups": ns["make_colliders"](engine=engine, shape="parts", objects=["SM_Table"], parts_by="groups",
                                   replace=True),
}
preset = {"unreal": "unreal", "unity": "unity", "godot": "godot"}[engine]
reports["export"] = ns["export"](engine=preset, out=out)
print("PIPELINE_JSON_BEGIN")
print(json.dumps(reports, indent=1))
print("PIPELINE_JSON_END")
