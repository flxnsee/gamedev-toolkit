# Changelog

All notable changes to this project are documented here. Versions follow
[Semantic Versioning](https://semver.org/); each plugin carries its own version in
`plugin.json`.

## [0.8.0] - 2026-12-10

Collision meshes from Blender, named so Unreal, Unity and Godot import them as colliders, and a
Unity check for serialized fields renamed without `[FormerlySerializedAs]`.
blender moves to 0.2.0 and unity to 0.5.0; the other plugins are unchanged.

### Added
- **blender** 0.2.0: `blender-collision-from-mesh` with `make_colliders.py` (#52). Makes collision
  meshes for render meshes and names them so the engine's importer turns them into colliders:
  `UBX_<Mesh>_00` / `UCX_<Mesh>_00` for Unreal and Unity, `<Mesh>-convcolonly` for Godot. Shapes:
  an axis-aligned `box`, one `convex` hull reduced to at most 64 vertices (128 max, under
  PhysX's 255-polygon limit), or `parts`, one hull per loose part or vertex group for concave
  props. Colliders are built from the evaluated mesh, parented to it with no offset, wireframe
  and hidden from renders; the render meshes are not changed. Warns about mesh names the FBX
  importer rewrites, pads flat boxes, skips meshes that already have colliders unless
  `--replace`, and reports every hull's vertex and triangle counts and convexity as JSON. Unity
  gets `CollisionImportPostprocessor.cs`, which turns `UBX_`/`UCX_` children into a
  `BoxCollider` or a convex `MeshCollider` on import.
- The `blender-smoke` CI job builds colliders of every shape for each engine on a fixture scene,
  exports them with `export_for_engine.py`, and checks the collider names in the `.fbx` and
  `.glb` files.
- **unity** 0.5.0: `unity_csharp_lint.py` reads the project's text scenes, prefabs and `.asset` files and
  reports `renamed-serialized-field` (warning) when they store a value under a field name the
  script no longer declares, such as a field renamed without `[FormerlySerializedAs]`. Unity then
  loads the default and the saved values are lost. The message names the assets and the likely
  new field. Inherited fields, partial classes, `[field: SerializeField]` backing fields,
  `FormerlySerializedAs` and prefab overrides in scenes are taken into account; scripts with a
  base class from a package, duplicate GUIDs and binary assets are skipped. A field with no
  likely new name is `stale-serialized-field` (info). Before, only the `unity-csharp` skill text
  covered this (#34 audit).

## [0.7.0] - 2026-12-06

A scene builder for Godot: `.tscn` scenes written by headless Godot from a JSON spec, with
every type, property and path checked first.
godot moves to 0.3.0; the other plugins are unchanged.

### Added
- **godot** 0.3.0: `godot-scene-builder` with `build_scene.gd` (#23). Builds `.tscn` scenes
  from a small JSON spec (nodes, types, `class_name` types, scripts, properties, groups,
  instanced child scenes) by running Godot headless and saving with `ResourceSaver`, so Godot
  writes a valid file for its own version. Every type, property name, value, script base type
  and `res://` path is checked first, with close matches for misspelt names; properties
  scenes don't store (`global_position`, script variables without `@export`) and duplicate
  sibling names are reported, and nothing is saved while any problem remains. Values are
  converted to the property's type: vectors, colors, enums by name, new or loaded resources,
  exported node references, polygons. Supports `--check`, `--force` and `--json`; refuses to
  overwrite a scene without `--force`.
- Example specs for a player, a level and a pause menu, a fixture project, and a
  `godot-smoke` CI job that builds them with Godot 4.3 and 4.7.2, reloads the scenes and
  runs `godot_lint.py` on them.

## [0.6.0] - 2026-12-06

An Addressables audit for Unity, and GitHub pull request annotations from every project
checker (all but the Blender scene audit).
core and unity move to 0.4.0; roblox and unreal to 0.2.0.

### Added
- **unity** 0.4.0: `unity-addressables-audit` with `addressables_audit.py` (#22). Checks the
  Addressables groups, profiles and loading code on disk, without Unity: assets copied into
  the bundles of several groups, assets built into both the player and a bundle (addressable
  assets in `Resources/`, addressable scenes in the build settings, assets used by build
  scenes), entries whose asset was deleted, missing groups, string keys in `Addressables`
  calls that match no address or label (with the closest match) or that the catalog leaves
  out, groups whose build and load paths disagree in any profile, duplicate addresses, and
  scripts that load without releasing. Supports `--json` and `--format github`.
- Fixture project and tests for the Addressables audit.
- `--format github` in the remaining project checkers (#18): `loc_check.py`, `steam_check.py`
  (core), `unity_meta_check.py`, `asmdef_graph.py`, `unity_csharp_lint.py` (unity),
  `ue_project_check.py` (unreal) and `luau_lint.py` (roblox). Each prints one GitHub Actions
  workflow command per finding, so findings show on the pull request diff. Paths are made
  relative to `GITHUB_WORKSPACE`; `--json` stays an alias for `--format json`, and text
  output and exit codes are unchanged. `loc_check.py` puts the locale and key in the
  message; findings that name several folders (`generated-tracked`) point at the project.

## [0.5.0] - 2026-12-04

A Unity C# linter, new translation and Steam depot checks, skill bodies half as long with
the same eval results, and skill scripts that run from any folder. core and unity move to
0.3.0; godot to 0.2.1; roblox, unreal and blender to 0.1.1.

### Added
- **unity** 0.3.0: `unity-csharp` with `unity_csharp_lint.py`. Lints C# against the
  project's Unity version, Active Input Handling and packages: Unity 6 renames in both
  directions (`linearVelocity`, `PhysicsMaterial`, `FindObjectOfType`, `Awaitable`), legacy
  `Input` with the Input System only, Cinemachine 2/3 namespaces, `using` namespaces from
  missing packages, `?.`/`??` on Unity objects, `new` on MonoBehaviours and
  ScriptableObjects, class/file name mismatches, and GetComponent, Find, forces and
  allocations in Update. The skill covers lifecycle, serialization, Input System, movement
  and async patterns.
- Fixture project and tests for the C# linter.
- **core** 0.3.0: `loc_check.py` reports `length-ratio` (info) when a translation's display
  width is more than `--max-ratio` (default 1.5) times the source's, a common cause of text
  overflowing buttons and labels. Placeholders and rich-text tags are not counted, CJK and
  other full-width characters count as 2 columns, sources under 12 columns are skipped, and
  plural forms are compared with the longer of `msgid` / `msgid_plural`.
- **core** 0.3.0: `loc_check.py` reports `plural-forms-language` when a .po file's
  `nplurals` is wrong for its language, such as a Polish file with the German header. The
  message gives the standard gettext header for that language. CLDR's 3-form headers for
  French, Spanish, Italian, Portuguese and Catalan are accepted.
- **core** 0.3.0: `steam_check.py` reports `depots-share-files` when two depots of one app
  upload the same files. It's an error when they include the game's own executable, which
  usually means a depot script was copied from another platform and still ships that platform's
  build; shared libraries or redistributable installers are a warning.
- 4 find-the-problem eval tasks built around rules that aren't common knowledge:
  `unreal-gc-crash` (a `UObject` the weapon creates, kept in a raw pointer, so the garbage
  collector frees it about a minute in), `unity-release-exceptions` (legacy `Input` in an
  Input-System-only project, `?.` on a destroyed object), `loc-polish-counters` (a Polish .po
  with the German plural rule) and `steam-linux-depot` (a Linux depot copied from the Windows
  one). 21 tasks in all.
- Evals: a `csharp` checker and an `any_of` check type for tasks with more than one correct
  fix. Runs that never reach the model (CLI not signed in, API error) or that a plan's usage
  limit cuts off are marked void, the summary warns about them and `run` exits with an error
  instead of scoring them as failures.
- Evals: a `minimal` condition (`--conditions minimal`). It gives the agent stub skills,
  generated per run, with the real names, descriptions and scripts but a body that only says
  to run the script before finishing, to tell the checker run apart from what the skill
  teaches. `run_evals.py minimal-skills <plugin> <dir>` writes a stub plugin to read.
- Evals: `"report_only": true` on a check runs and summarizes it without counting it toward
  `solved` or the score. `unity-release-exceptions` uses it for "only the broken scripts
  changed".
- `evals/README.md`: an audit of what each checker skill's body teaches that its checker
  doesn't test, with candidate tasks for it (#34).
- Eval task `unity-assembly-split`: a first `.asmdef` whose code uses `Assembly-CSharp`, a
  problem no checker reports. Scored by a new `asmdef_sees` check type, which works out each
  script's assembly and references, and can take its script pairs from the project's code.

- Evals: published Haiku reruns of both Steam tasks, 10 runs per condition: 4/20 solved
  without `steam-release-checklist`, 20/20 with it (p = 1.5e-7, #29).

### Changed
- 10 skill descriptions now open with the work they cover, then list what they check:
  `godot4-gdscript`, `godot-project-lint`, `game-localization`, `roblox-luau-lint`,
  `roblox-luau`, `unity-asmdef-graph`, `unity-project-hygiene`, `unity-csharp`,
  `unreal-cpp-gameplay` and `unreal-project-hygiene`. Haiku loaded a skill in 48 of 63 eval
  runs, up from 33 (#20).
- The bodies of the 8 skills with a checker (`steam-release-checklist`, `game-localization`,
  `unity-csharp`, `unity-asmdef-graph`, `roblox-luau-lint`, `unity-project-hygiene`,
  `godot-project-lint`, `unreal-project-hygiene`) are about half as long (7,147 → 3,367 words).
  They keep running the checker, the fixes its messages leave out and the rules no checker
  tests. Finding-code tables are gone, and reference material moved to `references/` files
  the body links to. Haiku solved 107/110 eval runs with them against 106/110 before, at 7%
  lower cost (#34).

### Fixed
- All 11 skills with a script run it as `python "${CLAUDE_SKILL_DIR}/scripts/<name>.py"`.
  They used to say `python scripts/<name>.py`, a path that doesn't exist in the project
  folder the agent runs from, so agents searched for the script or never ran it. The Blender
  skills' `<absolute path>` placeholders use the variable too, and `validate_skills.py` fails
  on a command that runs `scripts/...` with no base directory (#19).
- Evals: the generated Unity project had two exceptions nobody planted, an Archer weapon with
  no `muzzle` and an `AudioManager` with no `AudioSource`s. `unity-release-exceptions` now
  also accepts any health bar that follows `target.position` behind a Unity null check. Its
  published runs and the #20 runs are rescored.

## [0.4.0] - 2026-11-29

An eval harness with 17 tasks and published results, inline PR annotations from the Godot
linter, and checker fixes. godot moves to 0.2.0, core and unity to 0.2.1.

### Added
- **godot** 0.2.0: the Godot linter can emit GitHub Actions annotations with
  `--format github`. The headless CI template uses this format.
- **godot** 0.2.0: the Godot linter flags Godot 3 named color constants (`Color.red`,
  `Color.palegreen`) and reports their Godot 4 names (`Color.RED`, `Color.PALE_GREEN`).
  `godot4-gdscript` lists the rename.
- `evals/`: an eval runner (`run_evals.py`) and 12 tasks across Godot, Unity, Unreal,
  localization, Steam and Roblox. Each task is run by an agent with and without the skills
  and scored by the toolkit's checkers. By default it uses headless Claude Code, isolated from
  your settings, plugins and MCP servers, with a per-run budget cap. `check` verifies every
  task's scoring for free, and the unit tests run it in CI with a fake agent.
- First eval pilot (Claude Code 2.1.316, Sonnet, 1 run each): 12/12 solved both with and
  without skills. Skills were loaded in 8 of 12 "with" runs at about the same cost. Results
  are in `evals/README.md`.
- 5 find-the-problem eval tasks (`godot-export-check`, `unity-references-broke`,
  `roblox-publish-review`, `loc-playtest-strings`, `steam-patch-upload`). Each has a vague
  prompt and a project of 11-114 files with the problem hidden in it, generated by
  `tools/make_find_tasks.py`. A test checks that the prompts don't give the problem away.
- Published eval results (Claude Code 2.1.332, 3 runs per task, 204 runs): Sonnet solved
  51/51 with and without skills. Haiku solved 46/51 without and 48/51 with, 1/6 vs 5/6 on the
  Steam tasks. Per-task tables are in `evals/published/`.
- `run_evals.py rescore <results>` scores saved runs again with the current checks.
- New eval check types: `unchanged_except` (rejects edits to files that weren't broken),
  `csv_cell`, `steam_ships` (rejects over-broad `FileExclusion`s), and `except` keys for
  `csv_column_unchanged`.

### Fixed
- Evals: the `godot-export-check` and `roblox-publish-review` projects had real bugs in files
  meant to be clean, so agents that fixed them failed. `unreal-dangling-pointer` now accepts
  a `TWeakObjectPtr` fix. The agent-output parser counts every result event, and
  `tools/make_find_tasks.py` writes the same PNGs on every Python build.
- **core** 0.2.1: `steam_check.py` treats a `FileExclusion` wildcard as matching across
  folders, so `"*_DoNotShip*"` excludes the files inside that folder instead of being
  reported as still shipping.
- **unity** 0.2.1: `unity_meta_check.py` no longer warns that a `.gitignore` written as
  `/[Ll]ibrary/` (Unity's own template) doesn't ignore `Library/`.
- The eval runner now gives the agent the Skill tool and allows chained shell commands.
  Without them, "with skills" runs couldn't load skills or move files. Runs record skills
  loaded, checker scripts run and refused commands.

## [0.3.0] - 2026-11-29

A new Roblox plugin with two skills: 17 skills in 6 plugins. The roblox plugin starts at 0.1.0.

### Added
- **roblox** 0.1.0, a new plugin:
  - `roblox-luau-lint` with `luau_lint.py`. Lints Luau kept on disk in Rojo-style projects. It
    reads `*.project.json` to place each file in the game tree and reports scripts that never
    run where they are placed, client-only APIs in server code and server-only APIs in client
    code, loops that never yield, deprecated APIs with their replacements, remotes fired with
    the player, `InvokeClient` from the server, data store calls outside `pcall`,
    `require(assetId)` and `getfenv`/`setfenv`/`loadstring`.
  - `roblox-luau`: modern, secure Luau. Covers where code runs, validated remotes, player data
    with `pcall`/`UpdateAsync`/`BindToClose`, typed Luau and a Rojo layout.
- Fixture project and tests for the Luau linter.

## [0.2.0] - 2026-11-29

Three new skills: 15 skills in 5 plugins. The core and unity plugins are now 0.2.0.

### Added
- **core**: `game-localization` with `loc_check.py`. Checks Godot CSV and .po/.pot,
  Unity Localization String Table CSV exports, Unreal .po exports and generic key + locale
  CSVs. It finds placeholder mismatches (`{name}`, `%d`, `%1$s`, Smart Strings), broken
  rich-text tags, missing and fuzzy translations per locale, duplicate and empty keys,
  unquoted commas, non-UTF-8 files, PO plural-form and template drift, Godot translations
  missing from `project.godot`, and (with `--code`) `tr()` keys that no table defines.
- **core**: `steam-release-checklist` with `steam_check.py`. Checks SteamPipe
  app_build/depot_build scripts and the files each depot ships: `steam_appid.txt`, debug
  symbols, Unity `_DoNotShip` folders, files no depot uploads, `SetLive "default"`. Also
  checks store and library art against Steam's 2024 sizes. The skill covers the release
  timeline and SteamCMD uploads.
- **unity**: `unity-asmdef-graph` with `asmdef_graph.py`. Draws the assembly graph as
  Mermaid or Graphviz and finds cycles, unresolved or mixed name/GUID references, duplicate
  names, player assemblies that reference Editor-only/test assemblies or assemblies built
  for fewer platforms, Editor folders inside runtime asmdef folders, and `UnityEditor` code
  outside `#if UNITY_EDITOR`.
- Fixtures and tests for all three checkers.

## [0.1.0] - 2026-11-05

### Added
- **core**: `game-repo-setup` (gitignore/LFS generator with merge mode),
  `game-feel`, `game-perf-budget`.
- **blender**: `blender-scene-audit` (read-only JSON audit),
  `blender-export-to-engine` (Godot/glTF/Unity/Unreal presets, version-tolerant options).
- **godot**: `godot4-gdscript`, `godot-project-lint` (Godot 3 leftovers, missing
  and case-mismatched `res://` paths, UID-rescued stale paths), `godot-headless-ci` with a
  GitHub Actions template.
- **unity**: `unity-project-hygiene` (meta/GUID/serialization checker),
  `unity-batchmode` with a build script.
- **unreal**: `unreal-cpp-gameplay`, `unreal-project-hygiene` (uproject, modules,
  targets, header lint, Git LFS).
- Skill validator, fixture-based tests, CI on Linux/Windows/macOS (Python 3.10+), Blender
  smoke test on Blender 4.2 LTS and 5.2 LTS.
- README demo image rendered from real linter output and a social preview image.
