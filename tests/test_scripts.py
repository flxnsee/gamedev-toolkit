"""Tests for the deterministic gamedev-toolkit scripts. Run: python -m unittest discover tests"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).resolve().parent / "fixtures"


def load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclasses resolve annotations through sys.modules
    spec.loader.exec_module(mod)
    return mod


godot_lint = load("plugins/godot/skills/godot-project-lint/scripts/godot_lint.py", "godot_lint")
unity_check = load("plugins/unity/skills/unity-project-hygiene/scripts/unity_meta_check.py", "unity_check")
asmdef_graph = load("plugins/unity/skills/unity-asmdef-graph/scripts/asmdef_graph.py", "asmdef_graph")
loc_check = load("plugins/core/skills/game-localization/scripts/loc_check.py", "loc_check")
steam_check = load("plugins/core/skills/steam-release-checklist/scripts/steam_check.py", "steam_check")
luau_lint = load("plugins/roblox/skills/roblox-luau-lint/scripts/luau_lint.py", "luau_lint")
ue_check = load("plugins/unreal/skills/unreal-project-hygiene/scripts/ue_project_check.py", "ue_check")
gen_repo = load("plugins/core/skills/game-repo-setup/scripts/gen_repo_files.py", "gen_repo")
validator = load("tools/validate_skills.py", "validator")


def codes(report, key="findings"):
    return [(f["code"], f.get("file") or f.get("path"), f.get("line")) for f in report[key]]


class GodotLintTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rep = godot_lint.lint_project(FIX / "godot4_project")
        cls.found = codes(cls.rep)

    def has(self, code, file, line=None):
        return any(c == code and f == file and (line is None or l == line) for c, f, l in self.found)

    def test_detects_godot4(self):
        self.assertEqual(self.rep["godot_major"], 4)

    def test_godot3_syntax(self):
        for code, line in [("gd3-class", 1), ("gd3-export", 3), ("gd3-onready", 4), ("gd3-setget", 5),
                           ("gd3-connect", 11), ("gd3-tween-node", 12), ("gd3-instance", 13),
                           ("gd3-move-and-slide", 17), ("gd3-yield", 18), ("gd3-rect", 20)]:
            self.assertTrue(self.has(code, "scripts/player.gd", line), f"{code} at line {line}")

    def test_godot3_class_renames_report_exact_replacements(self):
        expected = [
            (1, "KinematicBody2D", "CharacterBody2D"),
            (31, "Sprite", "Sprite2D"),
            (32, "AnimatedSprite", "AnimatedSprite2D"),
            (33, "ViewportContainer", "SubViewportContainer"),
            (34, "Listener", "AudioListener3D"),
            (35, "Listener2D", "AudioListener2D"),
            (36, "NavigationMeshInstance", "NavigationRegion3D"),
            (37, "NavigationPolygonInstance", "NavigationRegion2D"),
            (38, "VisibilityEnabler2D", "VisibleOnScreenEnabler2D"),
            (39, "SoftBody", "SoftBody3D"),
            (40, "VehicleBody", "VehicleBody3D"),
            (41, "ARVRController", "XRController3D"),
        ]
        findings = [
            (f["line"], f["message"]) for f in self.rep["findings"]
            if f["code"] == "gd3-class" and f["file"] == "scripts/player.gd"
        ]
        self.assertEqual(findings, [
            (line, f"`{old}` is a Godot 3 class. Godot 4 name: `{new}`.")
            for line, old, new in expected
        ])

    def test_reports_every_renamed_function_on_a_line(self):
        funcs = [l for c, f, l in self.found if c == "gd3-func" and f == "scripts/player.gd"]
        self.assertEqual(funcs, [19, 19])

    def test_godot3_named_colors_report_exact_replacements(self):
        findings = [f for f in self.rep["findings"] if f["code"] == "gd3-color"]
        expected = [
            ("red", "RED"),
            ("white", "WHITE"),
            ("palegreen", "PALE_GREEN"),
            ("cornflower", "CORNFLOWER_BLUE"),
        ]
        self.assertEqual(len(findings), len(expected))
        for finding, (old, new) in zip(findings, expected):
            with self.subTest(color=old):
                self.assertEqual(finding["severity"], "error")
                self.assertEqual((finding["file"], finding["line"]), ("scripts/player.gd", 23))
                self.assertIn(f"`Color.{old}`", finding["message"])
                self.assertIn(f"`Color.{new}`", finding["message"])

    def test_godot3_named_colors_distinguish_node_shorthand_from_constants(self):
        cases = [
            ("return [$Color.red, %Color.white, $HUD/Color.red, Color.red]", ["red"]),
            ('return [$ Color . red, % Color . white, $ /root / % Color.red, Color.white]', ["white"]),
            ('return [$"HUD #1" / Color.red, %HUD / Color.white, Color.red]', ["red"]),
            ("return %Color.red if ready else %Color.white", []),
            ("if not %Color.red or %Color.white: pass", []),
            ("return [$HUD.Color.red, (%HUD).Color.white, $HUD.red, Color.white]", ["white"]),
            ("return [number/Color.red.r, number % Color.white.r8]", ["red", "white"]),
            ('return [$HUD.value / Color.red.r, "%s"%Color.white]', ["red", "white"]),
            ("return [values[-1]%Color.white.r8, ($HUD.value) / Color.red.r]", ["white", "red"]),
            ("return %Color.red.value % Color.white.r8", ["white"]),
            ('return "%s" % %Color.white', []),
            ("return [$क्ष/Color.red, क्ष % Color.white.r8]", ["white"]),
            (
                "func check(value):\n"
                "    match value:\n"
                "        _ when %Color.red and Color.white.a > 0:\n"
                "            return true\n"
                "    return false",
                ["white"],
            ),
            ("func check(when):\n    return when % Color.white.r8", ["white"]),
            ("func check(obj):\n    return obj.when % Color.white.r8", ["white"]),
            ("func check(obj):\n    return obj.match % Color.white.r8", ["white"]),
            (
                "func check():\n"
                '    var cafe\u0301Color = {"red": true}\n'
                "    return [cafe\u0301Color.red, Color.red]",
                ["red"],
            ),
            ("return [Color.red\u0301, Color.red]", ["red"]),
        ]
        with tempfile.TemporaryDirectory() as workspace:
            script = Path(workspace) / "player.gd"
            for source, expected in cases:
                with self.subTest(source=source):
                    script.write_text(source + "\n", encoding="utf-8")
                    findings = []
                    godot_lint.lint_gdscript(script, script.name, findings)
                    self.assertEqual(
                        [f.message.split("`")[1] for f in findings if f.code == "gd3-color"],
                        [f"Color.{name}" for name in expected],
                    )

    def test_comments_and_strings_ignored(self):
        self.assertFalse(any(f == "scripts/player.gd" and l in (7, 8) for _, f, l in self.found))

    def test_clean_godot4_script_has_no_findings(self):
        self.assertFalse(any(f == "scripts/game_state.gd" for _, f, _ in self.found))

    def test_addons_skipped_by_default(self):
        self.assertFalse(any(f.startswith("addons/") for _, f, _ in self.found))
        rep = godot_lint.lint_project(FIX / "godot4_project", include_addons=True)
        self.assertTrue(any(f["file"].startswith("addons/") for f in rep["findings"]))

    def test_resource_paths(self):
        self.assertTrue(self.has("missing-resource", "project.godot"))
        self.assertTrue(self.has("missing-resource", "scenes/main.tscn", 6))
        self.assertTrue(self.has("missing-resource", "scripts/player.gd", 13))
        self.assertTrue(self.has("path-case", "scenes/main.tscn", 4))
        self.assertTrue(self.has("stale-path", "scenes/main.tscn", 5))
        # existing, correctly cased references are not reported
        self.assertFalse(self.has("missing-resource", "scenes/main.tscn", 3))
        self.assertFalse(any(f == "scripts/player.gd" and l == 14 for _, f, l in self.found))

    def test_github_format(self):
        # Invoke the CLI from a checkout with a nested project, as in the CI template.
        project = FIX / "godot4_project"
        with tempfile.TemporaryDirectory() as workspace:
            game = Path(workspace) / "game,%"
            shutil.copytree(project, game)
            result = subprocess.run(
                [sys.executable, godot_lint.__file__, game.name, "--format", "github", "--max", "1"],
                cwd=workspace, env={**os.environ, "GITHUB_WORKSPACE": workspace},
                capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(self.rep["findings"]))
        self.assertTrue(any(line.startswith("::error file=game%2C%25/scripts/player.gd,line=18,title=gd3-yield::")
                            for line in lines))
        self.assertTrue(any(line.startswith("::warning file=game%2C%25/scenes/main.tscn,line=5,title=stale-path::")
                            for line in lines))

    def test_annotation_escaping_and_file_level_notice(self):
        finding = {"severity": "info", "code": "note:a,b", "file": "report,%0A:log",
                   "line": 0, "message": "first: 50%, done\r\nsecond"}
        self.assertEqual(
            godot_lint.github_annotation(Path("."), finding),
            "::notice file=report%2C%250A%3Alog,title=note%3Aa%2Cb::first: 50%25, done%0D%0Asecond",
        )

    def test_explicit_formats_match_existing_outputs(self):
        def output(*options):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(godot_lint.main([str(FIX / "godot4_project"), *options]), 1)
            return out.getvalue()

        self.assertEqual(output("--format", "json"), output("--json"))
        self.assertEqual(output("--format", "text"), output())

    def test_cli_exit_codes(self):
        self.assertEqual(godot_lint.main([str(FIX / "godot4_project"), "--json"]), 1)
        self.assertEqual(godot_lint.main([str(FIX)]), 2)


class UnityCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rep = unity_check.check(FIX / "unity_project")
        cls.found = {(f["code"], f["path"]) for f in cls.rep["findings"]}

    def test_version(self):
        self.assertEqual(self.rep["unity_version"], "6000.2.10f1")

    def test_meta_problems(self):
        self.assertIn(("missing-meta", "Assets/Textures"), self.found)
        self.assertIn(("missing-meta", "Assets/Textures/hero.png"), self.found)
        self.assertIn(("orphan-meta", "Assets/Scripts/Deleted.cs.meta"), self.found)
        self.assertTrue(any(c == "duplicate-guid" for c, _ in self.found))

    def test_hidden_entries_ignored(self):
        self.assertFalse(any("Docs~" in p or ".DS_Store" in p for _, p in self.found))

    def test_serialization(self):
        self.assertIn(("binary-asset", "Assets/Scenes/Main.unity"), self.found)
        self.assertIn(("serialization-not-text", "ProjectSettings/EditorSettings.asset"), self.found)

    def test_not_unity(self):
        self.assertEqual(unity_check.main([str(FIX / "godot4_project")]), 2)

    def test_gitignore_with_case_classes(self):
        # Unity's own .gitignore template writes /[Ll]ibrary/, which does ignore Library/
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            (proj / "Assets").mkdir()
            (proj / "ProjectSettings").mkdir()
            (proj / ".gitignore").write_text("/[Ll]ibrary/\n/[Tt]emp/\n")
            found = {f["code"] for f in unity_check.check(proj)["findings"]}
            self.assertNotIn("gitignore-library", found)
            (proj / ".gitignore").write_text("/[Tt]emp/\n")
            found = {f["code"] for f in unity_check.check(proj)["findings"]}
            self.assertIn("gitignore-library", found)

    def test_github_format(self):
        # Invoke the CLI from a checkout with a nested project, as in a CI workflow.
        with tempfile.TemporaryDirectory() as workspace:
            game = Path(workspace) / "game,%"
            shutil.copytree(FIX / "unity_project", game)
            result = subprocess.run(
                [sys.executable, unity_check.__file__, game.name, "--format", "github", "--max", "1"],
                cwd=workspace, env={**os.environ, "GITHUB_WORKSPACE": workspace}, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(self.rep["findings"]))
        self.assertTrue(any(line.startswith("::error file=game%2C%25/Assets/Textures/hero.png,title=missing-meta::")
                            for line in lines))
        self.assertTrue(any(line.startswith("::warning file=game%2C%25/Assets/Scripts/Deleted.cs.meta,"
                                            "title=orphan-meta::") for line in lines))

    def test_annotation_paths_and_escaping(self):
        workspace = Path("/w").resolve()
        project = workspace / "game"

        def path(code, p):
            return unity_check.annotation_path(project, {"code": code, "path": p}, workspace)

        self.assertEqual(path("missing-meta", "Assets/a.png"), "game/Assets/a.png")
        self.assertEqual(path("gitignore-meta", str(workspace / ".gitignore")), ".gitignore")  # absolute path
        self.assertEqual(path("generated-tracked", "Library, Temp"), "game")
        self.assertEqual(unity_check.annotation_path(project, {"code": "x", "path": "a"}, project / "sub"),
                         (project / "a").as_posix())
        finding = {"severity": "info", "code": "note:a,b", "message": "first: 50%, done\r\nsecond"}
        self.assertEqual(unity_check.github_annotation("report,%0A:log", finding),
                         "::notice file=report%2C%250A%3Alog,title=note%3Aa%2Cb::first: 50%25, done%0D%0Asecond")

    def test_explicit_formats_match_existing_outputs(self):
        def output(*options):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(unity_check.main([str(FIX / "unity_project"), *options]), 1)
            return out.getvalue()

        self.assertEqual(output("--format", "json"), output("--json"))
        self.assertEqual(output("--format", "text"), output())


class AsmdefGraphTest(unittest.TestCase):
    PROJECT = FIX / "unity_asmdef_project"

    @classmethod
    def setUpClass(cls):
        cls.rep = asmdef_graph.check(cls.PROJECT)
        cls.found = codes(cls.rep)

    def has(self, code, path, line=None):
        return any(c == code and p == path and (line is None or l == line) for c, p, l in self.found)

    def severity(self, code, path):
        return next(f["severity"] for f in self.rep["findings"] if f["code"] == code and f["path"] == path)

    def test_assembly_kinds_and_owners(self):
        asm = {a["name"]: a for a in self.rep["assemblies"]}
        self.assertEqual(asm["Game.Tools.Editor"]["kind"], "editor")
        self.assertEqual(asm["Game.Tests"]["kind"], "test")
        self.assertEqual(asm["Game.Mobile"]["kind"], "runtime")
        self.assertEqual(asm["Game.Core"]["references"], [])
        # Shared/ joins Game.Core through an .asmref with a GUID reference
        self.assertGreaterEqual(asm["Game.Core"]["scripts"], 2)
        self.assertEqual(asm["Assembly-CSharp-Editor"]["scripts"], 1)
        self.assertEqual(asm["Assembly-CSharp-firstpass"]["scripts"], 1)
        self.assertEqual(asm["Assembly-CSharp"]["scripts"], 2)  # Bootstrap.cs + Bad/Thing.cs (invalid asmdef)

    def test_graph_problems(self):
        self.assertTrue(self.has("cycle", "Assets/Game/AI/Game.AI.asmdef"))
        self.assertEqual(self.rep["cycles"], [["Game.AI", "Game.Combat", "Game.AI"]])
        self.assertTrue(self.has("editor-only-reference", "Assets/Game/Gameplay/Game.Gameplay.asmdef"))
        self.assertTrue(self.has("editor-only-reference", "Assets/Game/Combat/Game.Combat.asmdef"))  # -> test assembly
        self.assertTrue(self.has("platform-mismatch", "Assets/Game/Gameplay/Game.Gameplay.asmdef"))
        self.assertTrue(self.has("references-predefined", "Assets/Game/UI/Game.UI.asmdef"))

    def test_file_problems(self):
        self.assertTrue(self.has("duplicate-name", "Assets/Game/Core/Game.Core.asmdef"))
        self.assertTrue(self.has("multiple-asmdef", "Assets/Game/UI"))
        self.assertTrue(self.has("invalid-asmdef", "Assets/Bad/Bad.asmdef"))
        self.assertTrue(self.has("platform-conflict", "Assets/Game/UI/Game.UI.asmdef"))
        self.assertTrue(self.has("precompiled-ignored", "Assets/Game/UI/Game.UI.asmdef"))
        self.assertTrue(self.has("mixed-reference-form", "Assets/Game/Tools/Editor/Game.Tools.Editor.asmdef"))

    def test_unresolved_is_warning_without_package_cache(self):
        self.assertFalse(self.rep["package_cache"])
        for path in ("Assets/Broken/Broken.asmref", "Assets/Game/Tools/Editor/Game.Tools.Editor.asmdef",
                     "Assets/Game/Gameplay/Game.Gameplay.asmdef"):
            self.assertEqual(self.severity("unresolved-reference", path), "warning")

    def test_editor_code_in_player_builds(self):
        self.assertTrue(self.has("editor-api-in-player-code", "Assets/Game/Gameplay/Player.cs", 3))  # || DEVELOPMENT_BUILD
        self.assertTrue(self.has("editor-api-in-player-code", "Assets/Scripts/Bootstrap.cs", 7))
        self.assertTrue(self.has("editor-folder-in-runtime-assembly", "Assets/Game/Gameplay/Editor"))
        self.assertEqual(self.severity("editor-folder-in-runtime-assembly", "Assets/Game/Gameplay/Editor"), "error")
        # files inside that Editor folder are reported once, through the folder
        self.assertFalse(any(p.startswith("Assets/Game/Gameplay/Editor/") for _, p, _ in self.found))

    def test_clean_files_have_no_findings(self):
        clean = ("Assets/Game/Core/Health.cs", "Assets/Game/Core/Game.Core.asmdef", "Assets/Game/Shared",
                 "Assets/Game/Tests", "Assets/Game/Mobile", "Assets/Game/Tools/Editor/LevelTool.cs",
                 "Assets/Scripts/Editor", "Assets/Plugins")
        bad = [(c, p) for c, p, _ in self.found if p.startswith(clean) and c != "duplicate-name"]
        self.assertEqual(bad, [])

    def test_guard_expressions(self):
        imp = asmdef_graph.implies_editor
        for expr in ("UNITY_EDITOR", " (UNITY_EDITOR) ", "UNITY_EDITOR && DEBUG", "DEBUG && (UNITY_EDITOR)",
                     "UNITY_EDITOR_WIN", "(UNITY_EDITOR && A) || (UNITY_EDITOR && B)", "UNITY_EDITOR // comment"):
            self.assertTrue(imp(expr), expr)
        for expr in ("!UNITY_EDITOR", "UNITY_EDITOR || DEVELOPMENT_BUILD", "!(A || B)", "DEBUG",
                     "(UNITY_EDITOR) || (A)", "UNITY_EDITORX", ""):
            self.assertFalse(imp(expr), expr)
        src = "#if !UNITY_EDITOR\nint a;\n#elif DEBUG\nUnityEditor.A();\n#else\nUnityEditor.B();\n#endif\nvar s = @\"x\"\"UnityEditor\";\n"
        self.assertEqual(asmdef_graph.unguarded_editor_api(src), [4])

    def test_package_cache_resolves_and_escalates(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            proj = tmp / "proj"
            shutil.copytree(self.PROJECT, proj)
            tmp_asm = proj / "Library/PackageCache/com.unity.textmeshpro@3.0.6/Scripts/Runtime/Unity.TextMeshPro.asmdef"
            tmp_asm.parent.mkdir(parents=True)
            tmp_asm.write_text('{"name": "Unity.TextMeshPro", "references": []}')
            rep = asmdef_graph.check(proj)
            self.assertTrue(rep["package_cache"])
            self.assertEqual(rep["external"], ["Unity.TextMeshPro"])
            unresolved = [f for f in rep["findings"] if f["code"] == "unresolved-reference"]
            self.assertEqual(sorted(f["path"] for f in unresolved),
                             ["Assets/Broken/Broken.asmref", "Assets/Game/Tools/Editor/Game.Tools.Editor.asmdef"])
            self.assertTrue(all(f["severity"] == "error" for f in unresolved))
        finally:
            shutil.rmtree(tmp)

    def test_cli(self):
        self.assertEqual(asmdef_graph.main([str(self.PROJECT), "--json"]), 1)
        self.assertEqual(asmdef_graph.main([str(FIX / "godot4_project")]), 2)
        graph = asmdef_graph.render_graph(self.rep, "mermaid")
        self.assertIn("n_Game_Gameplay --> n_Game_Tools_Editor", graph)
        self.assertIn("class n_Game_AI cycle", graph)
        self.assertIn("n_Game_AI -> n_Game_Combat;", asmdef_graph.render_graph(self.rep, "dot"))

    def test_github_format(self):
        # Invoke the CLI from a checkout with a nested project, as in a CI workflow.
        with tempfile.TemporaryDirectory() as workspace:
            game = Path(workspace) / "game,%"
            shutil.copytree(self.PROJECT, game)
            result = subprocess.run(
                [sys.executable, asmdef_graph.__file__, game.name, "--format", "github", "--max", "1"],
                cwd=workspace, env={**os.environ, "GITHUB_WORKSPACE": workspace}, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(self.rep["findings"]))
        self.assertTrue(any(line.startswith("::error file=game%2C%25/Assets/Game/Gameplay/Player.cs,line=3,"
                                            "title=editor-api-in-player-code::") for line in lines))
        self.assertTrue(any(line.startswith("::error file=game%2C%25/Assets/Game/UI,title=multiple-asmdef::")
                            for line in lines))

    def test_annotation_escaping_and_project_level_notice(self):
        finding = {"severity": "info", "code": "note:a,b", "path": "report,%0A:log", "line": None,
                   "message": "first: 50%, done\r\nsecond"}
        self.assertEqual(
            asmdef_graph.github_annotation(Path("."), finding),
            "::notice file=report%2C%250A%3Alog,title=note%3Aa%2Cb::first: 50%25, done%0D%0Asecond",
        )
        predefined = {"severity": "error", "code": "cycle", "path": "", "line": None, "message": "m"}
        self.assertEqual(asmdef_graph.github_annotation(Path("game"), predefined), "::error file=game,title=cycle::m")

    def test_explicit_formats_match_existing_outputs(self):
        def output(*options):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(asmdef_graph.main([str(self.PROJECT), *options]), 1)
            return out.getvalue()

        self.assertEqual(output("--format", "json"), output("--json"))
        self.assertEqual(output("--format", "text"), output())
        self.assertEqual(output("--format", "github", "--graph", "dot"), output("--graph", "dot"))


class LocCheckTest(unittest.TestCase):
    LOC = FIX / "localization"
    UI = "godot_project/locale/ui.csv"
    DE = "godot_project/locale/de.po"
    FR = "godot_project/locale/fr.po"

    @classmethod
    def setUpClass(cls):
        cls.rep = loc_check.check([cls.LOC], code=cls.LOC / "godot_project")
        cls.found = [(f["code"], f["file"], f["line"], f["locale"]) for f in cls.rep["findings"]]

    def has(self, code, file, line=None, locale=None):
        return any(c == code and f == file and (line is None or l == line) and (locale is None or lo == locale)
                   for c, f, l, lo in self.found)

    def finding(self, code, file):
        return next(f for f in self.rep["findings"] if f["code"] == code and f["file"] == file)

    def test_tables_detected(self):
        fmts = {t["file"]: t["format"] for t in self.rep["tables"]}
        self.assertEqual(fmts, {
            self.UI: "godot-csv", self.DE: "po", self.FR: "po", "godot_project/locale/messages.pot": "pot",
            "unity/StringTable.csv": "unity-csv", "unreal/Content/Localization/Game/fr/Game.po": "po"})
        # data tables are skipped: items.csv is imported with "keep", data.csv has one language-like column
        self.assertFalse(any("items.csv" in f or "data.csv" in f for _, f, _, _ in self.found))
        unreal = next(t for t in self.rep["tables"] if t["file"].startswith("unreal/"))
        self.assertEqual(list(unreal["locales"]), ["fr"])  # locale from the folder name, no Language header

    def test_csv_structure(self):
        self.assertTrue(self.has("bad-locale", self.UI, 1))
        self.assertTrue(self.has("duplicate-key", self.UI, 9))
        self.assertTrue(self.has("empty-key", self.UI, 10))
        self.assertTrue(self.has("malformed-row", self.UI, 11))
        self.assertTrue(self.has("key-whitespace", self.UI, 12))
        self.assertTrue(self.has("not-utf8", "generic/excel_ansi.csv"))

    def test_placeholders(self):
        self.assertTrue(self.has("placeholder-mismatch", self.UI, 2, "de"))   # {nom} instead of {name}
        self.assertTrue(self.has("placeholder-mismatch", self.UI, 3, "de"))   # %s instead of %d
        self.assertTrue(self.has("placeholder-mismatch", self.UI, 4, "fr"))   # %s %d reordered
        self.assertTrue(self.has("placeholder-mismatch", "unity/StringTable.csv", 3, "ja"))  # smart string lost {count}
        self.assertTrue(self.has("placeholder-mismatch", "unreal/Content/Localization/Game/fr/Game.po", 8, "fr"))
        self.assertTrue(self.has("placeholder-mismatch", self.DE, 13, "de"))  # %s in an extra plural form
        # correct translations, French spacing and Unity smart-string plurals are fine
        self.assertFalse(self.has("placeholder-mismatch", self.UI, 2, "fr"))
        self.assertFalse(self.has("placeholder-mismatch", "unity/StringTable.csv", 3, "fr"))
        self.assertFalse(self.has("placeholder-mismatch", self.FR))           # fuzzy entries are not checked

    def test_text_warnings(self):
        self.assertTrue(self.has("tag-mismatch", self.UI, 5, "de"))
        self.assertTrue(self.has("tag-mismatch", "unity/StringTable.csv", 4, "fr"))
        self.assertFalse(self.has("tag-mismatch", "unreal/Content/Localization/Game/fr/Game.po"))  # <Bold>..</> intact
        self.assertTrue(self.has("whitespace-mismatch", self.UI, 7, "de"))
        self.assertFalse(self.has("whitespace-mismatch", self.UI, 7, "fr"))
        self.assertTrue(self.has("newline-mismatch", self.UI, 13, "de"))
        self.assertTrue(self.has("same-as-source", self.UI, 8, "fr"))
        self.assertFalse(self.has("same-as-source", "unity/StringTable.csv"))  # 'HP' + tags is too short to flag

    def test_coverage(self):
        self.assertTrue(self.has("missing-translation", self.UI, 8, "de"))
        self.assertTrue(self.has("missing-translation", self.DE, 9, "de"))
        self.assertTrue(self.has("fuzzy", self.FR, 20, "fr"))
        ui = next(t for t in self.rep["tables"] if t["file"] == self.UI)
        self.assertEqual(ui["locales"]["de"], {"translated": 8, "total": 9})
        self.assertEqual(self.finding("missing-translation", self.UI)["severity"], "warning")
        strict = loc_check.check([self.LOC], strict=True)
        self.assertTrue(all(f["severity"] == "error" for f in strict["findings"]
                            if f["code"] in ("missing-translation", "fuzzy", "outdated-po")))

    def test_po_rules(self):
        self.assertTrue(self.has("plural-count", self.DE, 13, "de"))
        self.assertTrue(self.has("duplicate-key", self.DE, 26))
        self.assertTrue(self.has("po-syntax", self.DE, 28))
        self.assertIn("New level", self.finding("outdated-po", self.FR)["message"])
        self.assertTrue(self.has("obsolete-entries", self.FR))
        self.assertFalse(self.has("outdated-po", self.DE))

    def test_godot_project(self):
        self.assertTrue(self.has("not-registered", self.DE))
        self.assertFalse(self.has("not-registered", self.FR))
        self.assertFalse(self.has("not-registered", self.UI))  # registered through ui.*.translation
        self.assertIn("gone.po", self.finding("registered-file-missing", "godot_project/project.godot")["message"])

    def test_code_scan(self):
        unknown = [(f["file"], f["line"], f["key"]) for f in self.rep["findings"] if f["code"] == "unknown-key"]
        self.assertEqual(unknown, [("godot_project/scripts/hud.gd", 8, "MISSING_KEY")])  # commented call ignored
        unused = self.finding("unused-keys", self.UI)["message"]
        self.assertIn("COINS", unused)
        self.assertNotIn("MENU_TITLE", unused)  # used as Label text in menu.tscn
        self.assertNotIn("QUIT", unused)        # tr(&"QUIT")
        self.assertFalse(self.has("unused-keys", "unity/StringTable.csv"))  # outside --code

    def test_explicit_non_table_and_cli(self):
        rep = loc_check.check([self.LOC / "godot_project/locale/items.csv"])
        self.assertEqual([f["code"] for f in rep["findings"]], ["not-a-table"])
        self.assertEqual(loc_check.main([str(self.LOC), "--json"]), 1)
        self.assertEqual(loc_check.main([str(FIX / "unity_project")]), 2)
        self.assertEqual(loc_check.main([str(self.LOC / "nope")]), 2)

    def test_github_format(self):
        # Invoke the CLI from a checkout with a nested locale folder, as in a CI workflow.
        with tempfile.TemporaryDirectory() as workspace:
            game = Path(workspace) / "game,%"
            shutil.copytree(self.LOC, game)
            result = subprocess.run(
                [sys.executable, loc_check.__file__, game.name, "--code", f"{game.name}/godot_project",
                 "--format", "github", "--max", "1"],
                cwd=workspace, env={**os.environ, "GITHUB_WORKSPACE": workspace},
                capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(self.rep["findings"]))
        self.assertIn("::error file=game%2C%25/godot_project/locale/ui.csv,line=2,title=placeholder-mismatch::"
                      "[de] HELLO - missing {name}; unknown {nom}", lines)
        self.assertIn("::warning file=game%2C%25/godot_project/locale/de.po,title=not-registered::"
                      "Not listed in Project Settings > Localization > Translations, so Godot never loads it.", lines)
        self.assertIn("::warning file=game%2C%25/godot_project/locale/ui.csv,line=8,title=missing-translation::"
                      "[de] 1 of 9 strings untranslated: MENU_TITLE", lines)

    def test_annotation_escaping_and_file_level_notice(self):
        finding = {"severity": "info", "code": "note:a,b", "file": "report,%0A:log", "line": None,
                   "locale": "fr", "key": "50%\nkey", "message": "first: 50%, done\r\nsecond"}
        self.assertEqual(
            loc_check.github_annotation(Path("."), finding),
            "::notice file=report%2C%250A%3Alog,title=note%3Aa%2Cb::[fr] 50%25%0Akey - first: 50%25, done%0D%0Asecond",
        )

    def test_explicit_formats_match_existing_outputs(self):
        def output(*options):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(loc_check.main([str(self.LOC), *options]), 1)
            return out.getvalue()

        self.assertEqual(output("--format", "json"), output("--json"))
        self.assertEqual(output("--format", "text"), output())

    def test_plural_forms_language(self):
        def po(lang, plural_forms):
            return (f'msgid ""\nmsgstr ""\n"Language: {lang}\\n"\n"Plural-Forms: {plural_forms}\\n"\n\n'
                    'msgid "%d coin"\nmsgid_plural "%d coins"\n'
                    + "".join(f'msgstr[{i}] "%d x{i}"\n' for i in range(int(plural_forms.split("=")[1].split(";")[0]))))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pl.po").write_text(po("pl", "nplurals=2; plural=(n != 1);"), encoding="utf-8")   # copied from German
            (root / "ru.po").write_text(po("ru", "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : 1);"), encoding="utf-8")
            (root / "ja.po").write_text(po("ja", "nplurals=2; plural=(n != 1);"), encoding="utf-8")   # should be 1
            (root / "pt_BR.po").write_text(po("pt_BR", "nplurals=2; plural=(n > 1);"), encoding="utf-8")
            (root / "ga.po").write_text(po("ga", "nplurals=3; plural=n==1 ? 0 : n==2 ? 1 : 2;"), encoding="utf-8")  # not in the table
            # CLDR's extra "many" form (1 000 000) is fine for French, Spanish ...; German has no such form
            (root / "fr.po").write_text(po("fr", "nplurals=3; plural=(n == 0 || n == 1) ? 0 : n != 0 && n % 1000000 == 0 ? 1 : 2;"),
                                        encoding="utf-8")
            (root / "es.po").write_text(po("es", "nplurals=3; plural=n == 1 ? 0 : n != 0 && n % 1000000 == 0 ? 1 : 2;"),
                                        encoding="utf-8")
            (root / "de.po").write_text(po("de", "nplurals=3; plural=n == 1 ? 0 : n != 0 && n % 1000000 == 0 ? 1 : 2;"),
                                        encoding="utf-8")
            rep = loc_check.check([root])
            hits = {(f["file"], f["line"]): f for f in rep["findings"] if f["code"] == "plural-forms-language"}
            self.assertEqual(set(hits), {("pl.po", 1), ("ja.po", 1), ("de.po", 1)})
            self.assertEqual(hits[("pl.po", 1)]["severity"], "warning")
            self.assertIn("nplurals=3; plural=(n==1 ? 0 : n%10>=2", hits[("pl.po", 1)]["message"])
            # the count matches the header, so plural-count stays quiet: only the language rule catches it
            self.assertFalse(any(f["code"] == "plural-count" for f in rep["findings"]))

    def test_length_ratio(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ui.csv").write_text(
                "keys,en,de,ja\n"
                "SAVE,Save your progress,Speichern Sie Ihren gesamten Spielfortschritt jetzt,進行状況を保存\n"
                "OK,OK,Einverstanden,了解\n"
                "MAP,Open the map now,Karte öffnen,今すぐ地図を開いてください\n"
                'JOINED,{player_name} joined the game,"<color=#ffcc00><b>{player_name}</b></color> ist beigetreten",'
                "{player_name}が参加した\n", encoding="utf-8")
            (root / "de.po").write_text(
                'msgid ""\nmsgstr ""\n"Language: de\\n"\n"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n\n'
                'msgid "One enemy defeated"\nmsgid_plural "{count} enemies were defeated"\n'
                'msgstr[0] "Ein Gegner wurde jetzt besiegt"\n'
                'msgstr[1] "{count} Gegner wurden in diesem Kampf endgültig besiegt"\n', encoding="utf-8")

            def hits(**kw):
                rep = loc_check.check([root], **kw)
                return {(f["file"], f["line"], f["locale"]): f for f in rep["findings"] if f["code"] == "length-ratio"}

            found = hits()
            self.assertEqual(set(found), {("ui.csv", 2, "de"), ("ui.csv", 4, "ja"), ("de.po", 6, "de")})
            self.assertEqual(found[("ui.csv", 2, "de")]["severity"], "info")
            self.assertIn("2.8x", found[("ui.csv", 2, "de")]["message"])        # 51 vs 18 columns
            self.assertIn("(26 vs 16 columns", found[("ui.csv", 4, "ja")]["message"])  # 13 CJK chars, 2 columns each
            # 'OK' is under the minimum width; {player_name} and <color>/<b> are not counted
            # form 0 is 30 columns: over 1.5x 'One enemy defeated' but not over the longer msgid_plural
            self.assertTrue(found[("de.po", 6, "de")]["message"].startswith("Plural form 1: "))
            self.assertEqual(set(hits(max_ratio=2.5)), {("ui.csv", 2, "de")})
            self.assertEqual(hits(max_ratio=0), {})

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(loc_check.main([str(root), "--json", "--max-ratio", "2.5"]), 0)
            rep = json.loads(out.getvalue())
            self.assertEqual([f["key"] for f in rep["findings"] if f["code"] == "length-ratio"], ["SAVE"])
            out = io.StringIO()
            with redirect_stdout(out):
                loc_check.main([str(root)])
            self.assertRegex(out.getvalue(), r"\[info\] length-ratio: ui\.csv:2 \[de\] SAVE - Translation is 2\.8x")


def fake_png(path: Path, w: int, h: int, ctype: int = 6, trns: bool = False) -> None:
    """A PNG header with only IHDR (and optional tRNS): enough for the dimension reader."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    body = chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0))
    if trns:
        body += chunk(b"tRNS", b"\x00\x00\x00\x00\x00\x00")
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + body + chunk(b"IEND", b""))


