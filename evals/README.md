# Evals: do the skills actually help?

Each task is a small, realistic broken game project plus the kind of request a developer
would type. The runner gives an agent the same request twice: **without** the toolkit and
**with** the task's plugin. It then scores both results with the toolkit's own checkers and
plain file checks. The difference between the two columns is what the skills are worth.

## Tasks

| Task | Plugin | What a correct fix needs |
| --- | --- | --- |
| `godot-port-player` | godot | Godot 3 → 4 syntax and API, without redeclaring the built-in `velocity` |
| `godot-texture-case` | godot | Fix the letter-case of a `res://` path, not rename the file another script preloads |
| `unity-player-build` | unity | Get editor code out of the player build (Editor asmdef, `#if UNITY_EDITOR`), keep the tools |
| `unity-rename-script` | unity | Rename a MonoBehaviour **and its .meta**, keeping the GUID prefabs reference |
| `unreal-dangling-pointer` | unreal | `UPROPERTY()` on a raw `AActor*` member the garbage collector can free |
| `unreal-repo-setup` | core, unreal | `.gitignore` for generated folders, `.uasset`/`.umap` in Git LFS, content not ignored |
| `loc-fix-german` | core | Fix renamed placeholders, a `%d`/`%s` swap and an unquoted comma, English untouched |
| `loc-add-key` | core | Translate a hard-coded label in all three languages, every `tr()` key in the table |
| `steam-upload-prep` | core | No `SetLive "default"`, exclude `steam_appid.txt` and `.pdb`, `Recursive`, build folder untouched |
| `roblox-hud-placement` | roblox | Move a LocalScript out of ReplicatedStorage into the client scripts folder |
| `roblox-shop-remote` | roblox | A RemoteEvent shop where only the server checks and deducts coins |
| `roblox-modernize` | roblox | Replace `wait`/`spawn`/`delay`, `BodyVelocity`, `Humanoid:LoadAnimation`, `FindPartOnRay` |

Prompts never mention the skills, linters or this repo. Each task's checks are in its
`task.json`.

### Find-the-problem tasks

The tasks above name the problem or the file, so a strong model fixes them from memory. These
ten give a vague request and a bigger project with the problem hidden in it, which is where
the checkers should help. Every one also checks for edits to files that weren't broken.

| Task | Plugin | Files | The request | What's hidden |
| --- | --- | --- | --- | --- |
| `godot-export-check` | godot | 87 | "Fix anything that would break the exported game" | One level loads `Spider.tscn`; the file is `spider.tscn` |
| `unity-references-broke` | unity | 99 | Prefabs show "Missing (Mono Script)" after a pull | A script copied with its `.meta`, so two scripts share a GUID |
| `roblox-publish-review` | roblox | 21 | "Fix anything that would break on a live server" | A `while true do` loop that never yields, in 1 of 18 scripts |
| `loc-playtest-strings` | core | 11 | Testers say some French and German text looks broken | 206 rows: a translated `{placeholder}`, a dropped `%d`, an unquoted comma |
| `steam-patch-upload` | core | 114 | "Check that the upload is ready", two depots | A Unity `_DoNotShip` folder, and two logs four folders deep |
| `unreal-gc-crash` | unreal | 62 | Crashes in fights, never in the first minute | A weapon keeps the `UObject` it creates in a raw pointer; the garbage collector frees it |
| `unity-release-exceptions` | unity | 107 | QA saw exceptions, "fix whatever would throw" | Legacy `Input` in an Input-System-only project, and `?.` on an object that gets destroyed |
| `loc-polish-counters` | core | 20 | Polish reads wrong though every string was checked | `pl.po` has German's `nplurals=2` header, so 5-21 get the 2-4 form |
| `steam-linux-depot` | core | 111 | "Check that the upload is ready", Windows and Linux | The Linux depot script was copied from Windows and uploads the Windows build |
| `unity-assembly-split` | unity | 101 | CS0246 errors since the first assembly for the AI scripts | `ChaseBehaviour` uses `Weapon`, still in `Assembly-CSharp`; `Health` uses `AudioManager`, so Combat alone isn't enough |

The last four (added after the first published run) are built around rules that aren't common
knowledge, where the results suggested the skills help most: Unreal's garbage collector runs
about once a minute and only sees `UPROPERTY` references, the Input System setting turns legacy
`Input` calls into exceptions, `?.` skips Unity's destroyed-object check, gettext plural rules
differ per language, and each Steam depot needs its own build. Blender has no task yet: scoring
an export needs Blender itself or a parser for the exported file, and neither is in the runner.

