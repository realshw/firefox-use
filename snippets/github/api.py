"""Query the GitHub JSON API from a tab already open on github.com."""

from urllib.parse import quote, urlencode

exec(open("snippets/common/fetch.py").read())

GITHUB_API_BASE = "https://api.github.com"


def _github_repo_path(slug):
    return "/repos/" + str(slug).strip("/")


def github_api_url(path, **params):
    """Build an api.github.com url from a path ('/repos/...' or 'repos/...'), full url, and query params."""
    if path.startswith('http'):
        url = path
    else:
        url = GITHUB_API_BASE + (path if path.startswith('/') else '/' + path)
    if params:
        query = {k: ('true' if v is True else 'false' if v is False else v) for k, v in params.items() if v is not None}
        url += ('&' if '?' in url else '?') + urlencode(query)
    return url


def github_api_get(driver, path, timeout=60, **params):
    """Return the parsed JSON for a GitHub API path, with params appended as query values.

    The tab should already be on github.com (api.github.com allows CORS from it); raises RuntimeError on
    failure.
    """
    return fetch_json(driver, github_api_url(path, **params), timeout=timeout)


def github_repo_info(driver, slug, timeout=60):
    """The repository JSON for slug: default_branch, description, stars, forks, license and pushed_at.

    Never opens the repo page; the tab only has to be on github.com. For the rendered page, use
    github_read_repo_info(driver) in snippets/github/repo.py.
    """
    return github_api_get(driver, _github_repo_path(slug), timeout=timeout)


def github_repo_exists(driver, slug, timeout=60):
    """True when the repository API returns 2xx for slug, False on 404, raising on other failures."""
    # github_repo_info raises on 404, which aborts a loop checking a repo's old and new names after a rename.
    url = github_api_url(_github_repo_path(slug))
    status = fetch_status(driver, url, timeout=timeout)
    if status == 404:
        return False
    if not 200 <= status < 300:
        raise RuntimeError("%s: HTTP %s" % (url, status))
    return True


def github_repo_releases(driver, slug, latest=False, timeout=60, **params):
    """Repository releases newest first, or the latest release dict when latest is True.

    Each release carries tag_name, name, draft, prerelease, published_at, body and assets; list calls default
    to 30 per page and accept page/per_page.
    """
    path = _github_repo_path(slug) + "/releases"
    if latest:
        return github_api_get(driver, path + "/latest", timeout=timeout)
    params.setdefault("per_page", 30)
    return github_api_get(driver, path, timeout=timeout, **params)


def github_repo_tags(driver, slug, timeout=60, **params):
    """Repository tags as dicts with name and commit.sha, newest first; defaults to 30 per page."""
    params.setdefault("per_page", 30)
    return github_api_get(driver, _github_repo_path(slug) + "/tags", timeout=timeout, **params)


def github_repo_branches(driver, slug, timeout=60, **params):
    """Repository branches as dicts with name and commit.sha; defaults to 30 per page."""
    params.setdefault("per_page", 30)
    return github_api_get(driver, _github_repo_path(slug) + "/branches", timeout=timeout, **params)


def github_repo_contents(driver, slug, path="", ref=None, timeout=60):
    """The contents endpoint at path: a list of entry dicts for a directory, or one file dict.

    File dicts carry base64 content (use github_read_file for text); ref selects a branch, tag or commit.
    """
    path = str(path).strip("/")
    endpoint = _github_repo_path(slug) + "/contents" + ("/" + quote(path, safe="/") if path else "")
    return github_api_get(driver, endpoint, timeout=timeout, ref=ref)


def github_repo_commits(driver, slug, sha=None, timeout=60, **params):
    """Repository commits newest first; sha selects a branch, tag or commit, default the main branch.

    Commits carry sha, commit.message, commit.author.date and commit.committer.date; defaults to 30 per page.
    """
    params.setdefault("per_page", 30)
    if sha is not None:
        params["sha"] = sha
    return github_api_get(driver, _github_repo_path(slug) + "/commits", timeout=timeout, **params)


def github_repo_compare(driver, slug, base, head, timeout=60):
    """Compare base...head, returning status, ahead_by, behind_by, total_commits, commits and file diffs.

    Branch names may contain slashes; both refs are percent-encoded so the comparison stays one path segment.
    """
    compare = quote(str(base).strip(), safe="") + "..." + quote(str(head).strip(), safe="")
    return github_api_get(driver, _github_repo_path(slug) + "/compare/" + compare, timeout=timeout)


def github_org_repos(driver, org, timeout=60, **params):
    """An organization's repositories as API dicts with name, description, stars and pushed_at.

    Defaults to 30 per page; pass sort='updated', type='public' or page/per_page to change the listing.
    """
    params.setdefault("per_page", 30)
    return github_api_get(driver, "/orgs/%s/repos" % str(org).strip("/"), timeout=timeout, **params)


def github_repo_issue(driver, slug, number, timeout=60):
    """One issue or pull request as API JSON: title, state, body, user, labels and comment count.

    Accepts a raw number, '#123' or a number string. For rendered comments, use github_read_issue in
    snippets/github/issues.py instead.
    """
    num = str(number).strip().lstrip('#')
    return github_api_get(driver, _github_repo_path(slug) + "/issues/" + num, timeout=timeout)


def github_search_issues(driver, query, timeout=60, **params):
    """Search issues and pull requests; return the API object with total_count and items.

    query uses GitHub search qualifiers such as 'org:name is:issue is:open'; defaults to 30 per page.
    """
    # The search endpoint has a tighter rate limit than ordinary repository calls.
    params.setdefault("per_page", 30)
    return github_api_get(driver, "/search/issues", timeout=timeout, q=query, **params)
