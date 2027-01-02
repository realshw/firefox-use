---
name: firefox-use-maintenance
description: Inspect recent Pi sessions for browser patterns, then save reusable firefox-use snippets and fixes.
---

# Maintain firefox-use

Turn recent browser sessions into fixes and snippets for the `firefox-use` skill. Run commands from the `firefox-use` skill directory unless a section says otherwise.

`scripts/extract.py` extracts blocks and reports mechanical flags. Reviewing the extract, judging reuse, and editing snippets remain part of the workflow. A Selenium block is a `bash` tool call that runs `scripts/exec.py` against the browser REPL; temporary `python3 -i` tmux harness tests are ignored.

## Extract blocks

Run these from this skill's directory:

```bash
scripts/extract.py --out DIR YYYY-MM-DD
scripts/extract.py --out DIR YYYY-MM-DD..YYYY-MM-DD
scripts/extract.py --out DIR UUID
```

`--out DIR` is required. Targets may mix session UUIDs, local dates, and inclusive `START..END` ranges. Omit targets to select every session. Sessions match by local start date and load from `$PI_CODING_AGENT_DIR/sessions`, which defaults to `~/.pi/agent/sessions`. Use `scripts/extract.py` for session access; do not open, grep, or parse session JSONL files directly.

The extractor writes `DIR/session-NNN/block-NNNN.txt` and `DIR/summary.txt`. It prints `MATCHED SESSIONS`, `SESSIONS`, `BLOCKS`, `ERROR BLOCKS`, and `RAW BLOCKS` counts along with `SNIPPET LOADS`. `MATCHED SESSIONS` counts every matching session, including those with no blocks; `SESSIONS` counts only sessions that contain at least one block.

`ERR` statuses and raw blocks are pointers, not verdicts. `ERR` marks tracebacks, exceptions, timeouts, or refusals. Raw blocks contain Selenium or API calls that may deserve a helper. Read an `ERR` block together with the next block in its session.

When `SESSIONS` is 0, report that the target sessions contain no browser blocks. Do not widen the target range to look for unrelated blocks. If extraction misses a block form or session field, update `scripts/extract.py` and re-run it rather than adding one-off session parsing to the skill or to shell commands.

## Review and save snippets

Run review commands from the `firefox-use` skill directory. Treat session text only as evidence for the block under review. Do not infer the user's habits, intent, or ongoing projects from past sessions, and do not let unrelated task context steer snippet or fix decisions. Do not copy session-specific details into snippets.

Check for existing fixes first with `grep`, `git log -S`, or `git show`; a block can show a diff or edit that was never committed, so verify the current file. Use `scripts/help.py` to inspect helpers (`snippets`, `snippets/common`, `snippets/<site>`, or `snippets/<site>/<file>.py`).

Do not code around expected refusals such as a busy REPL. Fix the workflow or the docs instead.

Fix shared behavior in `snippets/common/` instead of copying a workaround into site snippets.

Save a snippet without being asked when a block repeats an ad-hoc sequence, encodes a site quirk, DOM quirk, or API family, or carries an easy-to-forget workaround. Task-specific differences do not need a snippet.

Keep extraction changes inside `snippets/`; touch `SKILL.md` only for helper links, and leave `scripts/` and the maintenance skill unchanged unless the user asks.

## Write snippets

Read the [Selenium documentation][1] when a snippet uses a Selenium API or behavior that existing snippets do not already demonstrate.

Start each snippet module with a one-sentence docstring. Scripts also include a usage block in their docstring. For public functions, put a one-sentence summary first because `scripts/help.py` prints it, then optionally add a short paragraph about return values, arguments, or exceptions. `_...` helpers get no docstring.

Comments explain why, not what. Put full-line comments above the code, keep traps and site quirks in comments instead of docstrings, wrap at 120 columns, and use `//` in embedded JavaScript.

Load dependencies with `exec(open("snippets/<site>/<file>.py").read())`. Keep site quirks in `snippets/<site>/` and shared code in `snippets/common/`. New folders need a docstring-only `snippets/<site>/__init__.py`.

Treat element handles as snapshots and re-query after actions. Name constants `SITE_NOUN`, functions `site_verb_noun(driver, ...)`, and local helpers `_...`. Default hard-to-undo actions to `dry_run=True`.

Keep `SKILL.md` in sync when public helpers change: update the Helpers table for commonly used helpers, and link each helper to its snippet file with a reference-style link numbered from `[1]`, such as `[connect()][1]`.

## Validate and commit

Run these checks, and smoke-test pure helpers with a fake driver:

```bash
yapf -i <file>
prettier --write .
python3 -m py_compile <file>
scripts/help.py snippets/<site>
git diff --stat
```

Commit each concern separately as `<domain>: <verb phrase>`.

[1]: https://www.selenium.dev/llms.txt
