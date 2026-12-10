#!/usr/bin/env python3
"""Lint a Unity project's C# scripts against *that* project's Unity version, input
settings and installed packages. No Unity install needed; standard library only.

Checks:
  * API that is too new or too old for the project's Unity version (Unity 6 renames such as
    Rigidbody.velocity -> linearVelocity, PhysicMaterial -> PhysicsMaterial,
    FindObjectOfType, Awaitable, destroyCancellationToken, removed GUIText/WWW/LoadLevel)
  * legacy UnityEngine.Input calls when Player Settings use the Input System only
    (they throw InvalidOperationException at runtime)
  * `using` namespaces from packages that are not installed, Cinemachine 2 vs 3 namespaces
  * MonoBehaviour / ScriptableObject classes created with `new`, or whose class name does
    not match the file name ("Missing script", "can't add script")
  * `?.`, `??`, `??=` and `is null` on UnityEngine.Object (they skip Unity's destroyed check)
  * per-frame mistakes in Update/LateUpdate/FixedUpdate: GetComponent/Find calls,
    forces applied in Update, movement without deltaTime, allocations, empty methods
  * `.tag ==` comparisons and string-based SendMessage/Invoke/StartCoroutine
  * fields that scenes, prefabs or .asset files still store under a name the script no longer
    declares: renamed without [FormerlySerializedAs], so Unity loses the saved values

Usage:
  python unity_csharp_lint.py [PROJECT_DIR] [--format text|json|github | --json] [--only PATH ...] [--include-plugins] [--max N]
Exit code: 0 = no errors, 1 = errors found, 2 = not a Unity project.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

PER_FRAME = ("Update", "LateUpdate", "FixedUpdate", "OnGUI")
INPUT_HANDLING = {0: "Input Manager (Old)", 1: "Input System Package (New)", 2: "Both"}

# Bases that make a class a UnityEngine.Object. kind: component | asset | editor
UNITY_BASES = {
    "MonoBehaviour": "component", "NetworkBehaviour": "component", "UIBehaviour": "component",
    "Behaviour": "component", "Component": "component",
    "ScriptableObject": "asset", "StateMachineBehaviour": "asset",
    "Editor": "editor", "EditorWindow": "editor", "ScriptableWizard": "editor",
}
BUILTIN_OBJECT_TYPES = {
    "Object", "GameObject", "Component", "Transform", "RectTransform", "Behaviour", "MonoBehaviour",
    "ScriptableObject", "Rigidbody", "Rigidbody2D", "Collider", "Collider2D", "BoxCollider",
    "SphereCollider", "CapsuleCollider", "MeshCollider", "BoxCollider2D", "CircleCollider2D",
    "CharacterController", "Renderer", "MeshRenderer", "SkinnedMeshRenderer", "SpriteRenderer",
    "LineRenderer", "TrailRenderer", "MeshFilter", "Camera", "Light", "AudioSource", "AudioClip",
    "Animator", "Animation", "Material", "Texture", "Texture2D", "Sprite", "Mesh", "Shader",
    "ParticleSystem", "Canvas", "CanvasGroup", "Image", "RawImage", "Text", "Button", "Slider",
    "Toggle", "TMP_Text", "TextMeshPro", "TextMeshProUGUI", "NavMeshAgent", "Terrain",
}
RIGIDBODY_TYPES = ("Rigidbody", "Rigidbody2D")

# namespace -> (package, predicate on major version or None, message when the predicate fails)
PACKAGE_NAMESPACES: list[tuple[str, str, object]] = [
    ("UnityEngine.InputSystem", "com.unity.inputsystem", None),
    ("Unity.Cinemachine", "com.unity.cinemachine", lambda v: v >= 3),
    ("Cinemachine", "com.unity.cinemachine", lambda v: v < 3),
    ("TMPro", "com.unity.textmeshpro|com.unity.ugui>=2", None),
    ("UnityEngine.UI", "com.unity.ugui", None),
    ("UnityEngine.EventSystems", "com.unity.ugui", None),
    ("Unity.AI.Navigation", "com.unity.ai.navigation", None),
    ("UnityEngine.AddressableAssets", "com.unity.addressables", None),
    ("UnityEngine.ResourceManagement", "com.unity.addressables", None),
    ("UnityEngine.Localization", "com.unity.localization", None),
    ("Unity.Netcode", "com.unity.netcode.gameobjects", None),
    ("UnityEngine.Rendering.Universal", "com.unity.render-pipelines.universal", None),
    ("UnityEngine.Rendering.HighDefinition", "com.unity.render-pipelines.high-definition", None),
    ("Unity.Mathematics", "com.unity.mathematics", None),
    ("Unity.Burst", "com.unity.burst", None),
    ("Unity.Collections", "com.unity.collections", None),
    ("Unity.Entities", "com.unity.entities", None),
    ("UnityEngine.Splines", "com.unity.splines", None),
    ("UnityEngine.Timeline", "com.unity.timeline", None),
    ("NUnit.Framework", "com.unity.test-framework", None),
    ("UnityEngine.TestTools", "com.unity.test-framework", None),
]
# Namespaces that newer editors ship without a package (Unity 6.4 still uses com.unity.mathematics, 6.6 doesn't).
BUILT_IN_SINCE = {"Unity.Mathematics": (6000, 5, 0)}
CINEMACHINE_HINT = {
    "Cinemachine": "Cinemachine 3 moved everything to `using Unity.Cinemachine;` and renamed classes "
                   "(CinemachineVirtualCamera -> CinemachineCamera, CinemachineFreeLook -> CinemachineCamera + "
                   "CinemachineOrbitalFollow). Write Cinemachine 3 code.",
    "Unity.Cinemachine": "This project has Cinemachine 2.x: the namespace is `Cinemachine` and cameras are "
                         "CinemachineVirtualCamera / CinemachineFreeLook. Write Cinemachine 2 code or upgrade the package.",
}


@dataclass
class Finding:
    severity: str  # error | warning | info
    code: str
    file: str
    line: int
    message: str


# ---------------------------------------------------------------- project info

def parse_version(s: str | None) -> tuple[int, int, int] | None:
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", s or "")
    return tuple(int(x) for x in m.groups()) if m else None


def major_of(version: str | None) -> int | None:
    m = re.match(r"(\d+)\.", version or "")
    return int(m.group(1)) if m else None


def read_project(root: Path) -> dict:
    info: dict = {"unity_version": None, "input_handler": None, "packages": {},
                  "manifest": False, "lock": False}
    pv = root / "ProjectSettings" / "ProjectVersion.txt"
    if pv.is_file():
        m = re.search(r"m_EditorVersion:\s*(\S+)", pv.read_text(encoding="utf-8", errors="replace"))
        info["unity_version"] = m.group(1) if m else None
    ps = root / "ProjectSettings" / "ProjectSettings.asset"
    if ps.is_file():
        m = re.search(r"^\s*activeInputHandler:\s*(\d)", ps.read_text(encoding="utf-8", errors="replace"), re.M)
        if m:
            info["input_handler"] = int(m.group(1))
    pk = root / "Packages"
    for name in ("manifest.json", "packages-lock.json"):
        f = pk / name
        if not f.is_file():
            continue
        try:
            deps = json.loads(f.read_text(encoding="utf-8-sig")).get("dependencies", {})
        except (json.JSONDecodeError, OSError):
            continue
        info["manifest" if name == "manifest.json" else "lock"] = True
        for pkg, val in deps.items():
            ver = val.get("version") if isinstance(val, dict) else val
            if pkg not in info["packages"] or name == "packages-lock.json":
                info["packages"][pkg] = ver
    if pk.is_dir():
        for d in pk.iterdir():
            pj = d / "package.json"
            if pj.is_file():
                try:
                    data = json.loads(pj.read_text(encoding="utf-8-sig"))
                    info["packages"][data["name"]] = data.get("version")
                except (json.JSONDecodeError, OSError, KeyError):
                    pass
    return info


def unity_hidden(name: str) -> bool:
    low = name.lower()
    return name.startswith(".") or name.endswith("~") or low == "cvs" or low.endswith(".tmp")


def iter_scripts(root: Path):
    bases = [root / "Assets"]
    pk = root / "Packages"
    if pk.is_dir():
        bases += [d for d in sorted(pk.iterdir()) if (d / "package.json").is_file()]
    for base in bases:
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if not unity_hidden(d))
            for f in sorted(filenames):
                if f.endswith(".cs") and not unity_hidden(f):
                    yield Path(dirpath) / f


# ---------------------------------------------------------------- C# scanning

class CodeScanner:
    """Strips comments and string/char literal contents from C# lines ("abc" -> "")."""

    def __init__(self):
        self.in_block = False

    def strip(self, line: str) -> str:
        out, i, n = [], 0, len(line)
        while i < n:
            if self.in_block:
                j = line.find("*/", i)
                if j < 0:
                    return "".join(out)
                self.in_block, i = False, j + 2
                continue
            c = line[i]
            if line.startswith("//", i):
                break
            if line.startswith("/*", i):
                self.in_block, i = True, i + 2
                continue
            if c in "\"'":
                verbatim = c == '"' and i > 0 and line[i - 1] == "@" or (i > 1 and line[i - 2:i] in ("$@", "@$"))
                j = i + 1
                while j < n:
                    if line[j] == "\\" and not verbatim:
                        j += 2
                        continue
                    if line[j] == c:
                        if verbatim and j + 1 < n and line[j + 1] == '"':
                            j += 2
                            continue
                        break
                    j += 1
                out.append(c + c)
                i = j + 1
                continue
            out.append(c)
            i += 1
        return "".join(out)


