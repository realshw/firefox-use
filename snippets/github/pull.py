"""Read a GitHub pull request's thread and diff."""

import re

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/github/repo.py").read())
exec(open("snippets/github/issues.py").read())

_GITHUB_PULL_NUM = re.compile(r"/pull/(\d+)")


def _github_build_pull_url(url_or_num, slug):
    if str(url_or_num).startswith('http'):
        return url_or_num
    m = _GITHUB_PULL_NUM.search(str(url_or_num))
    num = m.group(1) if m else str(url_or_num)
    if not slug:
        raise ValueError("read_pull(driver, num) needs slug='owner/repo'")
    return "https://github.com/" + slug.strip("/") + "/pull/" + num


def github_read_pull(driver, url_or_num, slug=None, body_limit=6000, comment_limit=1200):
    """Print and return {title, state, body, comments, url} for a PR.

    Reuses github_read_thread() from snippets/github/issues.py.
    """
    url = _github_build_pull_url(url_or_num, slug)
    goto(driver, url)
    d = github_read_thread(driver)
    print("PR:", d['title'][:90], "|", d['state'] or '-')
    print("BODY:", d['body'][:body_limit] or "(empty)")
    for c in d['comments']:
        print("---- @" + (c['author'] or '?') + ":", c['text'][:comment_limit].replace("\n", " "))
    print("COMMENTS", len(d['comments']), "|", url)
    d['url'] = url
    return d


def github_read_pull_diff(driver, url_or_num, slug=None, out_path=None):
    """Save the PR's unified diff to out_path (default temp dir); print size and file count.

    Returns the text.
    """
    # /pull/N.diff 302s to a host without CORS; read it in a tab of its own (snippets/github/repo.py).
    url = _github_build_pull_url(url_or_num, slug)
    text, ctype = github_read_in_tab(driver, url.rstrip('/') + '.diff', settle=1.5)
    files = text.count("\ndiff --git ") + (1 if text.startswith("diff --git ") else 0)
    out_path = save_text(text, out_path, 'pr.diff', note='%d files' % files)
    return text
