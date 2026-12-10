"""Blender smoke test. Runs only when the BLENDER env var points at a Blender executable:
  BLENDER="/path/to/blender" python -m unittest tests.test_blender
"""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLENDER = os.environ.get("BLENDER")
AUDIT = ROOT / "plugins/blender/skills/blender-scene-audit/scripts/scene_audit.py"
EXPORT = ROOT / "plugins/blender/skills/blender-export-to-engine/scripts/export_for_engine.py"
COLLIDERS = ROOT / "plugins/blender/skills/blender-collision-from-mesh/scripts/make_colliders.py"


def run_blender(*args: str) -> str:
    r = subprocess.run([BLENDER, "-b", "--factory-startup", *args], capture_output=True, text=True, timeout=300)
    return r.stdout + r.stderr


def between(text: str, begin: str, end: str) -> dict:
    return json.loads(text.split(begin, 1)[1].split(end, 1)[0])


@unittest.skipUnless(BLENDER, "set BLENDER=/path/to/blender to run")
class BlenderSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.blend = cls.tmp / "broken.blend"
        run_blender("--python", str(ROOT / "tests/blender/make_scene.py"), "--", str(cls.blend))
        assert cls.blend.exists(), "test scene was not created"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_audit_finds_planted_problems(self):
        out = run_blender(str(self.blend), "--python", str(AUDIT), "--", "--max-tris", "10")
        rep = between(out, "AUDIT_JSON_BEGIN", "AUDIT_JSON_END")
        by_obj = {o["name"]: {i["code"] for i in o["issues"]} for o in rep["objects"]}
        self.assertIn("unapplied_scale", by_obj["Crate"])
        self.assertTrue({"negative_scale", "no_uv", "ngons", "dup_name"} <= by_obj["Pillar.001"])
        self.assertIn("armature_name", by_obj["Armature"])
        self.assertIn("missing_texture", {i["code"] for i in rep["scene_issues"]})
        self.assertEqual(rep["totals"]["meshes"], 2)

    def test_export_every_engine(self):
        for engine in ("godot", "gltf", "unity", "unreal"):
            with self.subTest(engine=engine):
                target = self.tmp / "out" / f"model_{engine}"
                out = run_blender(str(self.blend), "--python", str(EXPORT), "--", "--engine", engine, "--out", str(target))
                rep = between(out, "EXPORT_JSON_BEGIN", "EXPORT_JSON_END")
                self.assertTrue(rep["ok"])
                self.assertGreater(rep["bytes"], 0)
                self.assertEqual(rep["skipped_options"], [])


def glb_nodes(path: Path) -> dict:
    """{node name: [child names]} from a .glb file's JSON chunk."""
    data = path.read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    nodes = json.loads(data[20:20 + size])["nodes"]
    return {n["name"]: [nodes[c]["name"] for c in n.get("children", [])] for n in nodes}


def fbx_model_names(path: Path) -> set:
    """Model node names in a binary FBX ("name\\x00\\x01Model")."""
    return {m.decode() for m in re.findall(rb"([\w.-]+)\x00\x01Model", path.read_bytes())}


@unittest.skipUnless(BLENDER, "set BLENDER=/path/to/blender to run")
class BlenderCollidersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.blend = cls.tmp / "props.blend"
        run_blender("--python", str(ROOT / "tests/blender/make_collider_scene.py"), "--", str(cls.blend))
        assert cls.blend.exists(), "collider test scene was not created"
        cls.reports = {}
        for engine, ext in (("unreal", ".fbx"), ("unity", ".fbx"), ("godot", ".glb")):
            out = cls.tmp / f"props_{engine}{ext}"
            text = run_blender(str(cls.blend), "--python", str(ROOT / "tests/blender/collider_pipeline.py"),
                               "--", engine, str(out))
            cls.reports[engine] = (between(text, "PIPELINE_JSON_BEGIN", "PIPELINE_JSON_END"), out)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_every_hull_is_convex_and_small(self):
        for engine, (reps, _) in self.reports.items():
            for step in ("convex", "parts", "box", "groups"):
                with self.subTest(engine=engine, step=step):
                    self.assertTrue(reps[step]["ok"], reps[step])
                    for c in reps[step]["created"]:
                        self.assertTrue(c["convex"], c)
                        self.assertLessEqual(c["verts"], 64, c)
            rock = next(c for c in reps["convex"]["created"] if c["source"] == "SM_Rock")
            self.assertGreater(rock["reduced_from_verts"], 64)

    def test_shapes_and_refusals(self):
        reps, _ = self.reports["unreal"]
        self.assertEqual([c["name"] for c in reps["parts"]["created"]], [f"UCX_SM_Table_0{i}" for i in range(5)])
        self.assertEqual([s["object"] for s in reps["convex"]["skipped"]], ["SM_Floor"])  # flat: no hull
        self.assertEqual([c["name"] for c in reps["box"]["created"]], ["UBX_SM_Floor_00"])
        self.assertTrue(any("thickness" in w for w in reps["box"]["warnings"]))
        self.assertEqual(reps["again"]["created"], [])
        self.assertIn("already has colliders", reps["again"]["skipped"][0]["reason"])
        self.assertEqual(sorted(c["part"] for c in reps["groups"]["created"]), ["leg_0", "top"])

    def test_unreal_and_unity_fbx_carry_the_names(self):
        for engine in ("unreal", "unity"):
            with self.subTest(engine=engine):
                reps, out = self.reports[engine]
                self.assertTrue(reps["export"]["ok"])
                names = {n for n in fbx_model_names(out) if n.startswith(("UCX_", "UBX_"))}
                # --replace with two vertex groups removed the five loose-part hulls.
                self.assertEqual(names, {"UCX_SM_Crate_00", "UCX_SM_Rock_00", "UBX_SM_Floor_00",
                                         "UCX_SM_Table_00", "UCX_SM_Table_01"})

    def test_godot_glb_has_colliders_under_their_mesh(self):
        reps, out = self.reports["godot"]
        self.assertTrue(reps["export"]["ok"])
        nodes = glb_nodes(out)
        self.assertEqual(nodes["SM_Crate"], ["SM_Crate-convcolonly"])
        self.assertEqual(nodes["SM_Floor"], ["SM_Floor-convcolonly"])
        self.assertEqual(sorted(nodes["SM_Table"]), ["SM_Table_00-convcolonly", "SM_Table_01-convcolonly"])
        self.assertNotIn("Barrel.001-convcolonly", nodes)  # not asked for

    def test_cli_warns_about_names_and_saves(self):
        saved = self.tmp / "cli.blend"
        out = run_blender(str(self.blend), "--python", str(COLLIDERS), "--", "--engine", "unreal",
                          "--objects", "Barrel.001", "Marker", "--save-as", str(saved))
        rep = between(out, "COLLIDERS_JSON_BEGIN", "COLLIDERS_JSON_END")
        self.assertEqual([c["name"] for c in rep["created"]], ["UCX_Barrel.001_00"])
        self.assertTrue(any("letters, digits and _" in w for w in rep["warnings"]))
        self.assertIn("not a mesh", rep["skipped"][0]["reason"])
        self.assertTrue(saved.exists())
        out = run_blender(str(self.blend), "--python", str(COLLIDERS), "--", "--engine", "godot",
                          "--objects", "Nope")
        self.assertFalse(between(out, "COLLIDERS_JSON_BEGIN", "COLLIDERS_JSON_END")["ok"])


if __name__ == "__main__":
    unittest.main()