DIRECTIVE = re.compile(r"^\s*#\s*(if|elif|else|endif)\b(.*)$")


class Guards:
    """Tracks #if blocks so guarded code (ENABLE_LEGACY_INPUT_MANAGER, UNITY_6000_0_OR_NEWER) is skipped."""

    def __init__(self):
        self.stack: list[list] = []  # [expression, in_else]

    def feed(self, raw: str) -> bool:
        m = DIRECTIVE.match(raw)
        if not m:
            return False
        kw, expr = m.group(1), m.group(2).split("//")[0].strip()
        if kw == "if":
            self.stack.append([expr, False])
        elif kw == "elif" and self.stack:
            self.stack[-1] = [expr, False]
        elif kw == "else" and self.stack:
            self.stack[-1][1] = True
        elif kw == "endif" and self.stack:
            self.stack.pop()
        return True

    def requires(self, symbol: str) -> bool:
        """True if the current code only compiles when `symbol` is defined."""
        for expr, in_else in self.stack:
            neg = re.search(rf"!\s*{symbol}\b", expr)
            pos = re.search(rf"\b{symbol}\b", expr) and not neg
            if (pos and not in_else) or (neg and in_else):
                return True
        return False

    def version_guarded(self) -> bool:
        return any(re.search(r"\bUNITY_\d", e) for e, _ in self.stack)


CLASS_DECL = re.compile(
    r"\b(?P<mods>(?:(?:public|internal|private|protected|abstract|sealed|static|partial|unsafe|new)\s+)*)"
    r"class\s+(?P<name>\w+)\s*(?P<generic><[^>{]*>)?\s*(?::\s*(?P<bases>[^{]+?))?\s*(?:\bwhere\b[^{]*)?(?:\{|$)")
USING = re.compile(r"^\s*(?:global\s+)?using\s+(?:static\s+)?([A-Za-z_][\w.]*)\s*;")
PER_FRAME_DECL = re.compile(r"\bvoid\s+(" + "|".join(PER_FRAME) + r")\s*\(\s*\)")

LEGACY_INPUT = re.compile(
    r"\bInput\.(GetKey|GetKeyDown|GetKeyUp|GetAxis|GetAxisRaw|GetButton|GetButtonDown|GetButtonUp|"
    r"GetMouseButton|GetMouseButtonDown|GetMouseButtonUp|GetTouch|mousePosition|mouseScrollDelta|"
    r"touchCount|touches|anyKey|anyKeyDown|inputString|acceleration|GetJoystickNames)\b")
GET_COMPONENT = re.compile(r"\bGetComponents?(?:InChildren|InParent)?\s*[<(]")
FIND_CALL = re.compile(
    r"\b(GameObject\.Find|GameObject\.FindWithTag|GameObject\.FindGameObjectWithTag|GameObject\.FindGameObjectsWithTag|"
    r"FindObjectOfType|FindObjectsOfType|FindFirstObjectByType|FindAnyObjectByType|FindObjectsByType)\b")
