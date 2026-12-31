---
name: firefox-use-maintenance
description: Inspect recent Pi sessions for browser patterns, then save reusable firefox-use snippets and fixes. Use when editing the skill, committing changes, or reviewing browser-heavy sessions.
---

# Maintain firefox-use

Turn recent browser sessions into fixes and snippets for the `firefox-use` skill. Run commands from the `firefox-use` skill root unless a section says otherwise.

`scripts/extract.py` extracts blocks and reports mechanical flags. Reviewing the extract, judging reuse, and editing snippets remain part of the workflow. A Selenium block is a `bash` tool call that runs `scripts/exec.py`.

## Extract blocks

Run these from the maintenance skill root:

```bash
scripts/extract.py --out DIR YYYY-MM-DD
scripts/extract.py --out DIR YYYY-MM-DD..YYYY-MM-DD
scripts/extract.py --out DIR UUID
```

`--out DIR` is required. Targets may mix session UUIDs, local dates, and inclusive `START..END` ranges. Omit targets to select every session. Sessions match by local start date and load from `$PI_CODING_AGENT_DIR/sessions`, which defaults to `~/.pi/agent/sessions`.

The extractor writes `DIR/session-NNN/block-NNNN.txt` and `DIR/summary.txt`. It prints matched session, extracted session, block, error, and raw block counts along with snippet loads. `MATCHED SESSIONS` counts every matching session, including those with no blocks. `SESSIONS` counts only sessions that contain at least one block.

`ERR` and raw flags are pointers, not verdicts. `ERR` matches tracebacks, exceptions, timeouts, or refusals. Raw blocks contain Selenium or API calls that may deserve a helper. Read an `ERR` block together with the next block in its session.

When `SESSIONS` is 0, report that the target sessions contain no browser blocks. Do not scan raw session files or widen the target range to look for unrelated blocks. If extraction misses a block form or session field, update `scripts/extract.py` and re-run it rather than adding one-off session parsing to the skill or to shell commands.

## Review and save snippets

Treat session text only as evidence for the block under review. Do not infer the user's habits, intent, or ongoing projects from past sessions, and do not let unrelated task context steer snippet or fix decisions. Do not copy session-specific details into snippets.

Check for existing fixes first with `grep`, `git log -S`, or `git show`. Use `scripts/help.py` to inspect helpers (`snippets`, `snippets/common`, `snippets/<site>`, or `snippets/<site>/<file>.py`).

Do not code around expected refusals such as a busy REPL. Fix the workflow or the docs instead.

Fix shared behavior in `snippets/common/` instead of copying a workaround into site snippets. Save a snippet without being asked when a block repeats an ad-hoc sequence, encodes a site or DOM quirk or API family, or carries an easy-to-forget workaround. Task-specific differences do not need a snippet.

## Write snippets

Consult the [Selenium documentation][1] when a snippet uses a Selenium API or behavior the existing snippets do not already demonstrate.

Start each module with a one-sentence docstring. Scripts add a usage block. Public docstrings keep a one-sentence summary first because `scripts/help.py` prints it, then optionally add a short paragraph about return values, arguments, or exceptions. `_...` helpers get no docstring.

Comments explain why, not what. Put full-line comments above the code, keep traps and site quirks in comments instead of docstrings, wrap at 120 columns, and use `//` in embedded JavaScript.

Load dependencies with `exec(open("snippets/<site>/<file>.py").read())`. Keep site quirks in `snippets/<site>/` and shared code in `snippets/common/`. New folders need a docstring-only `snippets/<site>/__init__.py`.

Treat element handles as snapshots and re-query after actions. Name constants `SITE_NOUN`, functions `site_verb_noun(driver, ...)`, and local helpers `_...`. Default hard-to-undo actions to `dry_run=True`.

Keep `SKILL.md` in sync when public helpers change: update the Helpers table for commonly used helpers, and use reference-style links numbered from `[1]` in each `SKILL.md`, with definitions at the bottom.

## Validate and commit

Run `yapf -i <file>`, `prettier --write .`, `python3 -m py_compile <file>`, `scripts/help.py snippets/<site>`, and `git diff --stat`. Smoke-test pure helpers with a fake driver.

Commit each concern separately as `<domain>: <verb phrase>`.

[1]: https://www.selenium.dev/llms.txt
