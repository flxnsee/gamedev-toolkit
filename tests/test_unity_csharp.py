"""Tests for unity-csharp's unity_csharp_lint.py. Run: python -m unittest discover tests"""
from __future__ import annotations

import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).resolve().parent / "fixtures"

_spec = importlib.util.spec_from_file_location(
    "unity_csharp_lint", ROOT / "plugins/unity/skills/unity-csharp/scripts/unity_csharp_lint.py")
lint = importlib.util.module_from_spec(_spec)
sys.modules["unity_csharp_lint"] = lint
_spec.loader.exec_module(lint)

PROJECT = FIX / "unity_csharp_project"
PLAYER = "Assets/Scripts/PlayerController.cs"
ENEMY = "Assets/Scripts/Enemy.cs"


def found(rep):
    return {(f["code"], f["file"], f["line"]) for f in rep["findings"]}


def make_project(version: str, files: dict[str, str], input_handler: int | None = None,
                 packages: dict[str, str] | None = None) -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "ProjectSettings").mkdir()
    (root / "ProjectSettings/ProjectVersion.txt").write_text(f"m_EditorVersion: {version}\n", encoding="utf-8")
    if input_handler is not None:
        (root / "ProjectSettings/ProjectSettings.asset").write_text(
            f"%YAML 1.1\nPlayerSettings:\n  activeInputHandler: {input_handler}\n", encoding="utf-8")
    if packages is not None:
        (root / "Packages").mkdir()
        deps = ",".join(f'"{k}": "{v}"' for k, v in packages.items())
        (root / "Packages/manifest.json").write_text('{"dependencies": {' + deps + "}}", encoding="utf-8")
    for rel, text in files.items():
        p = root / "Assets" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    (root / "Assets").mkdir(exist_ok=True)
    return root


class UnityCSharpFixtureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rep = lint.lint_project(PROJECT)
        cls.found = found(cls.rep)

    def assertFound(self, code, file, line):
        self.assertIn((code, file, line), self.found, f"{code} at {file}:{line}")

    def test_project_info(self):
        self.assertEqual(self.rep["unity_version"], "6000.0.58f1")
        self.assertEqual(self.rep["input_handling"], "Input System Package (New)")
        self.assertEqual(self.rep["scripts_scanned"], 6)  # Assets/Plugins skipped

    def test_player_controller(self):
        for code, line in [("legacy-input", 12), ("physics-in-update", 13), ("get-component-per-frame", 14),
                           ("unity6-rename", 15), ("obsolete-api", 16), ("find-per-frame", 16),
                           ("frame-dependent-movement", 17), ("alloc-per-frame", 18), ("tag-compare", 23),
                           ("unity-null-check", 24), ("unity6-rename", 25), ("string-method-name", 26),
                           ("new-monobehaviour", 27)]:
            self.assertFound(code, PLAYER, line)

    def test_enemy(self):
        for code, line in [("package-version", 1), ("missing-package", 2), ("class-file-name", 7),
                           ("obsolete-api", 9), ("empty-unity-message", 11), ("new-scriptableobject", 13)]:
            self.assertFound(code, ENEMY, line)

    def test_expression_bodied_update(self):
        self.assertFound("find-per-frame", "Assets/Scripts/Spawner.cs", 6)

    def test_no_false_positives(self):
        noisy = {f for _, f, _ in self.found}
        for clean in ("CleanMover.cs", "Health.cs", "Data/WeaponData.cs"):
            self.assertNotIn(f"Assets/Scripts/{clean}", noisy)
        # #if UNITY_6000_0_OR_NEWER / #else: both branches are deliberate
        self.assertEqual([x for x in self.found if x[1] == "Assets/Scripts/Spawner.cs"],
                         [("find-per-frame", "Assets/Scripts/Spawner.cs", 6)])

    def test_exact_finding_count(self):
        self.assertEqual(self.rep["summary"], {"error": 4, "warning": 13, "info": 3})

    def test_plugins_opt_in(self):
        rep = lint.lint_project(PROJECT, include_plugins=True)
        self.assertIn(("legacy-input", "Assets/Plugins/Legacy/OldInput.cs", 8), found(rep))

    def test_only(self):
        rep = lint.lint_project(PROJECT, only=["Assets/Scripts/Enemy.cs"])
        self.assertEqual(rep["scripts_scanned"], 1)
        self.assertTrue(all(f["file"] == ENEMY for f in rep["findings"]))
        # the class index still covers the whole project (WeaponData is a ScriptableObject)
        self.assertIn(("new-scriptableobject", ENEMY, 13), found(rep))

    def test_cli_exit_codes(self):
        self.assertEqual(lint.main([str(PROJECT), "--json"]), 1)
        self.assertEqual(lint.main([str(PROJECT), "--only", "Assets/Scripts/CleanMover.cs"]), 0)
        self.assertEqual(lint.main([str(FIX / "godot4_project")]), 2)

    def test_github_format(self):
        # Invoke the CLI from a checkout with a nested project, as in a CI workflow.
        with tempfile.TemporaryDirectory() as workspace:
            game = Path(workspace) / "game,%"
            shutil.copytree(PROJECT, game)
            result = subprocess.run(
                [sys.executable, lint.__file__, game.name, "--format", "github", "--max", "1"],
                cwd=workspace, env={**os.environ, "GITHUB_WORKSPACE": workspace}, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 1, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(self.rep["findings"]))
        self.assertTrue(any(line.startswith(f"::error file=game%2C%25/{PLAYER},line=12,title=legacy-input::")
                            for line in lines))
        self.assertTrue(any(line.startswith(f"::warning file=game%2C%25/{ENEMY},line=13,title=new-scriptableobject::")
                            for line in lines))

    def test_annotation_escaping_and_file_level_notice(self):
        finding = {"severity": "info", "code": "note:a,b", "file": "report,%0A:log", "line": 0,
                   "message": "first: 50%, done\r\nsecond"}
        self.assertEqual(
            lint.github_annotation(Path("."), finding),
            "::notice file=report%2C%250A%3Alog,title=note%3Aa%2Cb::first: 50%25, done%0D%0Asecond",
        )

    def test_explicit_formats_match_existing_outputs(self):
        def output(*options):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(lint.main([str(PROJECT), *options]), 1)
            return out.getvalue()

        self.assertEqual(output("--format", "json"), output("--json"))
        self.assertEqual(output("--format", "text"), output())

    def test_other_unity_fixtures_are_clean(self):
        for name in ("unity_project", "unity_asmdef_project"):
            self.assertEqual(lint.lint_project(FIX / name)["findings"], [], name)