FORCE_CALL = re.compile(r"\.(AddForce|AddRelativeForce|AddTorque|AddRelativeTorque|AddForceAtPosition|MovePosition|MoveRotation)\s*\(")
ONE_SHOT_FORCE = re.compile(r"ForceMode2?D?\.(Impulse|VelocityChange)")
TRANSFORM_MOVE = re.compile(r"\btransform\.(?:Translate|Rotate)\s*\(|\btransform\.(?:position|localPosition|eulerAngles|localEulerAngles)\s*[+-]=")
ALLOC = re.compile(r"\bnew\s+(?:List|Dictionary|HashSet|Queue|Stack)\s*<|\.(?:ToList|ToArray)\s*\(\s*\)|"
                   r"\bPhysics(?:2D)?\.\w+All\s*\(|\bPhysics\.Overlap(?:Sphere|Box|Capsule)\s*\(")
# `x.tag == "Enemy"` / `"Enemy" == x.tag` / bare `tag == "..."`; the receiver is checked against Unity types.
TAG_COMPARE = re.compile(r"(?:(?<!\w)(\w+)\s*\.\s*|(?<![\w.]))tag\s*[!=]=\s*\"\"|\"\"\s*[!=]=\s*(?:(\w+)\s*\.\s*)?tag\b")
TAG_RECEIVERS = {None, "this", "gameObject", "transform", "collider", "other"}
STRING_CALL = re.compile(r"(?:(?<![\w.])|\bthis\.)(SendMessage|SendMessageUpwards|BroadcastMessage|Invoke|InvokeRepeating|"
                         r"CancelInvoke|StartCoroutine|StopCoroutine)\s*\(\s*\"\"")
NEW_CALL = re.compile(r"\bnew\s+(\w+)\s*\(")

# (code, severity, pattern, applies(version), message)
VERSION_RULES = [
    ("obsolete-api", "warning", re.compile(r"\bFindObjects?OfType\b"),
     lambda v: v >= (2023, 1, 0),
     "FindObjectOfType/FindObjectsOfType are obsolete since Unity 2023.1. Use FindFirstObjectByType<T>() "
     "(or the faster FindAnyObjectByType<T>() when any instance will do) and FindObjectsByType<T>(FindObjectsSortMode.None)."),
    ("api-too-new", "error", re.compile(r"\b(FindFirstObjectByType|FindAnyObjectByType|FindObjectsByType)\b"),
     lambda v: v < (2021, 3, 0),
     "Doesn't exist in this Unity version (added in 2023.1, backported to late 2021.3/2022.2 patches). Use FindObjectOfType<T>()."),
    ("obsolete-api", "warning", re.compile(r"\bPhysicMaterial(Combine)?\b"),
     lambda v: v >= (6000, 0, 0),
     "Unity 6 renamed PhysicMaterial to PhysicsMaterial (and PhysicMaterialCombine to PhysicsMaterialCombine)."),
    ("api-too-new", "error", re.compile(r"\bPhysicsMaterial(Combine)?\b"),
     lambda v: v < (6000, 0, 0),
     "PhysicsMaterial is the Unity 6 name. Before Unity 6 the 3D class is PhysicMaterial (PhysicsMaterial2D is fine)."),
    ("api-too-new", "error", re.compile(r"\bAwaitable\b"),
     lambda v: v < (2023, 1, 0),
     "Awaitable was added in Unity 2023.1. Use a coroutine (IEnumerator + StartCoroutine) in this project."),
    ("api-too-new", "error", re.compile(r"\bdestroyCancellationToken\b"),
     lambda v: v < (2022, 2, 0),
     "MonoBehaviour.destroyCancellationToken was added in Unity 2022.2. Create and cancel a CancellationTokenSource in OnDestroy."),
    ("obsolete-api", "warning", re.compile(r"\bnew\s+WWW\s*\("),
     lambda v: True, "WWW is obsolete. Use UnityWebRequest (UnityEngine.Networking) and dispose it."),
    ("obsolete-api", "warning", re.compile(r"\bApplication\.(LoadLevel|LoadLevelAsync|LoadLevelAdditive|loadedLevel|loadedLevelName|levelCount)\b"),
     lambda v: True, "Application.LoadLevel* is obsolete. Use SceneManager.LoadScene / LoadSceneAsync (UnityEngine.SceneManagement)."),
    ("obsolete-api", "warning", re.compile(r"\bvoid\s+OnLevelWasLoaded\s*\("),
     lambda v: True, "OnLevelWasLoaded is deprecated. Subscribe to SceneManager.sceneLoaded instead."),
    ("removed-api", "error", re.compile(r"\b(GUIText|GUITexture)\b"),
     lambda v: v >= (2019, 3, 0), "GUIText/GUITexture were removed in Unity 2019.3. Use UI Toolkit, uGUI or TextMeshPro."),
]
RB_OLD = {"velocity": "linearVelocity", "drag": "linearDamping", "angularDrag": "angularDamping"}
RB_NEW = {"linearVelocity", "linearVelocityX", "linearVelocityY", "linearDamping", "angularDamping"}


def base_name(bases: str | None) -> str | None:
    if not bases:
        return None
    m = re.match(r"\s*([\w.]+)", bases)
    return m.group(1).split(".")[-1] if m else None


def class_kind(name: str, index: dict[str, str | None]) -> str | None:
    seen = set()
    while name and name not in seen:
        if name in UNITY_BASES:
            return UNITY_BASES[name]
        seen.add(name)
        name = index.get(name)
    return None


def build_class_index(files: list[Path]) -> dict[str, str | None]:
    index: dict[str, str | None] = {}
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        sc = CodeScanner()
        for line in text.splitlines():
            m = CLASS_DECL.search(sc.strip(line))
            if m:
                index.setdefault(m.group("name"), base_name(m.group("bases")))
    return index


def has_package(info: dict, spec: str) -> tuple[bool, str | None]:
    """spec: 'a|b>=2'. Returns (installed, version of the first matching package)."""
    for alt in spec.split("|"):
        name, _, minimum = alt.partition(">=")
        if name in info["packages"]:
            ver = info["packages"][name]
            if minimum and (major_of(ver) is None or major_of(ver) < int(minimum)):
                continue
            return True, ver
    return False, None


# ---------------------------------------------------------------- per-file lint