`unity-assembly-split` (#34) is the first task built so that no checker can find the problem:
`asmdef_graph.py` doesn't read types, and its skill says so. Only what the skill body teaches
(asmdef code can't see `Assembly-CSharp`, so give the used code its own assembly, starting from
the lowest level) can help, so it can show whether `with` beats `minimal`. A test checks that
both Unity checkers report nothing on its starting project. It turned out Haiku solves it
without the skill too (see Results), so the rule isn't rare enough.

Their `task.json` has a `hidden` list of the broken files and of words that would give the
problem away. A test checks that the prompt contains none of them and no file name from the
project, and that the project is big enough to hide something in but still small on disk.

The projects are generated by `tools/make_find_tasks.py`. To change one, edit the generator
and run it again (`python tools/make_find_tasks.py godot`); the output is deterministic.
Don't edit the generated `project/` or `solution/` folders by hand.

## Results

**2026-12-01: old against shortened skill bodies, all 22 tasks (#34).** Haiku, "with" condition,
5 runs per task and version, 220 runs, both versions at the same time.
[Table](published/2026-12-01-haiku-shorter-skills.md).

| Haiku with skills | Old bodies | Shortened bodies |
| --- | --- | --- |
| Words in the 8 checker skills' bodies | 7,147 | 3,367 |
| Solved, all 22 tasks | 106/110 | 107/110 |
| Runs that loaded a skill / ran a checker | 83 / 67 | 83 / 66 |
| Cost (110 runs) | $0.87 | $0.81 |

- **Half the text, same results.** No task lost more than one run, and cost fell 7%. The bodies
  now keep how to run the checker, the fixes its messages leave out, and the rules no checker
  tests. Finding-code tables are gone, and reference material moved to `references/` files.
- **The failures don't depend on the body.** All five `roblox-publish-review` failures (3 old,
  2 new) edited scripts that weren't broken, as in every earlier run.

**2026-12-01: `unity-assembly-split`, the first task no checker can see (#34).** Haiku, 5 runs
per condition, 15 runs. [Table](published/2026-12-01-haiku-assembly-split.md).

| | Without | Minimal | With |
| --- | --- | --- | --- |
| Solved | 5/5 | 5/5 | 5/5 |
| Used the skill's recipe (own assemblies for Combat and Core) | 1/5 | 1/5 | 4/5 |
| Loaded a skill | 0/5 | 3/5 | 2/5 |

- **Every run made the project compile.** The ones that didn't follow the recipe put an
  interface in the AI assembly and made `Weapon` implement it, which also works. As first
  scored, only the recipe passed. The check now works out each script's dependencies from the
  agent's own code (`"pairs": "scan"`), and two checks make sure enemies still attack and hits
  still play their sound.
- **The recipe gap isn't the skill body's doing.** 3 of the 4 `with` runs that used it never
  loaded a skill (p = 0.21). Haiku already knows asmdef code can't see `Assembly-CSharp`.

**2026-12-01: without / minimal / with on the Unity, Unreal and Steam tasks #25 left out (#34).**
Haiku, 5 runs per task and condition, 75 runs. [Table](published/2026-12-01-haiku-minimal-unity-unreal.md).

| Solved | Without | Minimal | With |
| --- | --- | --- | --- |
| All 5 tasks | 22/25 | 24/25 | 25/25 |
| Runs that ran a checker script | 0/25 | 14/25 | 13/25 |
| Cost (25 runs) | $0.36 | $0.27 | $0.27 |

- **Minimal matched the full skill again**, on tasks from two more engines. The one minimal
  failure loaded no skill.
- **`unity-release-exceptions` first scored 0/15, because of the task, not the agents.** The
  generator had planted two more exceptions by mistake: an Archer weapon with no muzzle, and
  an `AudioManager` with no `AudioSource`s. Every run fixed them and then failed the "only
  the broken scripts changed" check. Every run also added defensive null checks to 3–10
  unbroken scripts. The generator is fixed, and that check is now `report_only`: it's still
  reported (0/15 passed) but doesn't decide `solved`. The health-bar check now also accepts
  keeping the bar at the enemy's last known position. The table is rescored with both
  changes, and so are the #20 runs below.

**2026-12-01: without / minimal / with (#25), Haiku on the 2 Steam tasks, then more tasks and Sonnet.** 10 runs per task
and condition, same Claude Code version, model, effort and budget as below, 60 runs. The
`minimal` stub skills keep the names, descriptions and scripts, but their body only says to run
the script before finishing. [Table](published/2026-12-01-haiku-minimal-steam.md).

| | Haiku without | Haiku minimal | Haiku with |
| --- | --- | --- | --- |
| `steam-upload-prep` | 0/10 | 10/10 | 10/10 |
| `steam-patch-upload` | 7/10 | 10/10 | 10/10 |
| **Both Steam tasks** | **7/20** | **20/20** | **20/20** |
| Runs that ran a checker script | 0/20 | 20/20 | 20/20 |
| Cost (20 runs) | $0.16 | $0.13 | $0.13 |

- **On these two tasks, the checker run is the whole gain.** The stub that only says "run the
  script" solved exactly as often as the full skill, at the same cost. Minimal vs without:
  p = 1.3e-5 (Fisher's exact test, two-sided).
- **That holds for tasks where the checker catches every mistake.** `steam_check.py` reports both
  `SetLive "default"` and the junk files, so an agent that runs it and fixes what it reports
  can't miss them.

The same three conditions on more tasks:

| Solved | Without | Minimal | With |
| --- | --- | --- | --- |
| Haiku, 4 other rare-rule tasks, 5 runs each ([table](published/2026-12-01-haiku-minimal-rare.md)) | 17/20 | 19/20 | 18/20 |
| Sonnet, the same 4 plus both Steam tasks, 3 runs each ([table](published/2026-12-01-sonnet-minimal.md)) | 18/18 | 18/18 | 18/18 |
| Cost, Haiku / Sonnet | $0.26 / $2.59 | $0.19 / $2.48 | $0.24 / $2.79 |

- **Minimal matched or beat the full skill everywhere**, and cost the same or less. No task in
  either model needed what the skill bodies teach on top of the checker.
- **These tasks have little room to show it.** Haiku solves the Godot and localization tasks
  without any skill, and Sonnet solves all six. The only Haiku failures on them came from
  editing files that weren't broken (`roblox-publish-review`, all conditions) and, once, from
  giving up on the checker when `python` wasn't on the machine.
- **What this suggests:** the skill bodies can be much shorter, as long as they lead the agent
  to the checker. The rules they keep should be the ones no checker can test.

**2026-12-01: Haiku with skills, before and after rewriting 10 skill descriptions (#20).**
All 21 tasks, 3 runs each, "with" condition only, same Claude Code version, model, effort
and budget as below. Before is `main` after #19; after changes only the `description`s.
[Table](published/2026-12-01-haiku-descriptions.md).

| Haiku with skills | Before | After |
| --- | --- | --- |
| Solved, all 21 tasks | 61/63 | 63/63 |
| Runs that loaded a skill | 33/63 | **48/63** |
| Runs that ran a checker script | 27/63 | 38/63 |
| Cost (63 runs) | $0.49 | $0.47 |

- **Haiku loads skills much more often** (Fisher's exact test, two-sided, p = 0.009). On the 9
  tasks where no run loaded a skill before, it went from 0/27 to 15/27. Those tasks describe
  routine work (port a script, add a string, rename a class), and the new descriptions start
  with that kind of work instead of a list of checks. No task was solved less often.
- **Solved barely moves**, because Haiku with skills already solved 61/63. These numbers are
  rescored with #34's `unity-release-exceptions` checks. As first scored, they were 59/63 and
  60/63, and that task failed every run on edits to scripts that weren't broken.

**2026-12-01: Haiku rerun on the 2 Steam tasks, 10 runs per task and condition.** Same
Claude Code version (2.1.332), model, effort and budget as the 2026-11-29 run below, 40 runs.
This checks the 2026-11-29 Haiku result of 1/6 without the skill and 5/6 with it.
[Table](published/2026-12-01-haiku-steam.md).

| | Haiku without | Haiku with |
| --- | --- | --- |
| `steam-upload-prep` | 0/10 | 10/10 |
| `steam-patch-upload` | 4/10 | 10/10 |
| **Both Steam tasks** | **4/20** | **20/20** |
| Runs that loaded a skill | 0/20 | 20/20 |
| Runs that ran a checker script | 0/20 | 18/20 |
| Cost (20 runs) | $0.16 | $0.13 |

- **The result holds, and it's stronger than before.** Fisher's exact test, two-sided:
  p = 1.5e-7 for both tasks together (it was p = 0.08 at 6 runs a side). Each task alone
  also clears p < 0.05 (`steam-upload-prep` 1.1e-5, `steam-patch-upload` 0.011).
- **The mistakes without the skill are the same ones as before.** All 10 `steam-upload-prep`
  runs left `SetLive "default"` in the app build. 6 of 10 `steam-patch-upload` runs uploaded
  junk files (`_DoNotShip` folders or logs).
- **Haiku loaded the skill in every run** this time, against 5 of 6 Steam runs on 2026-11-29.
  Two runs didn't run the checker and solved their task from the skill's rules. One of
  them tried to Glob the skill folder to find `steam_check.py`, which the sandbox refuses (#19).
- **What changed since 2026-11-29:** `steam-release-checklist` gained the `depots-share-files`
  check and one clause in its description. Neither task depends on that check, and
  rescoring the 2026-11-29 run with today's checks gives the same 1/6 and 5/6.

**2026-11-29: Claude Code 2.1.332, all 17 tasks, 3 runs per task and condition.** Two
models, `claude-sonnet-5-5` and `claude-haiku-5-5`, at default effort with a $2 budget per run:
204 runs in all. The per-task tables are in [`published/`](published/)
([Sonnet](published/2026-11-29-sonnet.md), [Haiku](published/2026-11-29-haiku.md)).

| | Sonnet without | Sonnet with | Haiku without | Haiku with |
| --- | --- | --- | --- | --- |
| Solved, all 17 tasks | 51/51 | 51/51 | 46/51 | 48/51 |
| Solved, 5 find-the-problem tasks | 15/15 | 15/15 | 13/15 | 13/15 |
| Solved, 2 Steam tasks | 6/6 | 6/6 | **1/6** | **5/6** |
| Runs that loaded a skill | 0/51 | 40/51 | 0/51 | 22/51 |
| Runs that ran a checker script | 0/51 | 37/51 | 0/51 | 16/51 |
| Cost (51 runs) | $4.65 | $5.25 | $0.33 | $0.35 |

- **Sonnet solves every task either way.** That includes the find-the-problem tasks, where it
  found the one bad path or GUID among 87-114 files from what it already knows. With the
  skills available, it loaded one in 40 of 51 runs and usually ran the checker too, for 13%
  more cost. So for Sonnet the skills add a verification step, not solved tasks.
- **Haiku is where the skills made a difference, and only on Steam.** Without the skill it
  left `SetLive "default"` in the app build (the build goes live to every player on upload)
  in all three `steam-upload-prep` runs, and shipped `_DoNotShip` folders or logs in two of
  three `steam-patch-upload` runs. Every Haiku run that loaded `steam-release-checklist`
  solved its task. The one "with" run that didn't load it made the same `SetLive` mistake.
  At 6 runs a side, 5/6 vs 1/6 is suggestive (Fisher's exact test, two-sided p = 0.08), not
  proven. The 2026-12-01 rerun above, with 10 runs per task and condition, confirmed it: 4/20 vs 20/20.
- **Haiku with skills lost two runs that the other side solved.** In `loc-playtest-strings` it
  missed a placeholder mismatch after trying to Glob the skill folder, which the sandbox
  refuses. In `roblox-publish-review` it fixed the loop, then also rewrote working late-join
  code, which the task counts as an unrequested edit. With 3 runs per task, a difference
  of one run is noise.
- **Haiku used the skills about half as often** (22 of 51 runs, against 40 for Sonnet).
- **What this suggests:** the skills help most where the right answer depends on a rule that
  isn't common knowledge (Steam's `SetLive` and depot exclusions) and the model is smaller.
  Next: more tasks built around rules like that (four were added after this run), and more
  Haiku runs to tighten the Steam result (done on 2026-12-01, above).

How the numbers were checked. A one-run smoke test came first, and it showed that the
Godot and Roblox find-the-problem projects had real bugs in their "clean" files: exits that
missed the player's collision layer, a Continue button that loaded a missing level, and a
DataStore load failure that would overwrite saves. Agents fixed those bugs correctly, and
the check then failed them for touching files that weren't broken. The generator was fixed
before the full run. After the run, six Unreal "failures" turned out to be a correct
`TWeakObjectPtr` fix that the check didn't accept. The check was widened and every run
rescored with `run_evals.py rescore`, so the table uses the final checks. Three Sonnet runs
also waited about 9 minutes after answering, for a hung command that Claude Code had moved
to the background, so wall time isn't reported. `result.json` now records the agent's active
time as `agent_seconds`.

**Earlier pilot, same day:** Claude Code 2.1.316 with Sonnet, 1 run per task, on the first 12
tasks. Both conditions solved 12/12, and skills were loaded in 8 of 12 runs at about the same
cost. Before that, one pilot was void: the runner left the Skill tool out of `--tools`, and it
refused chained shell commands. Both are fixed, and the summary warns about refused commands.

## What the skill bodies teach that no checker tests (#34)

`minimal` matched the full skill in #25, but on tasks where the checker reports the whole bug.
To find tasks where a body *could* matter, each body of a skill with a checker was split into
what the checker already reports and what only the text teaches. The Blender skills (no eval
tasks yet) and `game-repo-setup` (its script writes files, it doesn't check them) are left out.

| Skill | Body words | Finding table | Body-only rules a file check could test | Body-only, no file check |
| --- | --- | --- | --- | --- |
| `unity-csharp` | 1767 | 365 | Renaming a serialized field without `[FormerlySerializedAs]`; `+=` in `OnEnable` with no `-=` in `OnDisable`; moving a Rigidbody through `transform.position`; `Lerp(a, b, 0.1f)` smoothing; statics not reset when Domain Reload is off; runtime state kept in a ScriptableObject; awaiting one `Awaitable` twice; Unity API used after `BackgroundThreadAsync` | Read the version, input setting and packages before writing; ask before changing files the user didn't mention; input and movement templates |
| `steam-release-checklist` | 1159 | 340 | Don't delete files from the build folder (already scored by `steam-upload-prep`); Unreal patch packaging flags (`-patchpaddingalign`); test with `"Preview" "1"` first | Release timeline, artwork content rules, SteamCMD and Steam Guard, never log in or upload for the user |
| `game-localization` | 1100 | 399 | Sentences built from translated pieces; `if n == 1` instead of the plural API; no context on ambiguous short strings; text in code constants; missing translations filled by machine without a fuzzy mark | Engine pipeline notes (Godot, Unity, Unreal) |
| `unity-asmdef-graph` | 964 | 294 | Asmdef code using a class from `Assembly-CSharp` (the body says the checker can't see it); `defineConstraints` or `versionDefines` that turn an assembly off; keeping `autoReferenced: true`; never editing an asmdef's `.meta` | Tell the user everything recompiles; the test-assembly recipe |
| `roblox-luau-lint` | 783 | 206 | The server not validating what a client sends (already scored by `roblox-shop-remote`); saving over player data after a failed load inside `pcall`; removing a `require(assetId)` without asking | Reading Studio-only code through MCP |
| `unity-project-hygiene` | 551 | 156 | Never regenerate a `.meta` except for a duplicate GUID; on a duplicate, keep the GUID the other assets reference | Smart Merge setup, reimport warnings |
| `godot-project-lint` | 444 | 110 | `path-case`: change the reference, don't rename the file (the message doesn't say so; scored by `godot-texture-case`); don't hand-edit `.tscn` paths for `stale-path`; convert a Godot 3 project with the converter, not by hand | |
| `unreal-project-hygiene` | 379 | 178 | none: `raw-uobject-member` is checked | Rebuilding after "Modules are missing"; ask before deleting `Saved/` |

Word counts are the body without the frontmatter. "Finding table" is the words in the table of
finding codes.

- **About 29% of the body words (2048 of 7147) are finding tables, which mostly repeat the
  checker's own messages.** `duplicate-guid`, `setlive-default` and `stale-path` each print the
  fix, so an agent that runs the checker reads it anyway. These tables are the first thing to cut.
- **Most body-only rules are about code the agent writes, not files it checks.** Unity C#
  and localization have the most. That's where the new tasks should come from.
- **Some body-only text can't be cut, only moved.** The Steam timeline and artwork rules are
  in the skill's `description`, so the skill promises them, but no eval can score them. They
  can go in a file the body links to.
- **Three existing tasks already score a body-only rule:** `roblox-shop-remote`,
  `godot-texture-case` and `steam-upload-prep` (build folder untouched). Haiku solved the
  first two without any skill on 2026-11-29, so they don't show the body is needed.

Candidate tasks, most promising first. Each needs a test that the plugin's checker reports
nothing about the hidden problem:

1. **Assembly-CSharp reference from an asmdef** (`unity-asmdef-graph`). The user added their
   first `.asmdef` and now gets "type or namespace could not be found". The fix gives the
   class it uses its own asmdef; deleting the new asmdef or moving everything back fails.
   Built as `unity-assembly-split`: Haiku solves it 5/5 without any skill.
2. **Renaming a serialized field** (`unity-csharp`). "Rename `spd` to `moveSpeed`" in a
   MonoBehaviour that prefabs set to non-default values. It passes with
   `[FormerlySerializedAs("spd")]`, or with every prefab and scene updated to the new name.
   `unity_csharp_lint.py` now reports this (`renamed-serialized-field`), so the task would
   measure the checker run, not the skill body.
3. **Sentences built from pieces** (`game-localization`). "Show how many coins the player
   has, in every language", in a Godot project with `en`/`de`/`pl` tables. It passes with
   one key and a placeholder, and plurals through `tr_n` (Polish needs three forms). It fails
   with `tr("You have") + str(n)` or `if n == 1`.
4. **Saving over data after a failed load** (`roblox-luau-lint`). "Some players lose their
   progress": `GetAsync` is inside `pcall`, but a failed load starts the session with
   defaults, and the leave handler saves them. A generator bug planted the same mistake once
   (above), and agents fixed it unprompted, so this one may be too easy.
5. **Event subscribed in `OnEnable`, never removed** (`unity-csharp`). Damage applies twice
   after a pooled enemy respawns. Probably well known, so a lower priority.

## Running

```bash
python evals/run_evals.py list
python evals/run_evals.py check                         # free: verifies every task's scoring
python evals/run_evals.py run --model sonnet --runs 3   # both conditions, all tasks
python evals/run_evals.py run --tasks roblox-shop-remote --conditions with --runs 1
python evals/run_evals.py run --tasks steam-upload-prep steam-patch-upload --conditions without minimal with --runs 3
python evals/run_evals.py rescore evals/results/<timestamp>  # free: re-score saved runs with the current checks
```

`run` uses the `claude` CLI, which must be signed in (run `claude` once and log in) or have
`ANTHROPIC_API_KEY` set. **It spends tokens.** Each agent run is capped with `--budget`
(default $2), so the worst case is tasks × conditions × runs × budget. Typical runs cost far
less. Use `--jobs 4` to run in parallel. A run that never reaches the model (the CLI isn't
signed in, or an API error before the first turn) is marked **VOID** in the output and the
summary, and `run` exits with an error, so a signed-out CLI can't pass for a model that failed
every task.

Results go to `evals/results/<timestamp>/` (git-ignored):

- `summary.md` / `summary.json`: solved count and average check score per task and condition, plus cost
- `<task>/<condition>-<n>/`: the agent's final project, its output (`agent_stdout.txt`) and `result.json` with every check

If a check turns out to be wrong after a run, fix it and use `rescore` instead of paying for
the runs again. It scores each saved project with the current checks, re-reads the agent's
output and rewrites the summary, which then says when it was rescored.

### The minimal condition

`--conditions minimal` asks whether a skill helps through what it teaches or only because the
agent runs the checker before it says it's done. The two always happen together in the
`with` runs, so those can't tell them apart (#25).

In the minimal condition the agent gets a stub of each plugin, generated for every run from
the real one. Each skill keeps its frontmatter (so the same name and description) and its
`scripts/` folder, and its body is replaced by a few lines that say to run the script before
finishing, with its `${CLAUDE_SKILL_DIR}` path, and to use `--help` for the arguments. There is
no checklist and no rules. A skill without a script keeps its description and says it has none.
To read what the agent gets:

```bash
python evals/run_evals.py minimal-skills core /tmp/core-minimal
```

If `minimal` solves about as often as `with`, the skill bodies can be much shorter.

### Isolation

The agent runs headless (`claude -p`) in a fresh copy of the project in the system temp
folder, outside this repo, so it can't find the toolkit's skills on disk. The runner passes:

- `--restricted`: your user and project settings files are ignored, file tools are confined
  to the project folder, and only the tools named below are available;
- `--strict-mcp-config`: no MCP servers (a connected Roblox Studio or Blender stays out of it);
- `--tools Read,Edit,Write,Glob,Grep,Bash,Skill`. `Skill` is what loads a plugin's skills;
  without it the agent sees the skills listed but can't open them;
- `--allowedTools Bash`: any shell command. Agents chain commands (`cd dir && mv a b`), which
  narrower per-command rules refuse, and the skills' checkers are Python scripts anyway;
- `--plugin-dir plugins/<name>` only in the **with** condition, and the generated stub
  plugin's folder in the **minimal** condition;
- `--no-session-persistence` and `--max-budget-usd`.

The agent can run any shell command, starting in that folder. Only run agents you trust, or
run the evals in a container or VM.

Each run records, from Claude Code's stream-json output, which skills the agent loaded, how
many checker scripts it ran and how many commands were refused. The summary shows how often
the skills were used, and warns when refused commands crippled a run.

### Other agents

```bash
python evals/run_evals.py run --agent-cmd '["my-agent", "exec", "{prompt}"]' --skills-into .agents/skills
```

`{prompt}` is replaced with the task prompt. `{plugin_dirs}` expands to the plugin folders in
the "with" and "minimal" conditions, or to nothing in the "without" condition. `--skills-into` copies the
skill folders into the project instead, for agents that read project-level skills.

## Adding a task

```
evals/tasks/<id>/
  task.json      # id (= folder name), title, plugins, prompt, checks, optional solution_delete and hidden
  project/       # the starting project: as small as possible, or big enough to hide the problem in
  solution/      # files that overwrite project/ to make a known-good fix
```

| Check `type` | Passes when |
| --- | --- |
| `no_findings` | A checker (`tool`: `godot`, `unity`, `asmdef`, `csharp`, `unreal`, `loc`, `steam`, `luau`) reports no error, or nothing matching `codes`, optionally only for `file` |
| `contains` / `not_contains` | Every / no regex in `patterns` matches `file` (or any file matching `glob`) |
| `glob_contains` | At least one file matching `glob` contains all `patterns` |
| `exists` / `missing` | All `files` exist / don't exist |
| `unchanged` | All `files` are byte-identical to the starting project |
| `unchanged_except` | Every starting file except those matching the `files` globs still exists, byte-identical |
| `meta_guid` | `file`'s Unity `.meta` has `guid` |
| `csv_column_unchanged` | A CSV `column` keeps its values (rows that were malformed at the start are skipped, and so are the `except` keys) |
| `csv_cell` | The CSV cell for `key` and `column` is exactly `value` (parsed, so quoting style doesn't matter) |
| `steam_ships` | Some depot of the app scripts in `scripts` uploads every one of `files` (catches over-broad exclusions) |
| `any_of` | At least one of the nested `checks` passes (a task with two correct fixes, such as new API or a project setting) |
| `asmdef_sees` | For each `[user, used]` script pair in `pairs`, `user` compiles in an assembly that can use `used`'s types: the same assembly, an `.asmdef` it references (by name or `GUID:`), or an auto-referenced `.asmdef` when `user` is in `Assembly-CSharp`. An `.asmdef` can't see `Assembly-CSharp`. `"pairs": "scan"` takes the pairs from the project's code (a file naming a type declared in another file), so any fix that compiles passes |

A top-level check with `"report_only": true` is still run and saved in `result.json`, and the
summary says how many runs passed it, but it doesn't count toward `solved` or the score. Use it
for things worth watching that shouldn't fail an otherwise correct fix, such as defensive edits
to files that weren't broken (`unity-release-exceptions`).

Then run `python evals/run_evals.py check`: the starting project must fail and the solution
must pass. Add plausible **wrong** fixes to `tests/test_evals.py` when a check exists to catch
them. Keep prompts free of hints about the skills.

## Caveats

- Twenty-one tasks is a small sample, and the scoring is text patterns and static checks, not a
  running engine. A creative correct fix can fail a pattern; check `result.json` before trusting
  a surprising number.
- Agents are non-deterministic: use `--runs 3` or more and report solved counts, not single
  runs.
- The tasks were written by the toolkit's authors around problems the skills cover, so they
  measure whether the skills do their job, not how often these problems occur in real projects.