class UnityCSharpVersionTest(unittest.TestCase):
    OLD = """using UnityEngine;
public class Old : MonoBehaviour
{
    public PhysicsMaterial mat;
    Rigidbody rb;
    async Awaitable Start()
    {
        rb.linearVelocity = Vector3.zero;
        rb.velocity = Vector3.zero;
        var e = FindObjectOfType<Old>();
        await Awaitable.NextFrameAsync();
    }
}
"""

    def setUp(self):
        self.roots: list[Path] = []

    def tearDown(self):
        for r in self.roots:
            shutil.rmtree(r, ignore_errors=True)

    def project(self, *a, **kw) -> Path:
        r = make_project(*a, **kw)
        self.roots.append(r)
        return r

    def test_unity6_api_in_2022_project(self):
        rep = lint.lint_project(self.project("2022.3.20f1", {"Old.cs": self.OLD}))
        got = {(c, l) for c, _, l in found(rep)}
        self.assertEqual(got, {("api-too-new", 4), ("api-too-new", 6), ("api-too-new", 8), ("api-too-new", 11)})

    def test_same_code_in_unity6(self):
        rep = lint.lint_project(self.project("6000.0.40f1", {"Old.cs": self.OLD}))
        got = {(c, l) for c, _, l in found(rep)}
        self.assertEqual(got, {("unity6-rename", 9), ("obsolete-api", 10)})

    def test_input_system_disabled(self):
        src = "using UnityEngine;\nusing UnityEngine.InputSystem;\npublic class P : MonoBehaviour { }\n"
        root = self.project("6000.0.40f1", {"P.cs": src}, input_handler=0,
                            packages={"com.unity.inputsystem": "1.11.2"})
        self.assertIn(("input-system-disabled", "Assets/P.cs", 2), found(lint.lint_project(root)))

    def test_missing_package_without_lock_is_warning(self):
        src = "using Unity.Netcode;\npublic class N { }\n"
        root = self.project("6000.0.40f1", {"N.cs": src}, packages={"com.unity.ugui": "2.0.0"})
        f = lint.lint_project(root)["findings"]
        self.assertEqual([(x["code"], x["severity"]) for x in f], [("missing-package", "warning")])

    def test_cinemachine2_with_new_namespace(self):
        src = "using Unity.Cinemachine;\npublic class C { }\n"
        root = self.project("2022.3.20f1", {"C.cs": src}, packages={"com.unity.cinemachine": "2.10.1"})
        self.assertIn(("package-version", "Assets/C.cs", 1), found(lint.lint_project(root)))

    def test_mathematics_built_in_on_new_unity(self):
        src = "using Unity.Mathematics;\npublic class M { }\n"
        new = self.project("6000.6.5f1", {"M.cs": src}, packages={"com.unity.ugui": "2.0.0"})
        old = self.project("6000.4.6f1", {"M.cs": src}, packages={"com.unity.ugui": "2.0.0"})
        self.assertEqual(lint.lint_project(new)["findings"], [])
        self.assertEqual([x["code"] for x in lint.lint_project(old)["findings"]], ["missing-package"])

    def test_partial_and_helper_classes(self):
        files = {
            "BlockView.cs": "using UnityEngine;\npublic class PlotTag : MonoBehaviour { }\n"
                            "public partial class BlockView : MonoBehaviour { }\n",
            "BlockViewFire.cs": "using UnityEngine;\npublic partial class BlockView { }\n"
                                "public class Smoke : MonoBehaviour { }\n",
        }
        got = found(lint.lint_project(self.project("6000.0.40f1", files)))
        self.assertEqual(got, {("class-file-name", "Assets/BlockViewFire.cs", 3)})

    def test_tag_receivers(self):
        src = """using UnityEngine;
public class Slot { public string tag; }
public class T : MonoBehaviour
{
    Slot place;
    void OnTriggerEnter(Collider other)
    {
        if (place.tag == "bench") return;
        if (other.gameObject.tag == "Enemy") return;
        if (gameObject.tag == "Player") return;
    }
}
"""
        got = {(c, l) for c, _, l in found(lint.lint_project(self.project("6000.0.40f1", {"T.cs": src})))}
        self.assertEqual(got, {("tag-compare", 9), ("tag-compare", 10)})


class FieldParserTest(unittest.TestCase):
    def test_field_parser(self):
        src = """using UnityEngine;
public class P : MonoBehaviour
{
    public int a = 1, b, c = Mathf.Max(1, 2);
    public Dictionary<int, string> map = new Dictionary<int, string> { { 1, "x" } };
    [Range(0, 1)] public float[] weights = { 0.1f };
    [field: SerializeField] public float Speed { get; private set; } = 2f;
    public int Prop { get; set; }
    public int Expr => a;
    public readonly int ro;
    public static int s;
    const int K = 3;
    public event System.Action Died;
    System.Action cb = () => { };
    void Update() { int local = 3; }
    public struct Inner { public int nope; }
}
"""
        [rec, *_] = lint.parse_types(src)
        self.assertEqual({k: v[1] for k, v in rec["fields"].items()},
                         {"a": True, "b": True, "c": True, "map": True, "weights": True,
                          "<Speed>k__BackingField": True, "ro": False})


if __name__ == "__main__":
    unittest.main()