def lint_file(path: Path, rel: str, info: dict, index: dict, out: list[Finding]) -> None:
    try:
        raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as e:
        out.append(Finding("error", "read-failed", rel, 0, str(e)))
        return
    version = parse_version(info["unity_version"])
    handler = info["input_handler"]
    object_types = BUILTIN_OBJECT_TYPES | {n for n in index if class_kind(n, index)}
    scanner, guards = CodeScanner(), Guards()
    code = []
    for raw in raw_lines:
        if not scanner.in_block and guards.feed(raw):
            code.append(("", True, False, False))
            continue
        code.append((scanner.strip(raw), False, guards.requires("ENABLE_LEGACY_INPUT_MANAGER")
                     or guards.requires("UNITY_EDITOR"), guards.version_guarded()))

    reported: set[tuple[str, int]] = set()

    def add(sev, c, no, msg):
        if (c, no) not in reported:  # one finding per code and line
            reported.add((c, no))
            out.append(Finding(sev, c, rel, no, msg))

    # Variable names typed as Unity objects / rigidbodies in this file (scopes are ignored).
    joined = "\n".join(c for c, *_ in code)
    alt = "|".join(sorted(object_types, key=len, reverse=True))
    obj_vars, rb_vars = set(), set()
    for m in re.finditer(r"(?<![\w.<,])(" + alt + r")\s+(\w+)\s*(?=[;=,)])", joined):
        obj_vars.add(m.group(2))
        if m.group(1) in RIGIDBODY_TYPES:
            rb_vars.add(m.group(2))
    for m in re.finditer(r"\bvar\s+(\w+)\s*=\s*(?:[\w.]+\.)?(?:GetComponent\w*|Find\w*ObjectByType|FindObjectOfType)\s*<\s*(\w+)\s*>", joined):
        obj_vars.add(m.group(1))
        if m.group(2) in RIGIDBODY_TYPES:
            rb_vars.add(m.group(1))
    obj_vars -= {"this", "base"}
    tag_is_local = re.search(r"\b(?:string|var)\s+tag\b", joined) is not None
    # GetComponent results: in the Editor a missing component comes back as a "fake null" object.
    lookup = r"GetComponent\w*\s*<\s*\w+\s*>\s*\(\s*\)"
    null_re = None
    if obj_vars:
        names = "|".join(sorted(map(re.escape, obj_vars), key=len, reverse=True))
        null_re = re.compile(rf"(?:(?<![\w.])(?:this\.)?(?:{names})\b|{lookup})\s*(\?\.|\?\?=?|\bis\s+(?:not\s+)?null\b)")
    else:
        null_re = re.compile(rf"{lookup}\s*(\?\.|\?\?=?)")
    rb_expr = r"(?:GetComponent\s*<\s*Rigidbody(?:2D)?\s*>\s*\(\s*\)"
    if rb_vars:
        rb_expr += "|(?<![\\w.])(?:this\\.)?(?:" + "|".join(sorted(map(re.escape, rb_vars), key=len, reverse=True)) + r")\b"
    rb_expr += ")"
    rb_old_re = re.compile(rb_expr + r"\s*\.\s*(velocity|drag|angularDrag)\b")
    rb_new_re = re.compile(rb_expr + r"\s*\.\s*(" + "|".join(RB_NEW) + r")\b")

    # Brace tracking for namespaces, classes and per-frame methods.
    stack: list[str] = []
    pending_ns = False
    method = None    # {"name", "start", "depth", "lines": [(no, body_text)]}
    pending = None   # per-frame method declared, waiting for its "{"
    top_classes = []

    def close_method(m):
        body = "".join(t for _, t in m["lines"])
        if not re.sub(r"[\s{};]", "", body):
            add("info", "empty-unity-message", m["start"],
                f"Empty {m['name']}(): Unity still calls it every frame. Delete it.")
            return
        if m["name"] in ("Update", "LateUpdate") and "deltaTime" not in body and "DeltaTime" not in body:
            for no, t in m["lines"]:
                if TRANSFORM_MOVE.search(t):
                    add("warning", "frame-dependent-movement", no,
                        f"Moves the transform in {m['name']}() without Time.deltaTime, so speed depends on frame "
                        "rate. Multiply by Time.deltaTime.")
                    break

    def per_frame_rules(name, no, t):
        if GET_COMPONENT.search(t) and "??=" not in t:  # `x ??= GetComponent<T>()` caches
            add("warning", "get-component-per-frame", no,
                f"GetComponent in {name}() runs every frame. Cache the result in Awake().")
        if FIND_CALL.search(t):
            add("warning", "find-per-frame", no,
                f"Find calls in {name}() search the whole scene every frame. Find once in Awake/Start "
                "or assign the reference in the Inspector.")
        if name in ("Update", "LateUpdate") and FORCE_CALL.search(t) and not ONE_SHOT_FORCE.search(t):
            add("warning", "physics-in-update", no,
                f"Continuous physics in {name}(): forces and MovePosition belong in FixedUpdate(). Read input "
                "in Update, apply it in FixedUpdate (a one-shot ForceMode.Impulse is fine in Update).")
        if ALLOC.search(t):
            add("info", "alloc-per-frame", no,
                f"Allocates on every call in {name}() (GC spikes). Reuse a field or buffer "
                "(NonAlloc physics queries in 3D, the List/array overloads in 2D).")

    for no, (line, is_directive, input_guarded, ver_guarded) in enumerate(code, 1):
        if is_directive:
            continue
        if re.search(r"\bnamespace\s+[\w.]+", line) and not re.search(r"\bnamespace\s+[\w.]+\s*;", line):
            pending_ns = True

        um = USING.match(line)
        if um:
            check_using(um.group(1), no, info, add)

        cm = CLASS_DECL.search(line)
        if cm and len(stack) == stack.count("ns"):
            # abstract classes can't be attached; partial classes are split across files on purpose
            skip = bool(re.search(r"\b(abstract|partial)\b", cm.group("mods")))
            top_classes.append((cm.group("name"), no, skip, bool(cm.group("generic"))))

        if handler == 1 and not input_guarded and LEGACY_INPUT.search(line):
            add("error", "legacy-input", no,
                "UnityEngine.Input with Active Input Handling = Input System Package (New): this throws "
                "InvalidOperationException at runtime. Use the Input System (Keyboard.current, InputAction), "
                "or set Active Input Handling to Both.")

        if version and not ver_guarded:
            for code_, sev, pat, applies, msg in VERSION_RULES:
                if applies(version) and pat.search(line):
                    add(sev, code_, no, msg)
            if version >= (6000, 0, 0):
                for m in rb_old_re.finditer(line):
                    add("warning", "unity6-rename", no,
                        f"Unity 6 renamed Rigidbody.{m.group(1)} to {RB_OLD[m.group(1)]} (same for Rigidbody2D). "
                        "The old name is obsolete.")
            else:
                for m in rb_new_re.finditer(line):
                    add("error", "api-too-new", no,
                        f"Rigidbody.{m.group(1)} is the Unity 6 name and doesn't compile in {info['unity_version']}. "
                        "Use velocity / drag / angularDrag.")

        for m in null_re.finditer(line):
            add("warning", "unity-null-check", no,
                f"`{m.group(1)}` on a UnityEngine.Object skips Unity's null check, so a destroyed object counts as "
                "not null. Use `if (obj != null)` / `if (obj)` or TryGetComponent.")

        for m in TAG_COMPARE.finditer(line):
            recv = m.group(1) or m.group(2)
            if recv is None and tag_is_local:
                continue
            if recv in TAG_RECEIVERS or recv in obj_vars:
                add("warning", "tag-compare", no, "Comparing .tag allocates a string. Use CompareTag(\"Enemy\").")
                break

        sm = STRING_CALL.search(line)
        if sm:
            add("info", "string-method-name", no,
                f"{sm.group(1)} with a string name breaks silently on rename. Call the method directly, "
                "pass the IEnumerator, or use nameof(Method).")

        for m in NEW_CALL.finditer(line):
            kind = class_kind(m.group(1), index)
            if kind == "component":
                add("error", "new-monobehaviour", no,
                    f"`new {m.group(1)}()` creates a broken MonoBehaviour (Unity logs a warning and it never runs). "
                    "Use gameObject.AddComponent<T>() or Instantiate a prefab.")
            elif kind in ("asset", "editor"):
                add("warning", "new-scriptableobject", no,
                    f"`new {m.group(1)}()` on a ScriptableObject. Use ScriptableObject.CreateInstance<{m.group(1)}>().")

        # ---- per-frame methods: collect the part of the line that lies inside the body
        open_from = 0
        if method is None and pending is None:
            pm = PER_FRAME_DECL.search(line)
            rest = line[pm.end():] if pm else ""
            if pm and not re.match(r"\s*;", rest):  # skip bodiless `void Update();`
                if "=>" in rest and "{" not in rest.split("=>", 1)[0]:
                    expr = rest.split("=>", 1)[1]
                    per_frame_rules(pm.group(1), no, expr)
                    close_method({"name": pm.group(1), "start": no, "lines": [(no, expr)]})
                else:
                    pending, open_from = {"name": pm.group(1), "start": no, "lines": []}, pm.end()
        body_chars: list[str] = []
        closed = None
        for i, ch in enumerate(line):
            if ch == "{":
                if pending is not None and i >= open_from:
                    method, pending = dict(pending, depth=len(stack)), None
                    stack.append("x")
                    continue
                if method is not None:
                    body_chars.append(ch)
                stack.append("ns" if pending_ns else "x")
                pending_ns = False
            elif ch == "}":
                if stack:
                    stack.pop()
                if method is not None and len(stack) <= method["depth"]:
                    closed, method = method, None
                    continue
                if method is not None:
                    body_chars.append(ch)
            elif method is not None:
                body_chars.append(ch)
        target = closed or method
        body = "".join(body_chars)
        if target is not None and body.strip():
            target["lines"].append((no, body))
            per_frame_rules(target["name"], no, body)
        if closed is not None:
            close_method(closed)

    # ---- file / class name
    stem = path.stem
    unity_classes = [(n, no) for n, no, skip, generic in top_classes
                     if not skip and not generic and class_kind(n, index) in ("component", "asset")]
    if unity_classes and stem not in {n for n, *_ in top_classes}:
        name, no = unity_classes[0]
        kind = "MonoBehaviour" if class_kind(name, index) == "component" else "ScriptableObject"
        add("warning", "class-file-name", no,
            f"{name} is a {kind} in {path.name}, and no class in the file is named {stem}. Unity links a script "
            f"asset to the class named like the file, so {name} can't be added in the Inspector or saved in "
            f"scenes, prefabs or assets (AddComponent at runtime still works). Rename the file to {name}.cs "
            f"(move its .meta too) or give it its own file.")