def fake_jpg(path: Path, w: int, h: int) -> None:
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, h, w, 3) + b"\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    path.write_bytes(b"\xff\xd8" + app0 + sof + b"\xff\xd9")


def fake_ico(path: Path, sizes) -> None:
    entries = b"".join(struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, 0, 0) for w, h in sizes)
    path.write_bytes(struct.pack("<HHH", 0, 1, len(sizes)) + entries)


class SteamCheckTest(unittest.TestCase):
    STEAM = FIX / "steam"

    @classmethod
    def setUpClass(cls):
        cls.rep = steam_check.check([cls.STEAM / "scripts"])
        cls.found = codes(cls.rep)

    def has(self, code, path=None, line=None, rep=None):
        found = codes(rep) if rep else self.found
        return any(c == code and (path is None or p == path) and (line is None or l == line) for c, p, l in found)

    def test_app_script(self):
        self.assertEqual([a["app_id"] for a in self.rep["apps"]], ["1000"])  # folder scan is not recursive
        self.assertTrue(self.has("setlive-default", "app_build_1000.vdf", 7))
        self.assertTrue(self.has("depot-script-missing", "app_build_1000.vdf", 19))
        self.assertTrue(self.has("mapping-matches-nothing", "depot_build_1001.vdf", 11))
        self.assertTrue(self.has("installscript-missing", "depot_build_1001.vdf", 18))
        self.assertEqual({d["id"]: d["files"] for d in self.rep["depots"]}, {"1001": 5, "1002": 2})

    def test_shipped_files(self):
        self.assertTrue(self.has("ships-steam-appid", "depot_build_1001.vdf"))
        self.assertTrue(self.has("ships-do-not-ship-folder", "depot_build_1001.vdf"))
        self.assertTrue(self.has("ships-junk", "depot_build_1001.vdf"))
        debug = next(f for f in self.rep["findings"] if f["code"] == "ships-debug-symbols")
        self.assertEqual(debug["depot"], "1002")       # MyGame.debug; MyGame.pdb is excluded in 1001
        self.assertIn("MyGame.debug", debug["message"])
        self.assertFalse(self.has("no-executable"))     # MyGame.exe and an ELF binary without extension

    def test_unmapped_files_respect_recursive_and_exclusions(self):
        unmapped = next(f for f in self.rep["findings"] if f["code"] == "unmapped-files")["message"]
        self.assertIn("linux/", unmapped)   # linux/data/game.pck: depot 1002 has no Recursive
        self.assertIn("stray/", unmapped)
        self.assertNotIn("windows/", unmapped)  # MyGame.pdb was excluded on purpose, not forgotten

    def test_exclusion_wildcards_span_folders(self):
        excluded = steam_check.excluded
        burst = "MyGame_BurstDebugInformation_DoNotShip/lib_burst_generated.txt"
        self.assertTrue(excluded(burst, ["*_DoNotShip*"]))
        self.assertTrue(excluded(burst, ["*_BurstDebugInformation_DoNotShip/*"]))
        self.assertTrue(excluded("Data/Mods/x/build.log", ["*.log"]))
        self.assertTrue(excluded("sub/steam_appid.txt", ["steam_appid.txt"]))  # a bare name matches in any folder
        self.assertFalse(excluded("Game_Data/Logs/output.txt", ["Logs"]))       # but doesn't exclude a folder
        self.assertFalse(excluded("Game_Data/level0", ["*.log"]))

    def test_clean_app(self):
        rep = steam_check.check([self.STEAM / "scripts/clean"])
        self.assertEqual(rep["findings"], [])
        self.assertEqual(rep["depots"][0]["files"], 2)  # Game.exe + data/a.pak, Game.pdb excluded
        self.assertEqual(steam_check.main([str(self.STEAM / "scripts/clean")]), 0)

    def test_depots_share_files(self):
        def depot(did, root, local="*"):
            return ('"DepotBuildConfig"\n{\n' f'\t"DepotID" "{did}"\n\t"ContentRoot" "{root}"\n'
                    f'\t"FileMapping"\n\t{{\n\t\t"LocalPath" "{local}"\n\t\t"DepotPath" "."\n\t\t"Recursive" "1"\n\t}}\n}}\n')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for plat, exe, magic in (("win", "Game.exe", b"MZ\x90\x00"), ("linux", "Game.x86_64", b"\x7fELF")):
                (root / "build" / plat / "data").mkdir(parents=True)
                (root / "build" / plat / exe).write_bytes(magic + b"game")
                (root / "build" / plat / "data" / "a.pak").write_text("pak")
            (root / "build" / "common").mkdir()
            (root / "build" / "common" / "music.ogg").write_text("ogg")
            scripts = root / "scripts"
            scripts.mkdir()
            app = ('"AppBuild"\n{\n\t"AppID" "500"\n\t"ContentRoot" "..\\build\\"\n\t"SetLive" "beta"\n\t"Depots"\n\t{\n'
                   '\t\t"501" "depot_501.vdf"\n\t\t"502" "depot_502.vdf"\n\t\t"503" "depot_503.vdf"\n\t}\n}\n')
            (scripts / "app_build_500.vdf").write_text(app)
            # 502 was copied from 501 and still points at the Windows build
            (scripts / "depot_501.vdf").write_text(depot(501, "..\\build\\win\\"))
            (scripts / "depot_502.vdf").write_text(depot(502, "..\\build\\win\\"))
            (scripts / "depot_503.vdf").write_text(depot(503, "..\\build\\common\\"))
            rep = steam_check.check([scripts])
            share = [f for f in rep["findings"] if f["code"] == "depots-share-files"]
            self.assertEqual([(f["severity"], f["depot"]) for f in share], [("error", "502")])
            self.assertIn("Game.exe", share[0]["message"])
            # fixed: separate builds, and a shared-content depot that overlaps nothing
            (scripts / "depot_502.vdf").write_text(depot(502, "..\\build\\linux\\"))
            self.assertFalse(any(f["code"] == "depots-share-files" for f in steam_check.check([scripts])["findings"]))
            # sharing only data files is a warning: it doubles the download but each platform still works
            (scripts / "depot_503.vdf").write_text(depot(503, "..\\build\\win\\", "data\\*"))
            share = [f for f in steam_check.check([scripts])["findings"] if f["code"] == "depots-share-files"]
            self.assertEqual([(f["severity"], f["depot"]) for f in share], [("warning", "503")])
            # an installer in a subfolder or a shared library in two depots is a duplicate download, not a copied build
            redist = root / "build" / "redist" / "_CommonRedist"
            redist.mkdir(parents=True)
            (redist / "vcredist_x64.exe").write_bytes(b"MZ\x90\x00redist")
            (root / "build" / "linux" / "UnityPlayer.so").write_bytes(b"\x7fELFlib")
            (scripts / "app_build_500.vdf").write_text(
                app.replace('"503" "depot_503.vdf"', '"503" "depot_503.vdf"\n\t\t"504" "depot_504.vdf"'))
            (scripts / "depot_503.vdf").write_text(depot(503, "..\\build\\redist\\"))
            (scripts / "depot_504.vdf").write_text(depot(504, "..\\build\\redist\\"))
            share = [f for f in steam_check.check([scripts])["findings"] if f["code"] == "depots-share-files"]
            self.assertEqual([(f["severity"], f["depot"]) for f in share], [("warning", "504")])
            (scripts / "depot_504.vdf").write_text(depot(504, "..\\build\\linux\\", "UnityPlayer.so"))
            share = [f for f in steam_check.check([scripts])["findings"] if f["code"] == "depots-share-files"]
            self.assertEqual([(f["severity"], f["depot"]) for f in share], [("warning", "504")])
            self.assertIn("UnityPlayer.so", share[0]["message"])

    def test_broken_and_odd_scripts(self):
        rep = steam_check.check([self.STEAM / "scripts/broken", self.STEAM / "scripts/nested"])
        self.assertTrue(self.has("vdf-syntax", "broken/app_build_9.vdf", rep=rep))
        self.assertTrue(self.has("bad-appid", "nested/app_build_4000.vdf", 3, rep=rep))
        self.assertTrue(self.has("output-inside-content", "nested/app_build_4000.vdf", 5, rep=rep))
        self.assertTrue(self.has("preview-build", "nested/app_build_4000.vdf", 6, rep=rep))

    def test_vdf_parser(self):
        tree = steam_check.vdf_parse('"A" { "Path" "..\\\\x\\\\" // c\n  Key [$WIN32] { "n" "1" } "Key" "2" }')
        a = steam_check.kv_get(tree, "a")
        self.assertEqual(steam_check.kv_get(a, "path"), "..\\\\x\\\\")  # no escapes: trailing \\ stays
        self.assertEqual([v for v, _ in steam_check.kv_all(a, "KEY")], [[("n", "1", 2)], "2"])
        for bad in ('"A" {', '"A" }', '"A" { "k" }', '"A" "unterminated'):
            with self.assertRaises(steam_check.VdfError):
                steam_check.vdf_parse(bad)

    def test_build_folder(self):
        rep = steam_check.check([], builds=[self.STEAM / "content/windows"])
        got = {c for c, _, _ in codes(rep)}
        self.assertEqual(got, {"ships-steam-appid", "ships-do-not-ship-folder", "ships-debug-symbols", "ships-junk"})

    def test_artwork(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            for name, w, h in [("header", 920, 430), ("small", 462, 174), ("capsule_old", 374, 448),
                               ("library_capsule", 600, 900), ("shot1", 1920, 1080), ("shot2", 1920, 1080),
                               ("shot3", 3840, 2160), ("shot_small", 1280, 720), ("header_2x", 1840, 860),
                               ("app_icon", 184, 184), ("random", 100, 37)]:
                fake_png(tmp / f"{name}.png", w, h)
            fake_png(tmp / "logo.png", 1280, 400, ctype=2)              # RGB, no alpha
            fake_png(tmp / "logo_white.png", 1280, 720, ctype=2, trns=True)
            fake_jpg(tmp / "main.jpg", 1232, 706)
            fake_jpg(tmp / "hero.jpg", 3840, 1240)
            fake_jpg(tmp / "shot4.jpg", 2560, 1440)
            fake_ico(tmp / "shortcut.ico", [(32, 32), (256, 256)])
            rep = steam_check.check([], assets=tmp)
            art = rep["assets"]
            self.assertEqual(sorted(art), sorted(["header capsule", "small capsule", "library capsule", "screenshots",
                                                  "app icon", "library logo", "main capsule", "library hero",
                                                  "shortcut icon"]))
            self.assertEqual(len(art["screenshots"]), 4)
            self.assertEqual(art["library logo"], ["logo_white.png"])  # tRNS counts as transparency
            by_file = {(f["code"], f["path"].rsplit("/", 1)[-1]) for f in rep["findings"]}
            for expected in [("old-capsule-size", "capsule_old.png"), ("logo-not-transparent", "logo.png"),
                             ("hero-format", "hero.jpg"), ("app-icon-format", "app_icon.png"),
                             ("screenshot-too-small", "shot_small.png"), ("wrong-size", "header_2x.png"),
                             ("unrecognized-image", "random.png")]:
                self.assertIn(expected, by_file)
            missing = [f["message"] for f in rep["findings"] if f["code"] == "asset-missing"]
            self.assertEqual(len(missing), 2)
            self.assertTrue(any("vertical capsule" in m for m in missing))
            self.assertTrue(any("4 screenshots" in m for m in missing))
        finally:
            shutil.rmtree(tmp)

    def test_cli(self):
        self.assertEqual(steam_check.main([str(self.STEAM / "scripts"), "--json"]), 1)
        self.assertEqual(steam_check.main([str(self.STEAM / "content")]), 2)  # no app_build script
        self.assertEqual(steam_check.main([]), 2)

    def github(self, workspace, *args):
        result = subprocess.run(
            [sys.executable, steam_check.__file__, *args, "--format", "github", "--max", "1"],
            cwd=workspace, env={**os.environ, "GITHUB_WORKSPACE": workspace}, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        return result.stdout.splitlines()

    def test_github_format(self):
        # Invoke the CLI from a checkout with a nested steam folder, as in a CI workflow.
        with tempfile.TemporaryDirectory() as workspace:
            game = Path(workspace) / "game,%"
            shutil.copytree(self.STEAM, game)
            lines = self.github(workspace, f"{game.name}/scripts")
            # A build folder is reported by its own path, not the path joined to itself.
            build = self.github(workspace, "--build", f"{game.name}/content")
        self.assertEqual(len(lines), len(self.rep["findings"]))
        self.assertTrue(any(line.startswith("::error file=game%2C%25/scripts/app_build_1000.vdf,line=7,"
                                            "title=setlive-default::SetLive is \"default\".") for line in lines))
        self.assertTrue(any(line.startswith("::warning file=game%2C%25/scripts/depot_build_1001.vdf,"
                                            "title=unmapped-files::2 files in ../content") for line in lines))
        self.assertTrue(build)
        self.assertTrue(all(line.startswith(("::error file=game%2C%25/content,", "::warning file=game%2C%25/content,"))
                            for line in build), build)

    def test_annotation_escaping_and_file_level_notice(self):
        finding = {"severity": "info", "code": "note:a,b", "path": "x", "line": None, "depot": "1001",
                   "message": "first: 50%, done\r\nsecond"}
        self.assertEqual(
            steam_check.github_annotation("report,%0A:log", finding),
            "::notice file=report%2C%250A%3Alog,title=note%3Aa%2Cb::first: 50%25, done%0D%0Asecond",
        )
        base = Path("/w/game").resolve()
        self.assertEqual(steam_check.annotation_path(base, "../content/x.txt", base.parent), "content/x.txt")
        self.assertEqual(steam_check.annotation_path(base, "game", base.parent), "game")
        self.assertEqual(steam_check.annotation_path(base, "a.vdf", base / "elsewhere"), (base / "a.vdf").as_posix())

    def test_explicit_formats_match_existing_outputs(self):
        def output(*options):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(steam_check.main([str(self.STEAM / "scripts"), *options]), 1)
            return out.getvalue()

        self.assertEqual(output("--format", "json"), output("--json"))
        self.assertEqual(output("--format", "text"), output())


class LuauLintTest(unittest.TestCase):
    PROJECT = FIX / "roblox_project"
    SERVER = "src/server/main.server.luau"
    CLIENT = "src/client/input.client.luau"

    @classmethod
    def setUpClass(cls):
        cls.rep = luau_lint.check(cls.PROJECT)
        cls.found = codes(cls.rep)

    def has(self, code, file, line=None, rep=None):
        found = codes(rep) if rep else self.found
        return any(c == code and f == file and (line is None or l == line) for c, f, l in found)

    def test_layout_from_project_file(self):
        files = {f["file"]: f for f in self.rep["files"]}
        self.assertEqual(files[self.SERVER]["location"], "ServerScriptService.Server.main")
        self.assertEqual(files["src/server/Boot/init.server.luau"]["location"], "ServerScriptService.Server.Boot")
        self.assertEqual(files[self.CLIENT]["class"], "LocalScript")
        self.assertEqual(files["src/server/Data.luau"]["context"], "server")    # ModuleScript under ServerScriptService
        self.assertIsNone(files["src/shared/Util.luau"]["context"])             # shared module: no side checks
        self.assertEqual(files["src/shared/runs_anywhere.server.luau"]["run_context"], "Server")  # from .meta.json
        self.assertFalse(any(f.startswith("Packages/") for f in files))         # Wally packages skipped

    def test_scripts_that_never_run(self):
        self.assertTrue(self.has("script-wont-run", "src/shared/misplaced.client.luau"))
        self.assertTrue(self.has("script-wont-run", "src/shared/misplaced.server.luau"))
        self.assertFalse(self.has("script-wont-run", "src/shared/runs_anywhere.server.luau"))

    def test_client_server_split(self):
        for line in (3, 10, 11, 21):  # UserInputService, LocalPlayer, RenderStepped, FireServer
            self.assertTrue(self.has("client-api-on-server", self.SERVER, line), line)
        for line in (2, 10, 11):      # DataStoreService, OnServerEvent, game.ServerStorage
            self.assertTrue(self.has("server-api-on-client", self.CLIENT, line), line)
        self.assertFalse(self.has("server-api-on-client", "src/server/Boot/init.server.luau"))  # ServerStorage on the server

    def test_runtime_problems(self):
        self.assertTrue(self.has("loop-without-yield", self.SERVER, 23))
        self.assertFalse(self.has("loop-without-yield", self.SERVER, 27))       # task.wait inside
        self.assertTrue(self.has("async-without-pcall", self.SERVER, 14))
        self.assertFalse(self.has("async-without-pcall", self.SERVER, 16))      # inside pcall(function() ... end)
        self.assertTrue(self.has("invoke-client", self.SERVER, 18))
        self.assertTrue(self.has("remote-passes-player", self.CLIENT, 9))
        self.assertTrue(self.has("instance-new-parent", self.SERVER, 32))
        self.assertTrue(self.has("require-asset-id", self.SERVER, 34))
        self.assertTrue(self.has("deoptimizes", "src/shared/Util.luau", 4))
        self.assertTrue(self.has("deoptimizes", "src/shared/Util.luau", 8))

    def test_deprecated_apis(self):
        for file, line in [(self.SERVER, 31), (self.SERVER, 33), (self.CLIENT, 10), (self.CLIENT, 13),
                           (self.CLIENT, 14), (self.CLIENT, 15)]:
            self.assertTrue(self.has("deprecated-api", file, line), (file, line))
        # comments, plain strings and block comments are not code
        self.assertFalse(any(f == self.CLIENT and l in (7, 8, 17) for _, f, l in self.found))

    def test_clean_files(self):
        for clean in ("src/client/clean.client.luau", "src/server/Data.luau", "src/server/Boot/init.server.luau",
                      "src/shared/runs_anywhere.server.luau"):
            self.assertFalse(any(f == clean for _, f, _ in self.found), clean)

    def test_scanner(self):
        code, strings = luau_lint.strip_luau('local s = "a--b" -- c\nlocal t = [==[x\n]]y]==] .. `{n} wait()`\n--[[ z\n]] f()')
        self.assertEqual(code.count("\n"), 4)  # line numbers survive
        self.assertNotIn("wait", code)
        self.assertIn("f()", code)
        self.assertEqual(strings[:2], ["a--b", "x\n]]y"])
        loops = [b for b in luau_lint.blocks("while true do\n if x then end\n for i = 1, 2 do end\nend\nrepeat\nuntil false")
                 if b["kind"] in ("while", "repeat")]
        self.assertEqual([(b["kind"], b["header"].strip()) for b in loops], [("while", "true"), ("repeat", "false")])

    def test_packages_and_layout_options(self):
        rep = luau_lint.check(self.PROJECT, include_packages=True)
        self.assertTrue(self.has("deprecated-api", "Packages/Promise/init.luau", 2, rep=rep))
        tmp = Path(tempfile.mkdtemp())
        try:
            proj = tmp / "p"
            shutil.copytree(self.PROJECT, proj)
            data = json.loads((proj / "default.project.json").read_text())
            data["emitLegacyScripts"] = False  # Scripts with RunContext run anywhere
            (proj / "default.project.json").write_text(json.dumps(data))
            rep = luau_lint.check(proj)
            self.assertFalse(any(c == "script-wont-run" for c, _, _ in codes(rep)))
            self.assertTrue(self.has("server-api-on-client", self.CLIENT, 2, rep=rep))  # RunContext Client
            (proj / "default.project.json").unlink()
            rep = luau_lint.check(proj)  # no project file: context from the file name only
            self.assertFalse(any(c == "script-wont-run" for c, _, _ in codes(rep)))
            self.assertTrue(self.has("server-api-on-client", self.CLIENT, 2, rep=rep))
            self.assertFalse(self.has("async-without-pcall", "src/server/Data.luau", rep=rep))
        finally:
            shutil.rmtree(tmp)

    def test_cli(self):
        self.assertEqual(luau_lint.main([str(self.PROJECT), "--json"]), 1)
        self.assertEqual(luau_lint.main([str(FIX / "unity_project")]), 2)  # no .luau files

    def test_github_format(self):
        # Invoke the CLI from a checkout with a nested project, as in a CI workflow.
        with tempfile.TemporaryDirectory() as workspace:
            game = Path(workspace) / "game,%"
            shutil.copytree(self.PROJECT, game)
            result = subprocess.run(
                [sys.executable, luau_lint.__file__, game.name, "--format", "github", "--max", "1"],
                cwd=workspace, env={**os.environ, "GITHUB_WORKSPACE": workspace}, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(self.rep["findings"]))
        self.assertTrue(any(line.startswith(f"::error file=game%2C%25/{self.CLIENT},line=2,title=server-api-on-client::")
                            for line in lines), lines)

    def test_annotation_escaping_and_file_level_notice(self):
        finding = {"severity": "info", "code": "note:a,b", "file": "report,%0A:log", "line": None,
                   "message": "first: 50%, done\r\nsecond"}
        self.assertEqual(
            luau_lint.github_annotation(Path("."), finding),
            "::notice file=report%2C%250A%3Alog,title=note%3Aa%2Cb::first: 50%25, done%0D%0Asecond",
        )

    def test_explicit_formats_match_existing_outputs(self):
        def output(*options):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(luau_lint.main([str(self.PROJECT), *options]), 1)
            return out.getvalue()

        self.assertEqual(output("--format", "json"), output("--json"))
        self.assertEqual(output("--format", "text"), output())


class UnrealCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rep = ue_check.check(FIX / "ue_project")
        cls.found = codes(cls.rep)

    def has(self, code, path=None, line=None):
        return any(c == code and (path is None or p == path) and (line is None or l == line) for c, p, l in self.found)

    def test_project_structure(self):
        self.assertEqual(self.rep["engine"], "5.6")
        self.assertTrue(self.has("module-missing"))
        self.assertTrue(self.has("no-editor-target"))
        self.assertTrue(self.has("plugin-unbuilt"))

    def test_header_lint(self):
        h = "Source/MyGame/Public/EnemyBase.h"
        self.assertTrue(self.has("generated-include-order", h, 4))
        self.assertTrue(self.has("missing-generated-body", h, 27))
        self.assertTrue(self.has("raw-uobject-member", h, 18))
        # UPROPERTY-marked raw pointer, static and function params are fine
        self.assertFalse(self.has("raw-uobject-member", h, 21))
        self.assertFalse(self.has("raw-uobject-member", h, 23))
        self.assertFalse(any(p == "Source/MyGame/Public/GoodActor.h" for _, p, _ in self.found))

    def test_git_setup(self):
        self.assertTrue(self.has("no-lfs"))
        self.assertTrue(self.has("gitignore-incomplete"))

    def test_github_format(self):
        # Invoke the CLI from a checkout with a nested project, as in a CI workflow.
        with tempfile.TemporaryDirectory() as workspace:
            game = Path(workspace) / "game,%"
            shutil.copytree(FIX / "ue_project", game)
            result = subprocess.run(
                [sys.executable, ue_check.__file__, game.name, "--format", "github", "--max", "1"],
                cwd=workspace, env={**os.environ, "GITHUB_WORKSPACE": workspace}, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(self.rep["findings"]))
        self.assertTrue(any(line.startswith("::error file=game%2C%25/Source/MyGame/Public/EnemyBase.h,line=27,"
                                            "title=missing-generated-body::") for line in lines))
        self.assertTrue(any(line.startswith("::error file=game%2C%25/MyGame.uproject,title=module-missing::")
                            for line in lines))

    def test_annotation_paths_and_escaping(self):
        workspace = Path("/w").resolve()
        project = workspace / "game"

        def path(code, p):
            return ue_check.annotation_path(project, {"code": code, "path": p}, workspace)

        self.assertEqual(path("no-lfs", ".gitattributes"), "game/.gitattributes")
        self.assertEqual(path("generated-tracked", "Binaries, Saved"), "game")
        self.assertEqual(ue_check.annotation_path(project, {"code": "x", "path": "a"}, project / "sub"),
                         (project / "a").as_posix())
        finding = {"severity": "info", "code": "note:a,b", "line": 0, "message": "first: 50%, done\r\nsecond"}
        self.assertEqual(ue_check.github_annotation("report,%0A:log", finding),
                         "::notice file=report%2C%250A%3Alog,title=note%3Aa%2Cb::first: 50%25, done%0D%0Asecond")

    def test_explicit_formats_match_existing_outputs(self):
        def output(*options):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(ue_check.main([str(FIX / "ue_project"), *options]), 1)
            return out.getvalue()

        self.assertEqual(output("--format", "json"), output("--json"))
        self.assertEqual(output("--format", "text"), output())


class GenRepoFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_write_then_skip_then_merge(self):
        self.assertEqual(gen_repo.main(["--engine", "unreal", "--out", str(self.tmp)]), 0)
        ga = (self.tmp / ".gitattributes").read_text()
        self.assertIn("*.uasset filter=lfs diff=lfs merge=lfs -text lockable", ga)
        self.assertIn("Intermediate/", (self.tmp / ".gitignore").read_text())

        (self.tmp / ".gitignore").write_text("node_modules/\n")
        gen_repo.main(["--engine", "unity", "--out", str(self.tmp)])  # no flag: untouched
        self.assertEqual((self.tmp / ".gitignore").read_text(), "node_modules/\n")

        gen_repo.main(["--engine", "unity", "--out", str(self.tmp), "--merge"])
        merged = (self.tmp / ".gitignore").read_text()
        self.assertTrue(merged.startswith("node_modules/\n"))
        self.assertIn(gen_repo.MARKER, merged)
        self.assertIn("/[Ll]ibrary/", merged)

        before = (self.tmp / ".gitignore").read_text()
        gen_repo.main(["--engine", "unity", "--out", str(self.tmp), "--merge"])  # idempotent
        self.assertEqual((self.tmp / ".gitignore").read_text(), before)

    def test_godot_keeps_import_files(self):
        lines = gen_repo.build_gitignore(["godot"])
        self.assertIn(".godot/", lines)
        self.assertFalse(any("*.import" in l for l in lines))


class ValidatorTest(unittest.TestCase):
    def test_repo_is_valid(self):
        self.assertEqual(validator.main(), 0)

    def test_frontmatter_parser(self):
        fm, body, errs = validator.parse_frontmatter(
            "---\nname: a-b\ndescription: \"x\"\nmetadata:\n  version: \"1.0\"\n---\n# Body\n")
        self.assertEqual(errs, [])
        self.assertEqual(fm["metadata"], {"version": "1.0"})
        self.assertEqual(body.strip(), "# Body")

    def test_bare_script_paths(self):
        body = "\n".join([
            "See [scripts/a.py](scripts/a.py) and `scripts/a.py`.",   # file references: fine
            "Run `scripts/b.py . --only x` after edits.",            # inline command: flagged
            "```bash",
            "python scripts/c.py locale/",                           # flagged
            'blender -b x.blend --python "scripts/d.py"',            # flagged
            'python "${CLAUDE_SKILL_DIR}/scripts/e.py" steam/scripts/app_build_1.vdf',  # fine
            "```",
        ])
        self.assertEqual(validator.bare_script_paths(body),
                         ["scripts/b.py", "scripts/c.py", "scripts/d.py"])


if __name__ == "__main__":
    unittest.main()
