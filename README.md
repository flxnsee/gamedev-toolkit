<div align="center">

<img src="docs/banner.svg" alt="gamedev-toolkit: skills that know your engine, checks that run on your real project" width="100%">

<h3>The game-dev toolkit for AI coding agents</h3>

<p>Engine-specific know-how <b>plus tested scripts</b> that read your actual project,<br>find what's broken and say how to fix it.</p>

[![ci](https://img.shields.io/github/actions/workflow/status/flxnsee/gamedev-toolkit/ci.yml?branch=main&style=flat-square&label=ci&logo=githubactions&logoColor=white)](https://github.com/flxnsee/gamedev-toolkit/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-3fb950?style=flat-square)](LICENSE)
[![skills: 21](https://img.shields.io/badge/skills-21-8957e5?style=flat-square)](#-skills)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-2ea44f?style=flat-square)](https://agentskills.io/specification)
[![evals](https://img.shields.io/badge/evals-22%20tasks-d29922?style=flat-square)](evals/)

![Godot 4](https://img.shields.io/badge/Godot-4-478cbf?style=flat-square&logo=godotengine&logoColor=white)
![Unity](https://img.shields.io/badge/Unity-2021.3%2B-222c37?style=flat-square&logo=unity&logoColor=white)
![Unreal Engine 5](https://img.shields.io/badge/Unreal-5-0e1128?style=flat-square&logo=unrealengine&logoColor=white)
![Blender](https://img.shields.io/badge/Blender-4.2%2B-e87d0d?style=flat-square&logo=blender&logoColor=white)
![Roblox](https://img.shields.io/badge/Roblox-Luau-00a2ff?style=flat-square&logo=roblox&logoColor=white)

**[Quick start](#-quick-start)** ·
**[Skills](#-skills)** ·
**[Demos](#-what-the-checkers-catch)** ·
**[Install](#-install)** ·
**[Evals](#-quality-bar)** ·
**[Roadmap](#-roadmap)**

Works with **Claude Code**, **Codex**, **Cursor** and any agent that supports [Agent Skills](https://agentskills.io/specification).

</div>

<br>

## 💡 Why

AI coding agents are great at code and surprisingly bad at game engines. They:

| | Mistake | Engine |
| :---: | --- | --- |
| 🕹️ | write Godot 3 code in Godot 4 projects | Godot |
| 🧩 | mix Unity 2022 and Unity 6 APIs, and lose `.meta` files | Unity |
| 🧠 | forget `UPROPERTY` on `UObject` pointers | Unreal |
| 🔄 | export models rotated -90° | Blender |
| 📍 | put LocalScripts where they never run | Roblox |

**gamedev-toolkit** fixes that with skills that know each engine and checkers that run on your real
project. No role-play agents, no *"you are a senior game designer"* prompts: just tools that work.

<p align="center">
  <img src="docs/demo-godot-lint.svg" alt="godot-project-lint finds Godot 3 leftovers, a path letter-case bug and missing resources in a Godot 4 project" width="920">
  <br>
  <sub>Real output of <code>godot-project-lint</code> on the test fixture. Regenerate all demo images with <code>python tools/make_demo_svg.py</code>.</sub>
</p>

## ⚡ Quick start

```bash
claude plugin marketplace add flxnsee/gamedev-toolkit
claude plugin install godot@gamedev-toolkit
```

Then ask your agent:

> *"Check my Godot project before I export it"*

More options under [Install](#-install).

## 🧰 Skills

Six plugins, 21 skills. Install only the engines you use. ✅ marks skills that ship a script
which runs against your project.

<table>
<tr>
<td width="50%" valign="top">

#### ⚙️ `core` · engine-agnostic

| Skill | What it does | |
| --- | --- | :---: |
| `game-repo-setup` | Engine-correct `.gitignore` + Git LFS `.gitattributes` (lockable `.uasset`/`.umap`), merge-safe | ✅ |
| `game-feel` | Coyote time, jump buffer, hit stop, trauma screen shake, frame-rate independent smoothing | |
| `game-perf-budget` | Frame budgets, CPU vs GPU bound, profiler workflow and fixes per engine | |
| `steam-release-checklist` | SteamPipe build-script and depot check (`steam_appid.txt`, debug symbols, unmapped files), store art sizes, release timeline | ✅ |
| `game-localization` | Godot CSV/PO, Unity String Table CSV and Unreal PO: placeholders, tags, coverage, plurals, unknown `tr()` keys | ✅ |

</td>
<td width="50%" valign="top">

#### <img src="https://cdn.simpleicons.org/godotengine/478cbf" width="16" height="16" alt=""> `godot`

| Skill | What it does | |
| --- | --- | :---: |
| `godot4-gdscript` | Typed, idiomatic Godot 4 GDScript + full Godot 3 → 4 migration table | |
| `godot-project-lint` | Godot 3 leftovers, missing `res://` files, UID-rescued stale paths, path letter-case bugs | ✅ |
| `godot-headless-ci` | Headless import/test/export + GitHub Actions template that releases on tags | ✅ |
| `godot-scene-builder` | Builds `.tscn` scenes from a JSON spec through headless Godot: every type, property and path checked, nothing saved on errors | ✅ |

#### <img src="https://cdn.simpleicons.org/blender/e87d0d" width="16" height="16" alt=""> `blender`

| Skill | What it does | |
| --- | --- | :---: |
| `blender-scene-audit` | N-gons, negative/unapplied scale, missing UVs, non-manifold, tri budgets, missing textures | ✅ |
| `blender-export-to-engine` | One-command export for Godot (.glb), Unity (.fbx, no -90° rotation), Unreal (.fbx) | ✅ |
| `blender-collision-from-mesh` | Box, convex hull or per-part hull colliders, named for Unreal/Unity (`UCX_`, `UBX_`) or Godot (`-convcolonly`) | ✅ |

</td>
</tr>
<tr>
<td width="50%" valign="top">

#### <img src="https://cdn.simpleicons.org/unity/888888" width="16" height="16" alt=""> `unity`

| Skill | What it does | |
| --- | --- | :---: |
| `unity-csharp` | C# for the project's real version: Unity 6 renames both ways, legacy Input vs Input System, Cinemachine 2/3, missing packages, fake-null `?.`, `new` MonoBehaviour, per-frame GetComponent/Find, fields renamed without `FormerlySerializedAs` that lose prefab and scene values | ✅ |
| `unity-project-hygiene` | Missing/orphan `.meta`, duplicate GUIDs, binary scenes, serialization mode, tracked `Library/` | ✅ |
| `unity-asmdef-graph` | Assembly graph (Mermaid/Graphviz) + cycles, Editor-only references from player code, unguarded `UnityEditor` | ✅ |
| `unity-addressables-audit` | Assets copied into several bundles or into player and bundle, load keys in code that match no address, deleted entries, local/remote path mix-ups | ✅ |
| `unity-batchmode` | Headless tests and builds with a build script that sets a real exit code | ✅ |

</td>
<td width="50%" valign="top">

#### <img src="https://cdn.simpleicons.org/unrealengine/888888" width="16" height="16" alt=""> `unreal`

| Skill | What it does | |
| --- | --- | :---: |
| `unreal-cpp-gameplay` | UE5 C++ that compiles first time: GC rules, `TObjectPtr`, Enhanced Input, Build.cs modules, replication | |
| `unreal-project-hygiene` | `.uproject`/modules/targets, `.generated.h` order, raw `UObject*` without `UPROPERTY`, LFS | ✅ |

#### <img src="https://cdn.simpleicons.org/roblox/00a2ff" width="16" height="16" alt=""> `roblox`

| Skill | What it does | |
| --- | --- | :---: |
| `roblox-luau` | Modern, secure Luau: where code runs, validated remotes, data stores with `pcall`, typed Luau, Rojo layout | |
| `roblox-luau-lint` | Scripts that never run, client/server API mix-ups, loops that never yield, deprecated APIs, `require(assetId)` | ✅ |

</td>
</tr>
</table>

> [!TIP]
> The scripts use only the Python standard library (Blender scripts use `bpy`). The Godot,
> Unity, Unreal and Roblox checkers **don't need the engine installed**, so they run in CI too.

## 🔍 What the checkers catch

Each image is the checker's real output on the repo's test projects. CI regenerates the images
and fails if they no longer match what the tools print.

<p align="center">
  <img src="docs/demo-unity-asmdef.svg" alt="unity-asmdef-graph finds UnityEditor code that breaks player builds, an Editor folder compiled into a runtime assembly, an Editor-only reference, a platform mismatch and a cyclic reference" width="920">
</p>

<p align="center">
  <img src="docs/demo-unity-csharp.svg" alt="unity-csharp finds incompatible package and input APIs, broken MonoBehaviour creation, renamed serialized fields, physics in Update, per-frame costs and destroyed-object null checks" width="920">
</p>

<p align="center">
  <img src="docs/demo-roblox-lint.svg" alt="roblox-luau-lint finds a LocalScript that never runs, LocalPlayer used on the server, a data store used on the client, a loop that never yields and deprecated APIs" width="920">
</p>

## 📦 Install

<details open>
<summary><b>Claude Code</b> (plugin marketplace)</summary>

<br>

```bash
claude plugin marketplace add flxnsee/gamedev-toolkit
claude plugin install godot@gamedev-toolkit   # also: unity, unreal, roblox, blender, core
```

Inside a session: `/plugin marketplace add flxnsee/gamedev-toolkit`, then `/plugin`.
Skills trigger automatically from their descriptions.

</details>

<details>
<summary><b>Codex, Cursor, Gemini CLI</b> and any agent that supports Agent Skills</summary>

<br>

```bash
npx skills add flxnsee/gamedev-toolkit
```

Or copy a skill folder (for example `plugins/godot/skills/godot-project-lint`) into your
agent's skills directory. For Claude Code without plugins that's `~/.claude/skills/<skill-name>/`.
Every skill follows the open [Agent Skills specification](https://agentskills.io/specification).

</details>

<details>
<summary><b>Just the scripts</b> (no agent, CI-friendly)</summary>

<br>

```bash
python plugins/godot/skills/godot-project-lint/scripts/godot_lint.py path/to/project
python plugins/unity/skills/unity-project-hygiene/scripts/unity_meta_check.py path/to/project
python plugins/unreal/skills/unreal-project-hygiene/scripts/ue_project_check.py path/to/project
python plugins/unity/skills/unity-asmdef-graph/scripts/asmdef_graph.py path/to/project --graph mermaid
python plugins/unity/skills/unity-csharp/scripts/unity_csharp_lint.py path/to/project
python plugins/core/skills/game-localization/scripts/loc_check.py path/to/locale --code path/to/project
python plugins/core/skills/steam-release-checklist/scripts/steam_check.py path/to/steam/scripts --assets path/to/steam-art
python plugins/roblox/skills/roblox-luau-lint/scripts/luau_lint.py path/to/rojo-project
blender -b model.blend --python plugins/blender/skills/blender-scene-audit/scripts/scene_audit.py
```

In GitHub Actions, pass `--format github` to any of these checkers except the Blender
scene audit to annotate findings on the affected files and lines.

</details>

## 💬 Try asking your agent

<table>
<tr>
<td valign="top">

- *"Check this Godot project before I export it"*
- *"My Unity references broke after pulling, find out why"*
- *"Export the selected Blender objects for Unreal"*
- *"Give this Blender table simple collision for Godot"*
- *"Set up Git LFS for this Unreal project"*
- *"The jump feels floaty, fix it"*
- *"Why does my game drop to 40 FPS when enemies spawn?"*

</td>
<td valign="top">

- *"The Unity build fails but it works in the editor"*
- *"Write a player controller for my Unity 6 project"*
- *"Check the French translation the translator sent back"*
- *"What's left before we can launch on Steam?"*
- *"My Roblox LocalScript does nothing, why?"*

</td>
</tr>
</table>

## 🔌 Works with MCP servers

The Blender skills run headless with the `blender` CLI **or** inside a live Blender through any
MCP server that can execute Python (`execute_blender_code`-style tools), and they tell the agent
how to do both. For Roblox games that live only in Studio, `roblox-luau-lint` explains how to
read scripts through a Roblox Studio MCP server and lint them on disk.

## ✅ Quality bar

Every skill is checked in CI on **Linux, Windows and macOS**:

- **Spec validation:** `tools/validate_skills.py` checks every `SKILL.md` against the Agent
  Skills spec (name, description, size, referenced files exist) and the plugin manifests.
- **Fixture tests:** `tests/` has fixture projects with planted bugs for Godot, Unity, Unreal,
  Roblox and translation files. Each checker must find every one and report nothing on the clean files.
- **Real Blender:** the scene audit, all four export presets and the collider builder run against a
  real Blender in CI, which checks the collider names in the exported files.
- **Real Godot:** the scene builder's examples are built with Godot 4.3 and 4.7 in CI, then
  reloaded and linted.
- **Evals:** [`evals/`](evals/) measures whether the skills actually help: 22 realistic tasks,
  each run by an agent with and without the skills and scored by these checkers.

**Published runs**, tasks solved. *Minimal* is a stub skill with the real name, description
and script, whose body only says to run the script before finishing.

| Run | Without skills | Minimal | With skills |
| --- | :---: | :---: | :---: |
| Haiku, 2 Steam tasks, 10 runs each | 7 / 20 | **20 / 20** | **20 / 20** |
| Haiku, 4 other rare-rule tasks, 5 runs each | 17 / 20 | 19 / 20 | 18 / 20 |
| Haiku, 5 Unity, Unreal and Steam tasks, 5 runs each | 22 / 25 | 24 / 25 | 25 / 25 |
| Sonnet, the 6 rare-rule tasks, 3 runs each | 18 / 18 | 18 / 18 | 18 / 18 |
| Sonnet, the first 17 tasks, 3 runs each | 51 / 51 | | 51 / 51 |
| Haiku, all 22 tasks, 5 runs each | | | 107 / 110 |

Sonnet solves every task either way, so for Sonnet the skills add a verification step. Haiku
is where they matter: without `steam-release-checklist` it leaves `SetLive "default"` in the
build or uploads junk files, and an earlier rerun found the same gap (**4/20 → 20/20**,
Fisher's exact test, p < 0.001).

**Most of the value is in the checkers, not the skill text.** A stub skill whose body only says
"run the script before finishing" solved the Steam tasks as often as the full skill (20/20 each),
and tied it on the other tasks tried (Haiku 43/45 each, Sonnet 18/18 each). So a skill's main job is getting the agent to find and
run the right checker for the project. The 8 skills with a checker now keep only how to run it,
the fixes its messages leave out and the rules no checker tests: half the words, 107/110 solved
against 106/110 before. [Details](evals/README.md#results).

CI verifies every task's scoring (the broken project fails, a known-good fix passes, plausible
wrong fixes fail) without spending tokens.

## 🗺️ Roadmap

**Shipped**

- [x] Roblox (Luau) plugin (0.3.0)
- [x] `unity-asmdef-graph` (0.2.0)
- [x] `game-localization`: CSV/PO checks for Godot, Unity Localization and Unreal (0.2.0)
- [x] `steam-release-checklist` (0.2.0)
- [x] Eval runner, find-the-problem tasks and published results for Sonnet and Haiku ([`evals/`](evals/#results))
- [x] `unity-csharp`: C# linter for the project's Unity version, Input System and packages (0.5.0)
- [x] Translation length and plural-rule checks, Steam depots that share files (0.5.0)
- [x] Skill bodies half as long with the same eval results (0.5.0)
- [x] `unity-addressables-audit`: duplicate bundle dependencies, broken keys, path mismatches (0.6.0)
- [x] `--format github` pull request annotations from every project checker (0.6.0)
- [x] `godot-scene-builder`: create scenes from a spec through headless Godot (0.7.0)
- [x] `blender-collision-from-mesh`: box, convex and per-part colliders named for each engine (0.8.0)
- [x] `unity-csharp`: catches serialized fields renamed without `FormerlySerializedAs` (0.8.0)

**Next up**

- [ ] `unreal-blueprint-audit` via editor Python
- [ ] `blender-lod-generator`, texture baking presets
- [ ] `game-save-system`, `game-input-remapping`
- [ ] Bevy, Defold, Phaser, MonoGame plugins

Ideas and requests: [request a skill or engine](https://github.com/flxnsee/gamedev-toolkit/issues/new?template=skill_request.yml),
or talk it through in [Discussions](https://github.com/flxnsee/gamedev-toolkit/discussions).
Skills that help most people come first, and any item above is open for a contributor to pick up.

## 🤝 Contributing

[![PRs welcome](https://img.shields.io/badge/PRs-welcome-3fb950?style=flat-square)](CONTRIBUTING.md)
[![good first issues](https://img.shields.io/github/issues/flxnsee/gamedev-toolkit/good%20first%20issue?style=flat-square&label=good%20first%20issues&color=7057ff)](https://github.com/flxnsee/gamedev-toolkit/labels/good%20first%20issue)
[![discussions](https://img.shields.io/github/discussions/flxnsee/gamedev-toolkit?style=flat-square&color=8957e5)](https://github.com/flxnsee/gamedev-toolkit/discussions)

You don't need to write a whole skill to help. The most useful contributions are often small:

- 🐛 **Found an engine fact that's wrong for your version?**
  [Report it](https://github.com/flxnsee/gamedev-toolkit/issues/new?template=engine_fact.yml):
  agents repeat whatever a skill says, so these fixes matter most.
- 🧪 **A checker missed something or flagged a false positive?** A small file that shows it
  makes a great [bug report](https://github.com/flxnsee/gamedev-toolkit/issues/new?template=bug_report.yml),
  and turning it into a test fixture makes a great first PR.
- 🌱 **Want to write code?** Start with a
  [good first issue](https://github.com/flxnsee/gamedev-toolkit/labels/good%20first%20issue).
  No dependencies to install: clone, then run `python -m unittest discover tests`.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the details. The short version: **one skill = one
focused job**, a description that says *what and when*, and a script with fixture tests
whenever the check can be automated. Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).

**Thanks to everyone who has contributed:**

<a href="https://github.com/flxnsee/gamedev-toolkit/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=flxnsee/gamedev-toolkit" alt="Contributors">
</a>

<br>

<div align="center">

[MIT](LICENSE) · made for people who ship games

<sub>If gamedev-toolkit saved you a broken build, a ⭐ helps others find it.</sub>

</div>
