"""Search grep.app code results through its JSON search API."""

import html
import re
from urllib.parse import quote_plus, urlencode

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/fetch.py").read())

GREPAPP_BASE = "https://grep.app"
GREPAPP_SEARCH_URL = GREPAPP_BASE + "/search?q="
GREPAPP_API_URL = GREPAPP_BASE + "/api/search?"
GREPAPP_PAGE_SIZE = 10

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


def _grepapp_snippet_text(snippet):
    return _SPACE_RE.sub(" ", html.unescape(_TAG_RE.sub(" ", snippet or ""))).strip()


def _grepapp_api_url(params, page):
    query = dict(params)
    query["page"] = page
    return GREPAPP_API_URL + urlencode(query)


def _grepapp_params(query, path, path_pattern, repo, lang, words, regexp, case):
    params = {"q": query, "format": "json"}
    for key, value in (
        ("f.path", path),
        ("f.path.pattern", path_pattern),
        ("f.repo", repo),
        ("f.lang", lang),
    ):
        if value:
            params[key] = value
    for key, value in (("words", words), ("regexp", regexp), ("case", case)):
        if value:
            params[key] = "true"
    return params


def grepapp_search(driver,
                   query,
                   path=None,
                   path_pattern=None,
                   repo=None,
                   lang=None,
                   words=False,
                   regexp=False,
                   case=False,
                   pages=1,
                   timeout=60):
    """Search grep.app and return [{repo, path, branch, snippet, url}] for pages 1..pages.

    `snippet` is plain text with highlights stripped. `path` and `repo` map to grep.app's filter fields;
    use `path_pattern` for filenames such as CLAUDE.md at any depth. Pages start at 1; results are deduped
    by repo and path.
    """
    # The API lives on grep.app's own origin; fetch_json from another tab raises NetworkError. The web UI
    # calls /api/search with f.path.pattern for path matching; f.path with a bare filename returns zero.
    # page is 1-based: page=0 answers HTTP 400 "Invalid page parameter".
    if pages < 1:
        raise ValueError("pages must be at least 1")
    params = _grepapp_params(query, path, path_pattern, repo, lang, words, regexp, case)
    goto(driver, GREPAPP_SEARCH_URL + quote_plus(query))
    rows, seen = [], set()
    for page in range(1, pages + 1):
        data = fetch_json(driver, _grepapp_api_url(params, page), timeout=timeout)
        hits = (data.get("hits") or {}).get("hits") or []
        total = (data.get("hits") or {}).get("total")
        print("GREPAPP: page=%d hits=%d total=%s" % (page, len(hits), total))
        if not hits:
            break
        new = 0
        for hit in hits:
            repo_name = hit.get("repo") or ""
            file_path = hit.get("path") or ""
            key = (repo_name, file_path)
            if key in seen:
                continue
            seen.add(key)
            new += 1
            branch = hit.get("branch") or ""
            url = ""
            if repo_name and branch and file_path:
                url = "https://github.com/%s/blob/%s/%s" % (repo_name, branch, file_path)
            snippet = (hit.get("content") or {}).get("snippet") or ""
            rows.append({
                "repo": repo_name,
                "path": file_path,
                "branch": branch,
                "snippet": _grepapp_snippet_text(snippet),
                "url": url,
            })
        if not new or len(hits) < GREPAPP_PAGE_SIZE:
            break
    return rows


def grepapp_print_results(rows, n=10, width=240):
    """Print repo, path, snippet and url for the first n rows."""
    for i, row in enumerate(rows[:n], 1):
        print("%d. %s · %s" % (i, row["repo"], row["path"]))
        if row["snippet"]:
            print("   %s" % row["snippet"][:width])
        if row["url"]:
            print("   -> %s" % row["url"])
    print("SHOWN: %d of %d" % (min(n, len(rows)), len(rows)))