def check_using(ns: str, no: int, info: dict, add) -> None:
    if not info["manifest"] and not info["lock"]:
        return
    for prefix, spec, pred in PACKAGE_NAMESPACES:
        if ns != prefix and not ns.startswith(prefix + "."):
            continue
        version = parse_version(info["unity_version"])
        if prefix in BUILT_IN_SINCE and version and version >= BUILT_IN_SINCE[prefix]:
            return
        installed, ver = has_package(info, spec)
        pkg = spec.split("|")[0].split(">=")[0]
        if not installed:
            sev = "error" if info["lock"] else "warning"
            extra = "" if info["lock"] else " (no packages-lock.json, so it might come in as a dependency of another package)"
            add(sev, "missing-package", no, f"`using {ns};` needs the {pkg} package, which isn't installed{extra}. "
                                            "Add it in Package Manager, or don't use it.")
        elif pred is not None and major_of(ver) is not None and not pred(major_of(ver)):
            add("error", "package-version", no, f"`using {ns};` doesn't exist in {pkg} {ver}. {CINEMACHINE_HINT.get(prefix, '')}")
        elif prefix == "UnityEngine.InputSystem" and info["input_handler"] == 0:
            add("warning", "input-system-disabled", no,
                "Active Input Handling is Input Manager (Old), so the Input System gets no input (Keyboard.current is null). "
                "Set Project Settings > Player > Active Input Handling to Input System Package or Both.")
        return


# ---------------------------------------------------------------- serialized fields of C# classes

# Unity bases whose own serialized data is only the base keys every block has.
ROOT_BASES = {"MonoBehaviour", "ScriptableObject", "StateMachineBehaviour"}
FIELD_MODIFIERS = {"public", "private", "protected", "internal", "static", "readonly", "const", "volatile",
                   "new", "unsafe", "fixed", "required", "event", "extern"}
FSA_RAW = re.compile(r"FormerlySerializedAs\s*\(\s*(?:oldName\s*:\s*)?@?\"((?:[^\"\\]|\\.)*)\"\s*\)")
FSA_TOKEN = re.compile(r"FSA__([0-9a-f]+)")
ATTRIBUTE = re.compile(r"\[[^\[\]]*\]")


