# Contributing to gamedev-toolkit

Thanks for helping! New skills, fixes to engine facts, and new checks are all welcome, and
so is your first ever pull request. Please read and follow the
[Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to help (no big PR needed)

- **Report an engine fact an agent gets wrong.** If a skill told your agent something that
  is wrong for your Godot, Unity, Unreal, Blender or Roblox version, open a
  [wrong engine fact](https://github.com/flxnsee/gamedev-toolkit/issues/new?template=engine_fact.yml)
  issue. These are the most valuable reports we get.
- **Report a bug** in a checker: a false positive, a missed problem or a crash.
- **Ask for a skill or an engine** you'd like to see.
- **Pick up a [good first issue](https://github.com/flxnsee/gamedev-toolkit/labels/good%20first%20issue)**
  or anything labeled [help wanted](https://github.com/flxnsee/gamedev-toolkit/labels/help%20wanted).
- **Improve the docs**: a clearer README line or a typo fix is a fine first PR.
- **Share your results** in [Discussions](https://github.com/flxnsee/gamedev-toolkit/discussions):
  what the checkers caught in your project helps decide what to build next.

## Your first pull request

You need Git and Python 3.10 or newer. There is nothing to install: the scripts and tests use
only the standard library.

1. Fork the repo and clone your fork.
2. Create a branch: `git switch -c fix/short-description` (or `feat/…`, `docs/…`).
3. Make your change, then run the checks CI runs:
   ```bash
   python tools/validate_skills.py
   python -m unittest discover tests -v
   ```
4. Commit with a message that says what changed ("Report missing UID files in godot-project-lint").
5. Push and open a pull request. The template has a short checklist.

Not sure about something? Open a draft pull request or ask in the issue: a half-finished PR
with a question is better than no PR. Maintainers aim to reply within a few days.

The Blender and Godot smoke tests need those programs and run in CI, so you don't need them
locally. To run them yourself, set `BLENDER` or `GODOT` to the executable's path.

## Layout

```
.claude-plugin/marketplace.json      # lists every plugin
plugins/<engine>/                    # or plugins/core/ (engine-agnostic)
  .claude-plugin/plugin.json         # name must match the marketplace entry
  skills/<skill-name>/
    SKILL.md                         # frontmatter + instructions (< 500 lines)
    scripts/                         # runnable checks (stdlib Python preferred)
    assets/                          # templates the agent copies into projects
    references/                      # long docs loaded only when needed
tests/                               # unittest + fixture projects with planted bugs
tools/validate_skills.py             # spec + manifest validator (runs in CI)
```

## What makes a good skill

1. **One job.** "Lint a Godot project", not "everything about Godot".
2. **The description decides when it triggers.** State what it does *and* when to use it,
   with the words users actually type ("parse error", "references broke", "floaty jump").
   Max 1024 characters.
3. **Prefer a script over prose** whenever the check is deterministic. Scripts must:
   - use only the Python standard library (Blender scripts may use `bpy`/`bmesh`);
   - never modify the user's project unless the skill says so and the agent asks first;
   - print human-readable output and support `--json`;
   - exit 0 / 1 (problems found) / 2 (wrong input).
4. **Tell the agent how to present results and fix them**, including what to ask the user
   before doing anything destructive.
5. **Be precise about versions.** If something changed in Godot 4.4 or Unity 6, say so.
   Don't guess engine facts: link the docs in your PR.

## Adding a skill

1. Create `plugins/<engine>/skills/<skill-name>/SKILL.md`. The `name` must equal
   the folder name (lowercase, digits, single hyphens).
2. If it has a script, add a fixture under `tests/fixtures/` with planted problems *and*
   clean files, and tests in `tests/` that assert both.
3. Run:
   ```bash
   python tools/validate_skills.py
   python -m unittest discover tests -v
   ```
4. Add the skill to the table in `README.md` and to `CHANGELOG.md`.
5. Bump `version` in the plugin's `plugin.json` (minor for new skills, patch for fixes).

## Adding an eval task

If a skill fixes a problem agents get wrong, add a task under `evals/tasks/<id>/`: a small
broken `project/`, a known-good `solution/` and a `task.json` with the prompt and checks.
`python evals/run_evals.py check` must pass. See [evals/README.md](evals/README.md).
The bigger find-the-problem projects are generated: change `tools/make_find_tasks.py` and run
it, not the files it writes.

## Adding an engine

Create `plugins/<engine>/` with a `plugin.json` and add it to
`.claude-plugin/marketplace.json`. The validator fails if a plugin folder isn't listed.
