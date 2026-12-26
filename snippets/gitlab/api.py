"""Query the GitLab JSON API from a tab already open on GitLab."""

from urllib.parse import quote, urlencode

exec(open("snippets/common/fetch.py").read())
exec(open("snippets/gitlab/browser.py").read())


def _gitlab_project_key(project):
    return quote(str(project).strip("/"), safe="")


def gitlab_api_url(path, project=None, host=GITLAB_DEFAULT_HOST, **params):
    """Build an API v4 url from an endpoint path, an optional project, and query params.

    project (numeric id or 'group/project') scopes path under /projects/<key>/; without project, path is an
    API path. A full URL in path is kept and only gets params.
    """
    if path.startswith("http"):
        url = path
    else:
        base = "https://%s/api/v4" % host
        path = str(path).lstrip("/")
        if project is None:
            url = base + ("/" + path if path else "")
        else:
            url = base + "/projects/" + _gitlab_project_key(project) + ("/" + path if path else "")
    if params:
        query = {k: ("true" if v is True else "false" if v is False else v) for k, v in params.items() if v is not None}
        url += ("&" if "?" in url else "?") + urlencode(query)
    return url


def gitlab_api_get(driver, path, project=None, host=GITLAB_DEFAULT_HOST, timeout=60, **params):
    """Return parsed JSON for a GitLab API endpoint; project and params follow gitlab_api_url.

    The tab must already be on host; raises RuntimeError on HTTP or fetch failure.
    """
    # The API lives on the site's own origin; another host turns the fetch into a NetworkError.
    return fetch_json(driver, gitlab_api_url(path, project=project, host=host, **params), timeout=timeout)


def gitlab_project_info(driver, project, host=GITLAB_DEFAULT_HOST, timeout=60):
    """The project JSON: id, path_with_namespace, default_branch, last_activity_at, namespace and web_url.

    Accepts numeric project ids and 'group/project' paths.
    """
    return gitlab_api_get(driver, "", project=project, host=host, timeout=timeout)


def gitlab_project_members(driver, project, host=GITLAB_DEFAULT_HOST, timeout=60, **params):
    """Return a project's members, including inherited ones, as API dicts with username and access_level.

    Defaults to 100 per page.
    """
    # Uses members/all rather than members so group maintainers are included. The tab must already be on
    # host, and pass query or page once a project has more members than one page holds. On
    # gitlab.archlinux.org this endpoint answers HTTP 401 Unauthorized even for public projects, so treat
    # membership as unavailable there instead of retrying.
    params.setdefault("per_page", 100)
    return gitlab_api_get(driver, "members/all", project=project, host=host, timeout=timeout, **params)


def gitlab_repository_commits(driver, project, ref_name=None, host=GITLAB_DEFAULT_HOST, timeout=60, **params):
    """The project's commits on ref_name (default: its default branch), newest first.

    Each commit carries id, title, author_name and created_at; defaults to 20 per page.
    """
    params.setdefault("per_page", 20)
    if ref_name is not None:
        params["ref_name"] = ref_name
    return gitlab_api_get(driver, "repository/commits", project=project, host=host, timeout=timeout, **params)


def gitlab_merge_requests_list(driver, project, state="opened", host=GITLAB_DEFAULT_HOST, timeout=60, **params):
    """The project's merge requests in state ('opened', 'merged', 'closed' or 'all'), newest first.

    Defaults to 20 per page; extra keyword arguments become GitLab API filters such as labels.
    """
    params.setdefault("per_page", 20)
    if state is not None:
        params["state"] = state
    return gitlab_api_get(driver, "merge_requests", project=project, host=host, timeout=timeout, **params)


def gitlab_labels(driver, project, host=GITLAB_DEFAULT_HOST, timeout=60, **params):
    """The project's labels as API dicts with name and description; defaults to 100 per page.

    Label descriptions explain workflow labels such as status::unconfirmed.
    """
    params.setdefault("per_page", 100)
    return gitlab_api_get(driver, "labels", project=project, host=host, timeout=timeout, **params)


def _gitlab_user_id(driver, user, host=GITLAB_DEFAULT_HOST, timeout=60):
    uid = str(user).strip()
    if uid.isdigit():
        return uid
    rows = gitlab_api_get(driver, "users", host=host, timeout=timeout, username=uid)
    if not rows:
        raise RuntimeError("gitlab: no user named %r" % uid)
    return rows[0]["id"]


def gitlab_user_info(driver, user, host=GITLAB_DEFAULT_HOST, timeout=60):
    """A GitLab user as an API dict; user is a numeric id or a username.

    The public fields include id, username, name, state, created_at, locked and bot.
    """
    # /users?username= returns a list while the user endpoint takes the numeric id, so a username is
    # resolved first. Private fields such as last sign-in are not exposed and read as None.
    uid = _gitlab_user_id(driver, user, host=host, timeout=timeout)
    return gitlab_api_get(driver, "users/%s" % uid, host=host, timeout=timeout)


def gitlab_user_events(driver, user, host=GITLAB_DEFAULT_HOST, timeout=60, per_page=20):
    """A user's public GitLab events, newest first; user is a numeric id or a username.

    Events cover public activity only; an old newest event means no recorded public activity.
    """
    uid = _gitlab_user_id(driver, user, host=host, timeout=timeout)
    return gitlab_api_get(driver, "users/%s/events" % uid, host=host, timeout=timeout, per_page=per_page)