def _first_assignment(s: str) -> int:
    """Index of the first `=` that is an assignment (not `=>`, `==`, `<=`, `>=`, `!=`), or -1."""
    for i, ch in enumerate(s):
        if ch == "=" and s[i + 1:i + 2] not in ("=", ">") and s[i - 1:i] not in ("=", "<", ">", "!"):
            return i
    return -1


def _split_declarators(s: str) -> list[str]:
    """Split `int a = 1, b` at top-level commas. `<>` count as brackets only before the `=`."""
    parts, depth, cur, in_init = [], 0, [], False
    for i, ch in enumerate(s):
        if ch in "([{" or (ch == "<" and not in_init):
            depth += 1
        elif ch in ")]}" or (ch == ">" and not in_init):
            depth -= 1
        elif ch == "=" and depth == 0 and s[i + 1:i + 2] not in ("=", ">") and s[i - 1:i] not in ("=", "!"):
            in_init = True
        elif ch == "," and depth == 0:
            parts.append("".join(cur))
            cur, in_init = [], False
            continue
        cur.append(ch)
    parts.append("".join(cur))
    return parts


def _strip_attributes(s: str) -> str:
    """Remove `[...]` groups: attributes, and harmlessly array brackets (`int[] a` -> `int  a`)."""
    while ATTRIBUTE.search(s):
        s = ATTRIBUTE.sub(" ", s)
    return s


def _member(stmt: str, line: int, rec: dict) -> None:
    """Record the fields a class-level statement ending in `;` declares."""
    attrs = " ".join(ATTRIBUTE.findall(stmt))
    stmt = _strip_attributes(stmt)
    eq = _first_assignment(stmt)
    decl = stmt if eq < 0 else stmt[:eq]
    if "(" in decl or "=>" in stmt or "operator" in decl:
        return
    words = re.findall(r"[\w.]+", decl)
    mods = {w for w in words if w in FIELD_MODIFIERS}
    if len([w for w in words if w not in FIELD_MODIFIERS]) < 2:  # needs a type and a name
        return
    if mods & {"static", "const", "event"}:
        return
    serialized = ("SerializeField" in attrs or "SerializeReference" in attrs or "public" in mods) \
        and "readonly" not in mods and "NonSerialized" not in attrs
    names = []
    for part in _split_declarators(stmt):
        eq = _first_assignment(part)
        m = re.search(r"(\w+)\s*(?:\[[^\]]*\]\s*)?$", part if eq < 0 else part[:eq])
        if m:
            names.append(m.group(1))
    for n in names:
        rec["fields"][n] = (line, serialized)
    for old in FSA_TOKEN.findall(attrs):
        if names:
            rec["former"][bytes.fromhex(old).decode("utf-8")] = names[0]


def parse_types(text: str) -> list[dict]:
    """Classes in a C# file with their base and instance fields.
    Returns [{"name", "base", "line", "fields": {name: (line, serialized)}, "former": {old: new}}]."""
    text = FSA_RAW.sub(lambda m: "FormerlySerializedAs(FSA__" + m.group(1).encode("utf-8").hex() + ")", text)
    sc = CodeScanner()
    lines = []
    for raw in text.splitlines():
        s = sc.strip(raw)
        lines.append("" if s.lstrip().startswith("#") else s)
    records: list[dict] = []
    stack: list = []  # dict (class record) | "init" | "other"
    stmt: list[str] = []
    stmt_line = 0

    def at_member_level() -> bool:
        return bool(stack) and isinstance(stack[-1], dict)

    def at_stmt_level() -> bool:  # top level, namespace or class body: statements are collected here
        return not stack or stack[-1] in ("ns", "init") or isinstance(stack[-1], dict)

    for no, line in enumerate(lines, 1):
        for ch in line + "\n":
            if ch == "{":
                if stack and stack[-1] == "init":
                    stack.append("init")
                    stmt.append(ch)
                    continue
                if not at_stmt_level():
                    stack.append("other")
                    continue
                s = "".join(stmt)
                cm = CLASS_DECL.search(s + "{")
                if cm and re.search(r"\bclass\s+" + cm.group("name"), s):
                    rec = {"name": cm.group("name"), "base": base_name(cm.group("bases")), "line": stmt_line or no,
                           "fields": {}, "former": {}}
                    records.append(rec)
                    stack.append(rec)
                elif re.search(r"\bnamespace\s+[\w.]+\s*$", s):
                    stack.append("ns")
                elif at_member_level() and _first_assignment(bare := _strip_attributes(s)) >= 0 \
                        and "=>" not in bare and "(" not in bare[:_first_assignment(bare)]:
                    stack.append("init")  # field initializer: `= new List<int> { 1 }`, `= { 1, 2 }`
                    stmt.append(ch)
                    continue
                else:
                    if at_member_level():
                        bare = _strip_attributes(s)
                        pm = re.search(r"(\w+)\s*$", bare)
                        if pm and re.search(r"\[\s*field\s*:[^\]]*\bSerializeField\b", s) and "(" not in bare:
                            name = f"<{pm.group(1)}>k__BackingField"
                            stack[-1]["fields"][name] = (stmt_line or no, True)
                            for old in FSA_TOKEN.findall(s):
                                stack[-1]["former"][bytes.fromhex(old).decode("utf-8")] = name
                    stack.append("other")
                stmt, stmt_line = [], 0
            elif ch == "}":
                popped = stack.pop() if stack else None
                if popped == "init":
                    stmt.append(ch)
                    continue
                if at_stmt_level():
                    stmt, stmt_line = [], 0
            elif ch == ";":
                if stack and stack[-1] == "init":
                    stmt.append(ch)
                    continue
                if at_member_level():
                    _member(" ".join("".join(stmt).split()), stmt_line or no, stack[-1])
                if at_stmt_level():
                    stmt, stmt_line = [], 0
            elif at_stmt_level():
                if not stmt_line and not ch.isspace():
                    stmt_line = no
                stmt.append(ch)
    return records


def _class_fields(name: str, types: dict[str, list[dict]], seen: set[str] | None = None):
    """(serialized names, declared names, former names) of a class and its bases, or None if a base
    isn't a project class or a root Unity base (its serialized fields are unknown)."""
    if name in ROOT_BASES:
        return set(), set(), set()
    recs = types.get(name)
    seen = seen or set()
    if not recs or name in seen:
        return None
    seen.add(name)
    serialized, declared, former = set(), set(), set()
    bases = {r["base"] for r in recs if r["base"]}
    if not bases:
        return None
    for b in bases:
        sub = _class_fields(b, types, seen)
        if sub is None:
            return None
        serialized |= sub[0]
        declared |= sub[1]
        former |= sub[2]
    for r in recs:
        for f, (_, ser) in r["fields"].items():
            declared.add(f)
            if ser:
                serialized.add(f)
        former |= set(r["former"])
    return serialized, declared, former


