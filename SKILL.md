---
name: firefox-use
description: Drive the session's live Firefox with Selenium for page reads, searches, forms, uploads, logged-in sites, API calls, and downloads. Use when a task needs the browser's cookies, tabs, or logins, or would otherwise use curl, wget, or another HTTP or search tool.
---

# Automate Firefox with Selenium

Drive the live Firefox browser in this session through a persistent Selenium REPL in tmux. Check for an existing snippet before writing inline code, run one block at a time, and cite every page you use.

## Find snippets

Use `scripts/help.py` to list sites, snippet summaries, and public function signatures without running anything:

```bash
scripts/help.py snippets
scripts/help.py snippets/<site>
scripts/help.py snippets/<site>/<file>.py
```

## Run a block

`scripts/exec.py` reads one Python block from stdin and sends it to the tmux target `cowork:selenium`. `driver` and the namespace persist between blocks. Run blocks from the skill root so `snippets/...` paths resolve. Set `COWORK_TARGET` to use another tmux target, or `COWORK_TIMEOUT` to change the timeout.

```bash
scripts/exec.py <<'PY'
exec(open("snippets/bing/search.py").read())
bing_print_results(bing_search(driver, "hello world"), n=3)
PY
```

Only one block runs at a time. `scripts/exec.py` refuses to send while the REPL is busy. Write inline code when no snippet fits.

If `scripts/exec.py` cannot read `cowork:selenium` or reports that the target is gone, the REPL window is missing. Ask the user to start the window again, or set `COWORK_TARGET` to an existing REPL window and retry. Do not create a new REPL.

## Work with pages

Wait for conditions with `wait_value()` or `wait_js()`. Do not wait for a fixed duration. Pass `stable_ticks` when a value must stop changing before you use it.

Load pages with `goto()`. Snippet API calls need a loaded page on the same site. To make HTTP requests, use `fetch_text()`, `fetch_json()`, or `fetch_bytes()` from that page instead of `curl`, `wget`, or another fetch tool. Close tabs you opened that your answer does not cite.

## Download files

Use Firefox's download flow instead of fetching the file yourself. Call `download_url()` when Firefox treats the response as a download. Call `download_blob_url()` for media or cross-origin URLs that Firefox would play inline.

## Connect and sign in

Call `driver = connect()` once per session. Do not start your own browser. If the session dies or its window disappears, run `driver = reattach()`. Firefox keeps its tabs and login state.

If `reattach()` fails, Firefox is closed or Marionette is not listening. Stop retrying and ask the user to restart Firefox with `-marionette` on port `2828`. Then run `driver = reattach()`.

The browser profile is already signed in. Reuse its cookies and open tabs instead of signing in again, and do not type passwords or read one-time codes.

When a login, CAPTCHA, 2FA, or sudo prompt blocks an action, ask the user to finish it in Firefox. Wait for the page to return, then verify the result. Do not trust the redirect alone.

## Cite sources

Use `bing_search()` when you are unsure where to find something. Name the page and URL beside each fact it supports.

## Helpers

| Task | Helpers |
| --- | --- |
| Session | [`connect()`](snippets/common/session.py), [`reattach()`](snippets/common/session.py) |
| Navigation | [`goto()`](snippets/common/navigate.py), [`page_text()`](snippets/common/page_sections.py), [`sections_find()`](snippets/common/page_sections.py) |
| Waiting | [`wait_value()`](snippets/common/wait.py), [`wait_js()`](snippets/common/wait.py) |
| Fetching | [`fetch_text()`](snippets/common/fetch.py), [`fetch_json()`](snippets/common/fetch.py), [`fetch_bytes()`](snippets/common/fetch.py) |
| Downloads | [`download_url()`](snippets/common/download.py), [`download_blob_url()`](snippets/common/download.py) |
| Search | [`bing_search()`](snippets/bing/search.py), [`bing_search_many()`](snippets/bing/search.py) |
