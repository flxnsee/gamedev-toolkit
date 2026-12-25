#!/usr/bin/env python3
"""Render real checker output on the test fixtures as terminal-style SVGs for the README.

  python tools/make_demo_svg.py      # writes docs/demo-*.svg

Every line comes from the checker's actual report. If a picked finding disappears, the
script fails instead of drawing something the tool no longer prints. CI regenerates the
images and fails if they differ from the committed ones.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"

MAX_COLS = 112
CHAR_W = 7.83   # Consolas-ish advance at 13px
LINE_H = 21
PAD_X, PAD_TOP = 22, 58

COLORS = {
    "bg": "#0d1117", "bar": "#161b22", "border": "#30363d", "text": "#c9d1d9",
    "dim": "#8b949e", "prompt": "#3fb950", "error": "#f85149", "warning": "#d29922",
    "path": "#79c0ff", "code": "#d2a8ff", "title": "#8b949e", "info": "#8b949e",
}


def load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def clip(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def first_sentence(s: str) -> str:
    return re.split(r"(?<=[.!?])\s", s, maxsplit=1)[0]


def finding_rows(findings: list[dict], pick: list[tuple], path_key: str, shorten: bool) -> list[list[tuple[str, str]]]:
    by_key = {(f["code"], f[path_key], f.get("line")): f for f in findings}
    missing = [k for k in pick if k not in by_key]
    if missing:
        raise SystemExit(f"error: findings not in report: {missing}")
    rows = []
    for key in pick:
        f = by_key[key]
        sev = f["severity"]
        loc = f"{f[path_key]}:{f['line']}" if f.get("line") else f[path_key]
        head = f"  [{sev}] "
        if shorten:
            # long paths: location and code on one line, the message's first sentence below it
            indent = " " * 6  # the same for errors and warnings
            rows.append([(sev, head), ("path", loc), ("text", " "), ("code", f["code"])])
            rows.append([("text", indent + clip(first_sentence(f["message"]), MAX_COLS - len(indent)))])
            continue
        used = len(head) + len(loc) + 1 + len(f["code"]) + 2
        rows.append([(sev, head), ("path", loc), ("text", " "), ("code", f["code"]), ("text", ": "),
                     ("text", clip(f["message"], MAX_COLS - used))])
    rows.append([("dim", f"  … {len(findings) - len(pick)} more")])
    return rows


# ---------------------------------------------------------------- demos

def godot_demo():
    lint = load("plugins/godot/skills/godot-project-lint/scripts/godot_lint.py", "godot_lint")
    rep = lint.lint_project(FIX / "godot4_project")
    s, st = rep["summary"], rep["stats"]
    rows = [
        [("prompt", "$ "), ("text", "python godot_lint.py tests/fixtures/godot4_project")],
        [("text", f"Godot {rep['godot_major']} project: {st['gd_files']} scripts, {st['scenes']} scenes, "
                  f"{st['resources']} resources, {rep['references_checked']} res:// references checked")],
        [("error", f"{s['error']} errors"), ("text", ", "), ("warning", f"{s['warning']} warnings"),
         ("text", f", {s['info']} info")],
    ]
    rows += finding_rows(rep["findings"], [
        ("path-case", "scenes/main.tscn", 4),
        ("missing-resource", "scenes/main.tscn", 6),
        ("gd3-class", "scripts/player.gd", 1),
        ("gd3-onready", "scripts/player.gd", 4),
        ("gd3-connect", "scripts/player.gd", 11),
        ("gd3-move-and-slide", "scripts/player.gd", 17),
        ("gd3-yield", "scripts/player.gd", 18),
        ("stale-path", "scenes/main.tscn", 5),
    ], "file", shorten=False)
    return ("docs/demo-godot-lint.svg", "godot-project-lint · gamedev-toolkit",
            "godot_lint output: Godot 3 leftovers and broken res:// paths found in a Godot 4 project", rows)


def unity_demo():
    graph = load("plugins/unity/skills/unity-asmdef-graph/scripts/asmdef_graph.py", "asmdef_graph")
    rep = graph.check(FIX / "unity_asmdef_project")
    s = rep["summary"]
    kinds: dict[str, int] = {}
    for a in rep["assemblies"]:
        if a["source"] == "project":
            kinds[a["kind"]] = kinds.get(a["kind"], 0) + 1
    rows = [
        [("prompt", "$ "), ("text", "python asmdef_graph.py tests/fixtures/unity_asmdef_project")],
        [("text", f"Unity {rep['unity_version']}: {sum(kinds.values())} assembly definitions ("
                  + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items())) + ")")],
        [("error", f"{s['error']} errors"), ("text", ", "), ("warning", f"{s['warning']} warnings")],
    ]
    rows += finding_rows(rep["findings"], [
        ("editor-api-in-player-code", "Assets/Scripts/Bootstrap.cs", 7),
        ("editor-folder-in-runtime-assembly", "Assets/Game/Gameplay/Editor", None),
        ("editor-only-reference", "Assets/Game/Gameplay/Game.Gameplay.asmdef", None),
        ("platform-mismatch", "Assets/Game/Gameplay/Game.Gameplay.asmdef", None),
        ("cycle", "Assets/Game/AI/Game.AI.asmdef", None),
        ("duplicate-name", "Assets/Game/Core/Game.Core.asmdef", None),
        ("precompiled-ignored", "Assets/Game/UI/Game.UI.asmdef", None),
    ], "path", shorten=True)
    return ("docs/demo-unity-asmdef.svg", "unity-asmdef-graph · gamedev-toolkit",
            "asmdef_graph output: UnityEditor code in player builds, an Editor folder in a runtime assembly, "
            "an Editor-only reference and a cyclic reference in a Unity project", rows)


def unity_csharp_demo():
    lint = load("plugins/unity/skills/unity-csharp/scripts/unity_csharp_lint.py", "unity_csharp_lint")
    rep = lint.lint_project(FIX / "unity_csharp_project")
    s = rep["summary"]
    rows = [
        [("prompt", "$ "), ("text", "python unity_csharp_lint.py tests/fixtures/unity_csharp_project")],
        [("text", f"Unity {rep['unity_version']}, input: {rep['input_handling']}, "
                  f"{rep['packages']} packages, {rep['scripts_scanned']} scripts")],
        [("error", f"{s['error']} errors"), ("text", ", "), ("warning", f"{s['warning']} warnings"),
         ("text", f", {s['info']} info")],
    ]
    rows += finding_rows(rep["findings"], [
        ("package-version", "Assets/Scripts/Enemy.cs", 1),
        ("legacy-input", "Assets/Scripts/PlayerController.cs", 12),
        ("new-monobehaviour", "Assets/Scripts/PlayerController.cs", 27),
        ("renamed-serialized-field", "Assets/Scripts/Data/LootTable.cs", 7),
        ("physics-in-update", "Assets/Scripts/PlayerController.cs", 13),
        ("get-component-per-frame", "Assets/Scripts/PlayerController.cs", 14),
        ("unity-null-check", "Assets/Scripts/PlayerController.cs", 24),
        ("alloc-per-frame", "Assets/Scripts/PlayerController.cs", 18),
    ], "file", shorten=True)
    return ("docs/demo-unity-csharp.svg", "unity-csharp · gamedev-toolkit",
            "unity_csharp_lint output: incompatible package and input APIs, broken MonoBehaviour creation, "
            "renamed serialized fields, physics in Update, per-frame costs and destroyed-object null checks", rows)


def roblox_demo():
    lint = load("plugins/roblox/skills/roblox-luau-lint/scripts/luau_lint.py", "luau_lint")
    rep = lint.check(FIX / "roblox_project")
    s, c = rep["summary"], rep["counts"]
    rows = [
        [("prompt", "$ "), ("text", "python luau_lint.py tests/fixtures/roblox_project")],
        [("text", f"{sum(c.values())} files ({', '.join(f'{v} {k}' for k, v in sorted(c.items()))}), "
                  f"layout from {rep['project_file']}")],
        [("error", f"{s['error']} errors"), ("text", ", "), ("warning", f"{s['warning']} warnings")],
    ]
    rows += finding_rows(rep["findings"], [
        ("script-wont-run", "src/shared/misplaced.client.luau", None),
        ("client-api-on-server", "src/server/main.server.luau", 10),
        ("server-api-on-client", "src/client/input.client.luau", 2),
        ("loop-without-yield", "src/server/main.server.luau", 23),
        ("remote-passes-player", "src/client/input.client.luau", 9),
        ("async-without-pcall", "src/server/main.server.luau", 14),
        ("deprecated-api", "src/server/main.server.luau", 31),
        ("require-asset-id", "src/server/main.server.luau", 34),
    ], "file", shorten=True)
    return ("docs/demo-roblox-lint.svg", "roblox-luau-lint · gamedev-toolkit",
            "luau_lint output: a LocalScript that never runs, client and server API mix-ups, a loop that "
            "never yields and deprecated APIs in a Roblox project", rows)


# ---------------------------------------------------------------- render

def render(out_rel: str, title: str, aria: str, rows: list[list[tuple[str, str]]]) -> str:
    width = int(PAD_X * 2 + MAX_COLS * CHAR_W)
    height = PAD_TOP + LINE_H * len(rows) + 18
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{escape(aria)}">',
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="{COLORS["bg"]}" stroke="{COLORS["border"]}"/>',
        f'<path d="M10.5 0.5h{width - 21}a10 10 0 0 1 10 10v24h-{width - 1}v-24a10 10 0 0 1 10-10z" fill="{COLORS["bar"]}"/>',
        f'<circle cx="22" cy="18" r="6" fill="#ff5f57"/><circle cx="42" cy="18" r="6" fill="#febc2e"/><circle cx="62" cy="18" r="6" fill="#28c840"/>',
        f'<text x="{width / 2}" y="22" text-anchor="middle" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="12" fill="{COLORS["title"]}">{escape(title)}</text>',
        f'<g font-family="Consolas, ui-monospace, SFMono-Regular, Menlo, monospace" font-size="13" xml:space="preserve">',
    ]
    for i, row in enumerate(rows):
        y = PAD_TOP + i * LINE_H
        # Browsers collapse leading spaces in SVG text (xml:space is deprecated), so indent with x
        lead = len(row[0][1]) - len(row[0][1].lstrip(" "))
        row = [(row[0][0], row[0][1][lead:])] + row[1:]
        x = PAD_X + lead * CHAR_W
        spans = "".join(f'<tspan fill="{COLORS[c]}">{escape(t)}</tspan>' for c, t in row)
        out.append(f'<text x="{x:g}" y="{y}">{spans}</text>')
    out += ["</g>", "</svg>", ""]
    path = ROOT / out_rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8", newline="\n")
    return f"wrote {out_rel} ({width}x{height})"


def main() -> int:
    for demo in (godot_demo, unity_demo, unity_csharp_demo, roblox_demo):
        print(render(*demo()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
