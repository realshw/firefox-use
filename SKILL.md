---
name: firefox-use
description: Drive the session's live Firefox with Selenium to read pages, search, fill forms, upload files, use logged-in sites, call APIs, and download files.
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

| Task          | Helpers                                                        |
| ------------- | -------------------------------------------------------------- |
| Session       | [`connect()`][1], [`reattach()`][1]                            |
| Navigation    | [`goto()`][2], [`page_text()`][3], [`sections_find()`][3]      |
| Links         | [`links_list()`][4], [`links_find()`][4]                       |
| Waiting       | [`wait_value()`][5], [`wait_js()`][5]                          |
| Forms         | [`form_controls_list()`][6]                                    |
| Typing        | [`composer()`][7], [`type_verified()`][7]                      |
| Fetching      | [`fetch_text()`][8], [`fetch_json()`][8], [`fetch_bytes()`][8] |
| Tabs          | [`tabs_list()`][9], [`tabs_close()`][9]                        |
| Downloads     | [`download_url()`][10], [`download_blob_url()`][10]            |
| Output        | [`save_text()`][11], [`save_json()`][11], [`save_bytes()`][11] |
| Session store | [`sessionstore_urls()`][12], [`sessionstore_restore()`][12]    |
| Search        | [`bing_search()`][13], [`bing_search_many()`][13]              |

[1]: snippets/common/session.py
[2]: snippets/common/navigate.py
[3]: snippets/common/page_sections.py
[4]: snippets/common/links.py
[5]: snippets/common/wait.py
[6]: snippets/common/forms.py
[7]: snippets/common/type_verified.py
[8]: snippets/common/fetch.py
[9]: snippets/common/tabs.py
[10]: snippets/common/download.py
[11]: snippets/common/output.py
[12]: snippets/common/sessionstore.py
[13]: snippets/bing/search.py