# ---------------------------------------------------------------- serialized data in assets
# Scenes, prefabs and ScriptableObject assets store each serialized field under its name. A field
# renamed in C# without [FormerlySerializedAs("old")] no longer matches the stored name: Unity loads
# the default instead and the saved value is lost.

YAML_ASSET_EXTS = (".prefab", ".unity", ".asset")
# Keys every MonoBehaviour / ScriptableObject block has; not user fields.
BASE_KEYS = {
    "m_ObjectHideFlags", "m_CorrespondingSourceObject", "m_PrefabInstance", "m_PrefabAsset",
    "m_PrefabParentObject", "m_PrefabInternal", "m_GameObject", "m_Enabled", "m_EditorHideFlags",
    "m_Script", "m_Name", "m_EditorClassIdentifier", "references",
}
YAML_HEADER = re.compile(r"^--- !u!(\d+) &(-?\d+)(\s+stripped)?")
YAML_KEY = re.compile(r"^  ([^\s:#\-][^:]*):(?:\s|$)")
YAML_GUID = re.compile(r"guid:\s*([0-9a-fA-F]{32})")
YAML_TARGET = re.compile(r"^\s*- target:\s*\{fileID:\s*(-?\d+),\s*guid:\s*([0-9a-fA-F]{32})")
YAML_PROPERTY = re.compile(r"^\s*propertyPath:\s*(\S+)")


def _read_guid(meta: Path) -> str | None:
    try:
        with meta.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = re.match(r"guid:\s*([0-9a-fA-F]{32})", line)
                if m:
                    return m.group(1).lower()
    except OSError:
        pass
    return None


def iter_yaml_assets(root: Path):
    for dirpath, dirnames, filenames in os.walk(root / "Assets"):
        dirnames[:] = sorted(d for d in dirnames if not unity_hidden(d))
        for f in sorted(filenames):
            if f.endswith(YAML_ASSET_EXTS) and not unity_hidden(f):
                yield Path(dirpath) / f


def scan_assets(root: Path):
    """Read every text scene, prefab and .asset once.
    Returns (blocks, overrides, objects): blocks = [(rel, script_guid, {key: line})] for each
    MonoBehaviour/ScriptableObject; overrides = [(rel, line, target_fileID, target_asset_guid, field)]
    from prefab instances; objects = {asset_guid: {fileID: script_guid}}."""
    blocks, overrides, objects = [], [], {}
    for path in iter_yaml_assets(root):
        try:
            with path.open(encoding="utf-8", errors="replace") as fh:
                if not fh.readline().startswith("%YAML"):
                    continue  # binary serialization
                text = fh.read()
        except OSError:
            continue
        rel = path.relative_to(root).as_posix()
        own = {}
        cls = file_id = None
        script = None
        keys: dict[str, int] = {}
        target = None

        def flush():
            if cls == "114" and script:
                blocks.append((rel, script, keys))
                own[file_id] = script

        for no, line in enumerate(text.splitlines(), 2):
            h = YAML_HEADER.match(line)
            if h:
                flush()
                cls, file_id, script, keys, target = h.group(1), h.group(2), None, {}, None
                if h.group(3):
                    cls = "stripped"
                continue
            if cls == "114":
                k = YAML_KEY.match(line)
                if k:
                    key = k.group(1).strip()
                    if key == "m_Script":
                        g = YAML_GUID.search(line)
                        script = g.group(1).lower() if g else None
                    keys.setdefault(key, no)
            elif cls == "1001":
                t = YAML_TARGET.match(line)
                if t:
                    target = (t.group(1), t.group(2).lower())
                    continue
                p = YAML_PROPERTY.match(line)
                if p and target:
                    field = p.group(1).split(".")[0]
                    if "[" not in field:
                        overrides.append((rel, no, target[0], target[1], field))
                    target = None
        flush()
        guid = _read_guid(Path(str(path) + ".meta"))
        if guid:
            objects[guid] = own
    return blocks, overrides, objects


def _looks_renamed(old: str, new: str) -> bool:
    a, b = old.lower().lstrip("_").removeprefix("m_"), new.lower().lstrip("_").removeprefix("m_")
    it = iter(b)
    if all(c in it for c in a):  # spd -> moveSpeed, hp -> maxHp
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.6


