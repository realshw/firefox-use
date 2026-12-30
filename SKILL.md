---
name: firefox-use
description: Drive the session's live Firefox with Selenium to read pages, search, fill forms, upload files, use logged-in sites, call APIs, and download files. Use instead of curl, wget, or other HTTP or search tools when a task needs Firefox cookies, tabs, or logins.
---

# Firefox Use

Drive the session's live Firefox through a persistent Selenium REPL in tmux. Reuse an existing snippet before writing inline code, run one block at a time, and cite every page you use.

## List snippets

`scripts/help.py` lists sites, snippet summaries, and public function signatures without running any code. Run it from the skill root.

```bash
scripts/help.py snippets
scripts/help.py snippets/<site>
scripts/help.py snippets/<site>/<file>.py
```

## Run a block

`scripts/exec.py` reads one Python block from stdin and sends it to tmux target `cowork:selenium`. The `driver` object and namespace persist between blocks. Run from the skill root so `snippets/...` paths resolve.

```bash
scripts/exec.py <<'PY'
exec(open("snippets/bing/search.py").read())
bing_print_results(bing_search(driver, "hello world"), n=3)
PY
```

Only one block runs at a time; `scripts/exec.py` refuses to send while the REPL is busy. Write inline code when no snippet fits. Set `COWORK_TARGET` or `COWORK_TIMEOUT` to override the target or timeout.

If `scripts/exec.py` cannot read `cowork:selenium` or reports that the target is gone, the REPL window is missing. Ask the user to restart it, or set `COWORK_TARGET` to an existing REPL window and retry. Do not create a new REPL.

## Work with pages

Wait on conditions with `wait_value()` or `wait_js()` instead of fixed delays. Pass `stable_ticks` when a value must stop changing before you use it.

Load pages with `goto()`. Snippet API calls require a loaded page on the same site. Use `fetch_text()`, `fetch_json()`, or `fetch_bytes()` from that page for HTTP requests instead of `curl`, `wget`, or another fetch tool. Close tabs you opened that your answer does not cite.

## Download files

Use Firefox's download flow instead of fetching files yourself. Call `download_url()` when Firefox treats the response as a download. Call `download_blob_url()` for media or cross-origin URLs that Firefox would play inline.

## Connect and sign in

Call `driver = connect()` once per session. Do not start a separate browser. If the session dies or its window disappears, run `driver = reattach()`. Firefox keeps its tabs and login state.

If `reattach()` fails, Firefox is closed or Marionette is not listening. Stop retrying and ask the user to restart Firefox with `-marionette` on port `2828`, then run `driver = reattach()`.

The browser profile is already signed in. Reuse its cookies and open tabs instead of signing in again, and do not type passwords or read one-time codes. Do not read browser profile files; work through Firefox and the helpers instead.

When a login, CAPTCHA, 2FA, or sudo prompt blocks an action, ask the user to finish it in Firefox. Wait for the page to return and verify the result. Do not trust the redirect alone.

## Cite sources

Use `bing_search()` when you are unsure where to find something. Name the page and URL beside each fact it supports.

## Helpers

| Task       | Helpers                                                        |
| ---------- | -------------------------------------------------------------- |
| Session    | [`connect()`][1], [`reattach()`][1]                            |
| Navigation | [`goto()`][2], [`page_text()`][3], [`sections_find()`][3]      |
| Waiting    | [`wait_value()`][4], [`wait_js()`][4]                          |
| Fetching   | [`fetch_text()`][5], [`fetch_json()`][5], [`fetch_bytes()`][5] |
| Tabs       | [`tabs_list()`][6], [`tabs_close()`][6]                        |
| Downloads  | [`download_url()`][7], [`download_blob_url()`][7]              |
| Search     | [`bing_search()`][8], [`bing_search_many()`][8]                |

[1]: snippets/common/session.py
[2]: snippets/common/navigate.py
[3]: snippets/common/page_sections.py
[4]: snippets/common/wait.py
[5]: snippets/common/fetch.py
[6]: snippets/common/tabs.py
[7]: snippets/common/download.py
[8]: snippets/bing/search.py
