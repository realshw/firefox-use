---
name: firefox-use
description: Drive the session's live Firefox with Selenium to read pages, search, fill forms, upload files, use logged-in sites, call APIs, and download files. Use this browser instead of curl, wget, web search and fetch tools, or any other HTTP client.
---

# Firefox use

Drive the session's live Firefox through a persistent Selenium REPL in tmux. The browser keeps its tabs, cookies, and login state across blocks, so you can read and search pages, fill forms, upload files, use logged-in sites, call site APIs, and download files.

Run commands from the skill directory. Reuse an existing snippet before writing inline code, run one block at a time, and cite every page you use.

## List snippets

`scripts/help.py` lists sites, snippet summaries, and public function signatures without running code. Run it from the skill directory:

```bash
scripts/help.py snippets
scripts/help.py snippets/<site>
scripts/help.py snippets/<site>/<file>.py
```

## Run a block

`scripts/exec.py` reads one Python block from stdin and sends it to tmux target `cowork:selenium`. The `driver` object and namespace persist between blocks. Run from the skill directory so `snippets/...` paths resolve.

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

Load pages with `goto()`. Snippet API calls require a loaded page on the same site. Use `fetch_text()`, `fetch_json()`, or `fetch_bytes()` from that page for HTTP requests instead of `curl`, `wget`, or another fetch tool.

Inspect links with `links_list()` or `links_find()`, enumerate controls with `form_controls_list()`, and verify text entry with `type_verified()`. Close tabs you opened that your answer does not cite.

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

| Task | Helpers |
| --- | --- |
| Session | [`connect()`](snippets/common/session.py), [`reattach()`](snippets/common/session.py) |
| Navigation | [`goto()`](snippets/common/navigate.py), [`page_text()`](snippets/common/page_sections.py), [`sections_find()`](snippets/common/page_sections.py) |
| Links | [`links_list()`](snippets/common/links.py), [`links_find()`](snippets/common/links.py) |
| Waiting | [`wait_value()`](snippets/common/wait.py), [`wait_js()`](snippets/common/wait.py) |
| Forms | [`form_controls_list()`](snippets/common/forms.py) |
| Typing | [`composer()`](snippets/common/type_verified.py), [`type_verified()`](snippets/common/type_verified.py) |
| Fetching | [`fetch_text()`](snippets/common/fetch.py), [`fetch_json()`](snippets/common/fetch.py), [`fetch_bytes()`](snippets/common/fetch.py) |
| Tabs | [`tabs_list()`](snippets/common/tabs.py), [`tabs_close()`](snippets/common/tabs.py) |
| Downloads | [`download_url()`](snippets/common/download.py), [`download_blob_url()`](snippets/common/download.py) |
| Output | [`save_text()`](snippets/common/output.py), [`save_json()`](snippets/common/output.py), [`save_bytes()`](snippets/common/output.py) |
| Session store | [`sessionstore_urls()`](snippets/common/sessionstore.py), [`sessionstore_restore()`](snippets/common/sessionstore.py) |
| Search | [`bing_search()`](snippets/bing/search.py), [`bing_search_many()`](snippets/bing/search.py) |