def check_serialized_data(root: Path, files: list[Path], report: set[Path], out: list[Finding]) -> None:
    """Fields saved in assets that the script no longer declares (renamed without FormerlySerializedAs)."""
    scripts: dict[str, list[Path]] = {}
    for f in files:
        g = _read_guid(Path(str(f) + ".meta"))
        if g:
            scripts.setdefault(g, []).append(f)
    if not scripts:
        return
    blocks, overrides, objects = scan_assets(root)
    if not blocks and not overrides:
        return
    types: dict[str, list[dict]] = {}
    per_file: dict[Path, list[dict]] = {}
    for paths in scripts.values():
        for p in paths:
            per_file.setdefault(p, [])
    for f in files:
        try:
            recs = parse_types(f.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        per_file[f] = recs
        for r in recs:
            types.setdefault(r["name"], []).append(r)

    # script guid -> stored key -> [(asset rel, line)], and the key sets of whole blocks
    uses: dict[str, dict[str, list[tuple[str, int]]]] = {}
    full: dict[str, list[set[str]]] = {}
    for rel, guid, keys in blocks:
        full.setdefault(guid, []).append(set(keys))
        for k, no in keys.items():
            uses.setdefault(guid, {}).setdefault(k, []).append((rel, no))
    for rel, no, fid, asset, field in overrides:
        guid = objects.get(asset, {}).get(fid)
        if guid:
            uses.setdefault(guid, {}).setdefault(field, []).append((rel, no))

    for guid, keys in sorted(uses.items()):
        paths = scripts.get(guid)
        if not paths or len(paths) != 1 or paths[0] not in report:
            continue  # unknown, package or duplicate GUID (unity-project-hygiene reports those)
        path = paths[0]
        cls = next((r for r in per_file.get(path, []) if r["name"] == path.stem), None)
        if cls is None:
            continue
        info = _class_fields(cls["name"], types)
        if info is None:
            continue
        serialized, declared, former = info
        rel = path.relative_to(root).as_posix()
        for key, where in sorted(keys.items()):
            if key in BASE_KEYS or key in serialized or key in former:
                continue
            # Rename candidates: serialized fields that no block storing `key` stores yet. Prefab
            # overrides list only changed fields, so without a whole block go by the names alone.
            with_key = [ks for ks in full.get(guid, []) if key in ks]
            if with_key:
                missing = set(serialized).difference(*with_key)
            else:
                missing = {f for f in serialized if _looks_renamed(key, f)}
            likely = sorted(f for f in missing if _looks_renamed(key, f))
            pick = likely[0] if len(likely) == 1 else (sorted(missing)[0] if len(missing) == 1 else None)
            assets = sorted({w[0] for w in where})
            shown = ", ".join(f"{a}:{n}" for a, n in sorted(where)[:3])
            more = f" and {len(where) - 3} more" if len(where) > 3 else ""
            saved = (f"`{key}` is saved in {len(assets)} asset{'s' if len(assets) != 1 else ''} ({shown}{more}), "
                     f"but {cls['name']} has no serialized field named {key}")
            if key in declared:
                saved += " (it is no longer serialized: private without [SerializeField], readonly or [NonSerialized])"
            line = cls["line"]
            if pick:
                own = next((r["fields"][pick][0] for r in per_file[path] if r["name"] == cls["name"]
                            and pick in r["fields"]), None)
                line = own or line
                out.append(Finding("warning", "renamed-serialized-field", rel, line,
                    f"{saved}. If {pick} is its new name, add [FormerlySerializedAs(\"{key}\")] "
                    f"(using UnityEngine.Serialization;) to {pick}. Without it those assets load {pick} with its "
                    "default value and the saved values are lost."))
            elif missing:
                out.append(Finding("warning", "renamed-serialized-field", rel, line,
                    f"{saved}. If it was renamed to one of {', '.join(sorted(missing))}, add "
                    f"[FormerlySerializedAs(\"{key}\")] (using UnityEngine.Serialization;) to that field. Without "
                    "it those assets load the field with its default value and the saved values are lost."))
            else:
                out.append(Finding("info", "stale-serialized-field", rel, line,
                    f"{saved}, so Unity ignores the saved value. Fine if the field was removed on purpose; if it "
                    f"was renamed, add [FormerlySerializedAs(\"{key}\")] to the new field."))


# ---------------------------------------------------------------- project lint

def lint_project(root: Path, only: list[str] | None = None, include_plugins: bool = False) -> dict:
    root = root.resolve()
    if not (root / "Assets").is_dir() or not (root / "ProjectSettings").is_dir():
        raise FileNotFoundError(f"{root} has no Assets/ and ProjectSettings/ - not a Unity project")
    info = read_project(root)
    files = list(iter_scripts(root))
    index = build_class_index(files)
    wanted = None
    if only:
        wanted = {(root / p).resolve() if not Path(p).is_absolute() else Path(p).resolve() for p in only}
    findings: list[Finding] = []
    scanned = 0
    reported: set[Path] = set()
    for f in files:
        rel = f.relative_to(root).as_posix()
        if wanted is not None:
            if not any(f.resolve() == w or w in f.resolve().parents for w in wanted):
                continue
        elif not include_plugins and rel.lower().startswith("assets/plugins/"):
            continue
        scanned += 1
        reported.add(f)
        before = len(findings)
        lint_file(f, rel, info, index, findings)
        for x in findings[before:]:
            x.file = x.file or rel
    check_serialized_data(root, files, reported, findings)
    sev_order = {"error": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda x: (sev_order[x.severity], x.file, x.line))
    summary = {s: sum(1 for x in findings if x.severity == s) for s in ("error", "warning", "info")}
    return {
        "project": str(root),
        "unity_version": info["unity_version"],
        "input_handling": INPUT_HANDLING.get(info["input_handler"]),
        "packages": len(info["packages"]),
        "scripts_scanned": scanned,
        "summary": summary,
        "findings": [asdict(x) for x in findings],
    }


def github_annotation(project: Path, finding: dict) -> str:
    """Format one GitHub Actions workflow command for this finding."""
    def escape(value: str) -> str:
        return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

    def property_value(value: str) -> str:
        return escape(value).replace(":", "%3A").replace(",", "%2C")

    level = {"error": "error", "warning": "warning", "info": "notice"}[finding["severity"]]
    file = (project / finding["file"]).as_posix()
    props = [f"file={property_value(file)}"]
    if finding.get("line"):
        props.append(f"line={finding['line']}")
    props.append(f"title={property_value(finding['code'])}")
    return f"::{level} {','.join(props)}::{escape(finding['message'])}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", nargs="?", default=".")
    formats = ap.add_mutually_exclusive_group()
    formats.add_argument("--format", choices=("text", "json", "github"), default="text",
                         help="output format (default: text)")
    formats.add_argument("--json", dest="format", action="store_const", const="json",
                         help="alias for --format json")
    ap.add_argument("--only", nargs="+", metavar="PATH", help="lint only these files or folders (relative to the project)")
    ap.add_argument("--include-plugins", action="store_true", help="also lint Assets/Plugins (usually third-party code)")
    ap.add_argument("--max", type=int, default=200, help="max findings to print in text mode")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Windows consoles: don't crash on non-ASCII paths
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        rep = lint_project(Path(a.project), a.only, a.include_plugins)
    except FileNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.format == "json":
        print(json.dumps(rep, indent=1))
    elif a.format == "github":
        workspace = Path(os.environ.get("GITHUB_WORKSPACE") or Path.cwd()).resolve()
        project = Path(rep["project"])
        if project.is_relative_to(workspace):
            project = project.relative_to(workspace)
        for finding in rep["findings"]:
            print(github_annotation(project, finding))
    else:
        s = rep["summary"]
        print(f"Unity {rep['unity_version'] or '?'}, input: {rep['input_handling'] or '?'}, "
              f"{rep['packages']} packages, {rep['scripts_scanned']} scripts")
        print(f"{s['error']} errors, {s['warning']} warnings, {s['info']} info")
        for f in rep["findings"][: a.max]:
            loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
            print(f"  [{f['severity']}] {loc} {f['code']}: {f['message']}")
        if len(rep["findings"]) > a.max:
            print(f"  ... {len(rep['findings']) - a.max} more (use --json for all)")
    return 1 if rep["summary"]["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
