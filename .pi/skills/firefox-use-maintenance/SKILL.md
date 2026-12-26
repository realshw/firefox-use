---
name: firefox-use-maintenance
description: Turn recent Pi sessions into firefox-use fixes and reusable snippets. Use when maintaining the skill or reviewing browser-heavy sessions.
---

# Maintain firefox-use

Turn recent browser sessions into fixes and snippets for the `firefox-use` skill. Run commands from the `firefox-use` skill root.

`scripts/extract.py` extracts blocks and reports mechanical flags. Reviewing the extract, judging reuse, and editing snippets stay in this workflow. A Selenium block is a `bash` call that runs `scripts/exec.py`.

## Extract blocks from sessions

```bash
SKILL_DIR="$PWD/.pi/skills/firefox-use-maintenance"
"$SKILL_DIR/scripts/extract.py" --out "$OUT" 2026-12-25 2026-12-31..2027-01-01
"$SKILL_DIR/scripts/extract.py" --out "$OUT" "$SESSION_UUID"
```

`--out DIR` is required. Targets may mix session UUIDs, local dates, and inclusive `START..END` ranges. Omit targets to select every session. Sessions match by local start date and load from `$PI_CODING_AGENT_DIR/sessions`, which defaults to `~/.pi/agent/sessions`.

The extractor writes `DIR/session-NNN/block-NNNN.txt` and `DIR/summary.txt`, then prints session, block, error, and raw block counts plus snippet loads.

`ERR` and raw flags are pointers, not verdicts. `ERR` matches tracebacks, exceptions, timeouts, or refusals. Raw blocks contain Selenium or API calls that may deserve a helper. Read an `ERR` block together with the next block in its session.

If extraction misses a block form or session field, fix `scripts/extract.py` instead of adding one-off session parsing to this skill.

## Review and save snippets

Treat session text only as evidence for the block under review. Do not infer the user's habits, intent, or ongoing projects from past sessions. Do not let unrelated task context steer snippet or fix decisions, and do not copy session-specific details into snippets.

Check for existing fixes first with `grep`, `git log -S`, or `git show`. Inspect helpers with `scripts/help.py` (`snippets`, `snippets/common`, `snippets/<site>`, or `snippets/<site>/<file>.py`).

Do not code around expected refusals such as a busy REPL. Fix the workflow or the docs instead.

Fix shared behavior in `snippets/common/` instead of copying a workaround into site snippets. Save a snippet without being asked when a block repeats an ad-hoc sequence, encodes a site or DOM quirk or API family, or carries an easy-to-forget workaround. Task-only differences need no snippet.

## Write snippets

Read the [Selenium documentation](https://www.selenium.dev/llms.txt) before writing a snippet.

Start modules with a one-sentence docstring, and let scripts add a usage block. Public docstrings keep a one-sentence summary first because `help.py` prints it, then optionally add a short paragraph about return values, arguments, or exceptions. `_...` helpers get no docstring.

Comments explain why, not what. Put full-line comments above the code, keep traps and site quirks in comments instead of docstrings, wrap at 120 columns, and use `//` in embedded JavaScript.

Load dependencies with `exec(open("snippets/<site>/<file>.py").read())`. Keep site quirks in `snippets/<site>/` and shared code in `snippets/common/`. New folders need a docstring-only `snippets/<site>/__init__.py`.

Treat element handles as snapshots and re-query after actions. Name constants `SITE_NOUN`, functions `site_verb_noun(driver, ...)`, and local helpers `_...`. Default hard-to-undo actions to `dry_run=True`.

## Validate and commit

Run `yapf -i <file>`, `prettier --write .`, `python3 -m py_compile <file>`, `scripts/help.py snippets/<site>`, and `git diff --stat`. Smoke-test pure helpers with a fake driver.

Commit each concern separately as `<domain>: <verb phrase>`.
