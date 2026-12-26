"""Fork projects, open merge requests, and read, edit or comment on them on GitLab."""

from urllib.parse import quote

from selenium.webdriver.common.keys import Keys

exec(open("snippets/gitlab/api.py").read())
exec(open("snippets/common/type_verified.py").read())

_GITLAB_MR_TARGET_JS = """
const t = document.body ? document.body.innerText : '';
const m = t.match(/From\\s+(\\S+):(\\S+)\\s+into\\s+(\\S+):(\\S+)/);
return m ? {source_project: m[1], source_branch: m[2], target_project: m[3], target_branch: m[4]} : null;
"""


def _gitlab_set_input(driver, selector, value):
    field = driver.find_element("css selector", selector)
    field.clear()
    field.send_keys(value)
    return field


def _gitlab_click_button(driver, label):
    for button in reversed(driver.find_elements("tag name", "button")):
        if button.is_enabled() and (button.text or "").strip() == label:
            button.click()
            return True
    return False


def gitlab_fork_project(driver,
                        project,
                        namespace=None,
                        name=None,
                        slug=None,
                        host=GITLAB_DEFAULT_HOST,
                        dry_run=True,
                        timeout=90):
    """Fill the fork form for project and create the fork unless dry_run; return its URL or ''.

    namespace picks an entry in the namespace dropdown, which is required before the fork button works.
    """
    # Defaults come from GitLab's form. A new fork is public on Arch's GitLab, so use dry_run until the
    # target namespace and slug are confirmed.
    project = project.strip("/")
    url = "https://%s/%s/-/forks/new" % (host, project)
    if not gitlab_goto(driver, url, timeout=timeout):
        raise RuntimeError("gitlab_fork_project: still on the Anubis challenge page")
    if not wait_js(driver, "!!document.querySelector('input[name=name]')", timeout=timeout):
        raise RuntimeError("gitlab_fork_project: fork form did not load at " + driver.current_url)

    if name is not None:
        _gitlab_set_input(driver, 'input[name=name]', name)
    if slug is not None:
        _gitlab_set_input(driver, 'input[name=slug]', slug)
    if namespace:
        button = None
        for candidate in driver.find_elements("tag name", "button"):
            text = (candidate.text or "").strip()
            if text in ("Select a namespace", namespace):
                button = candidate
                break
        if button is None:
            raise RuntimeError("gitlab_fork_project: no namespace picker on the fork form")
        button.click()
        pick, _ = wait_value(lambda: next(
            (li for li in driver.find_elements("tag name", "li") if (li.text or "").strip() == namespace), None),
                             timeout=timeout,
                             tick=0.2)
        if pick is None:
            raise RuntimeError("gitlab_fork_project: namespace %r not offered" % namespace)
        pick.click()

    chosen_name = driver.find_element("css selector", 'input[name=name]').get_attribute("value")
    chosen_slug = driver.find_element("css selector", 'input[name=slug]').get_attribute("value")
    target = "https://%s/%s/%s" % (host, namespace or "<namespace>", chosen_slug)
    print("GITLAB_FORK: %s -> %s (%s)" % (project, target, chosen_name))
    if dry_run:
        print("GITLAB_FORK: dry_run - form filled, nothing submitted")
        return ""
    if not _gitlab_click_button(driver, "Fork project"):
        raise RuntimeError("gitlab_fork_project: Fork project button not found")
    if not wait_js(driver, "location.pathname.indexOf('/-/forks/new') === -1", timeout=timeout, tick=0.5):
        raise RuntimeError("gitlab_fork_project: fork did not complete at " + driver.current_url)
    gitlab_wait_ready(driver, timeout=timeout)
    print("GITLAB_FORK: created", driver.current_url)
    return driver.current_url


def gitlab_create_merge_request(driver,
                                source_project,
                                source_branch,
                                title,
                                description="",
                                target_project=None,
                                target_branch="main",
                                host=GITLAB_DEFAULT_HOST,
                                dry_run=True,
                                timeout=90):
    """Fill a source_project:source_branch merge request and submit it unless dry_run; return its URL or ''.

    Reads the form's From/into label and checks it against the targets before filling, raising on a
    mismatch.
    """
    # GitLab routes the new-MR form under the source project and targets the fork's upstream by default, so
    # a wrong default would open an MR in the wrong place. An existing MR for the branch makes GitLab leave
    # the new-MR form.
    source_project = source_project.strip("/")
    url = "https://%s/%s/-/merge_requests/new?merge_request%%5Bsource_branch%%5D=%s&merge_request%%5Btarget_branch%%5D=%s" % (
        host, source_project, quote(source_branch, safe=""), quote(target_branch, safe=""))
    if not gitlab_goto(driver, url, timeout=timeout):
        raise RuntimeError("gitlab_create_merge_request: still on the Anubis challenge page")
    if not wait_js(driver, "!!document.querySelector('input[name=\"merge_request[title]\"]')", timeout=timeout):
        raise RuntimeError("gitlab_create_merge_request: new-MR form did not load at " + driver.current_url)

    target = driver.execute_script(_GITLAB_MR_TARGET_JS)
    if target is None:
        raise RuntimeError("gitlab_create_merge_request: could not read the From/into target label")
    if target["source_project"].strip("/") != source_project or target["source_branch"] != source_branch:
        raise RuntimeError("gitlab_create_merge_request: form source is %s:%s, expected %s:%s" %
                           (target["source_project"], target["source_branch"], source_project, source_branch))
    if target["target_branch"] != target_branch:
        raise RuntimeError("gitlab_create_merge_request: form targets %s, expected %s" %
                           (target["target_branch"], target_branch))
    if target_project and target["target_project"].strip("/") != target_project.strip("/"):
        raise RuntimeError("gitlab_create_merge_request: form targets %s, expected %s" %
                           (target["target_project"], target_project))

    _gitlab_set_input(driver, 'input[name="merge_request[title]"]', title)
    if description:
        _gitlab_set_input(driver, 'textarea[name="merge_request[description]"]', description)
    print("GITLAB_MR: %s:%s -> %s:%s | %s" %
          (source_project, source_branch, target["target_project"], target["target_branch"], title))
    if dry_run:
        print("GITLAB_MR: dry_run - form filled, nothing submitted")
        return ""
    if not _gitlab_click_button(driver, "Create merge request"):
        raise RuntimeError("gitlab_create_merge_request: Create merge request button not found")
    if not wait_js(driver,
                   "location.pathname.indexOf('/-/merge_requests/') !== -1 && !location.pathname.endsWith('/new')",
                   timeout=timeout,
                   tick=0.5):
        raise RuntimeError("gitlab_create_merge_request: merge request did not open at " + driver.current_url)
    gitlab_wait_ready(driver, timeout=timeout)
    print("GITLAB_MR: created", driver.current_url)
    return driver.current_url


def gitlab_merge_request_info(driver, project, iid, host=GITLAB_DEFAULT_HOST, timeout=60):
    """The merge request JSON: title, source/target branches, sha, diff_refs and changes_count.

    Uses the same-origin API, so the current tab must be on host.
    """
    return gitlab_api_get(driver, "merge_requests/%s" % iid, project=project, host=host, timeout=timeout)


def gitlab_merge_request_commits(driver, project, iid, host=GITLAB_DEFAULT_HOST, timeout=60):
    """The merge request's commits in order, each with id, title, parent_ids and created_at."""
    return gitlab_api_get(driver, "merge_requests/%s/commits" % iid, project=project, host=host, timeout=timeout)


def gitlab_merge_request_notes(driver, project, iid, host=GITLAB_DEFAULT_HOST, timeout=60, **params):
    """The merge request's notes, each with author, body, system, resolvable and created_at.

    Defaults to oldest first and 100 per page; system notes are included (skip system=true for comments
    only).
    """
    params.setdefault("sort", "asc")
    params.setdefault("per_page", 100)
    return gitlab_api_get(driver,
                          "merge_requests/%s/notes" % iid,
                          project=project,
                          host=host,
                          timeout=timeout,
                          **params)


def gitlab_merge_request_approvals(driver, project, iid, host=GITLAB_DEFAULT_HOST, timeout=60):
    """The merge request's approval status and rules as {'approvals': ..., 'approval_state': ...}.

    Approval is optional when approvals_required is 0 and rules are empty.
    """
    # approvals carries approved, approvals_required, approvals_left and approvers; approval_state lists
    # the rules. Approval is optional even when approved is true without an approvers entry.
    path = "merge_requests/%s" % iid
    return {
        "approvals": gitlab_api_get(driver, path + "/approvals", project=project, host=host, timeout=timeout),
        "approval_state": gitlab_api_get(driver, path + "/approval_state", project=project, host=host, timeout=timeout),
    }


def gitlab_merge_request_changes(driver, project, iid, host=GITLAB_DEFAULT_HOST, timeout=60):
    """The merge request's changed files as API dicts with old_path, new_path, flags and diff.

    GitLab may truncate a large diff and mark the response overflow; use gitlab_read_file for the full file.
    """
    payload = gitlab_api_get(driver, "merge_requests/%s/changes" % iid, project=project, host=host, timeout=timeout)
    return payload.get("changes", [])


def _gitlab_open_merge_request_edit(driver, project, iid, host, timeout, action):
    project = project.strip("/")
    url = "https://%s/%s/-/merge_requests/%s" % (host, project, iid)
    if not gitlab_goto(driver, url, timeout=timeout):
        raise RuntimeError("%s: still on the Anubis challenge page" % action)
    if not wait_js(driver, "!!document.querySelector('[data-testid=\"edit-title-button\"]')", timeout=timeout):
        raise RuntimeError("%s: merge request page did not load at %s" % (action, driver.current_url))
    driver.find_element("css selector", '[data-testid="edit-title-button"]').click()
    if not wait_js(driver, "!!document.querySelector('#merge_request_title')", timeout=timeout):
        raise RuntimeError("%s: edit form did not open at %s" % (action, driver.current_url))
    return project


def gitlab_set_merge_request_title(driver, project, iid, title, host=GITLAB_DEFAULT_HOST, dry_run=True, timeout=90):
    """Edit merge request iid's title in the page and return the title the header ends up showing.

    dry_run fills the field exactly and leaves the edit form open. Raises RuntimeError on a stalled page,
    editor or save.
    """
    # GitLab updates the title in place: [data-testid=edit-title-button] opens #merge_request_title, and
    # Save changes refreshes [data-testid=title-content] without navigating.
    project = _gitlab_open_merge_request_edit(driver, project, iid, host, timeout, "gitlab_set_merge_request_title")
    field = driver.find_element("css selector", "#merge_request_title")
    field.click()
    field.send_keys(Keys.CONTROL, "a")
    field.send_keys(title)
    entered = field.get_attribute("value")
    if entered != title:
        raise RuntimeError("gitlab_set_merge_request_title: field shows %r, expected %r" % (entered, title))
    if dry_run:
        print("GITLAB_MR_TITLE: dry_run - form filled with %r, not saved" % title)
        return entered
    if not _gitlab_click_button(driver, "Save changes"):
        raise RuntimeError("gitlab_set_merge_request_title: Save changes button not found")
    read_title = """return (document.querySelector('[data-testid="title-content"]') || {}).textContent || '';"""
    shown, settled = wait_value(lambda: (driver.execute_script(read_title) or "").strip(),
                                accept=lambda value: value == title,
                                timeout=timeout,
                                tick=0.5)
    if not settled:
        raise RuntimeError("gitlab_set_merge_request_title: title stayed %r at %s" % (shown, driver.current_url))
    print("GITLAB_MR_TITLE: %s!%s -> %r" % (project, iid, shown))
    return shown


def gitlab_set_merge_request_description(driver,
                                         project,
                                         iid,
                                         description,
                                         host=GITLAB_DEFAULT_HOST,
                                         dry_run=True,
                                         timeout=90):
    """Edit merge request iid's description in the page and return the description the API ends up showing.

    dry_run fills and verifies the field without saving. Raises RuntimeError when the page, editor, typing or
    save stalls.
    """
    # [data-testid=edit-title-button] opens both fields; the description is the textarea
    # #merge_request_description and Save changes updates [data-testid=description-content] without
    # navigating. The editor can rewrite a long paste, so type_verified() fills and reads it back exactly.
    project = _gitlab_open_merge_request_edit(driver, project, iid, host, timeout,
                                              "gitlab_set_merge_request_description")
    if not type_verified(driver, description, selector="#merge_request_description"):
        raise RuntimeError("gitlab_set_merge_request_description: description did not type back exactly")
    entered = driver.find_element("css selector", "#merge_request_description").get_attribute("value") or ""
    if dry_run:
        print("GITLAB_MR_DESCRIPTION: dry_run - form filled with %d chars, not saved" % len(entered))
        return entered
    if not _gitlab_click_button(driver, "Save changes"):
        raise RuntimeError("gitlab_set_merge_request_description: Save changes button not found")

    def _read_description():
        info = gitlab_merge_request_info(driver, project, iid, host=host, timeout=timeout)
        return {"description": info.get("description") or ""}

    state, settled = wait_value(_read_description,
                                accept=lambda value: value["description"] == description,
                                timeout=timeout,
                                tick=0.5)
    shown = state["description"] if state else ""
    if not settled:
        raise RuntimeError("gitlab_set_merge_request_description: description stayed %r at %s" %
                           (shown[:120], driver.current_url))
    print("GITLAB_MR_DESCRIPTION: %s!%s -> %d chars" % (project, iid, len(shown)))
    return shown


def gitlab_post_merge_request_comment(driver, project, iid, note, host=GITLAB_DEFAULT_HOST, dry_run=True, timeout=90):
    """Post note as a comment on merge request iid and return True once it appears in the thread.

    dry_run checks the comment box and posts nothing. Raises RuntimeError when the MR page or box is
    missing, typing drifts, or the comment never shows up.
    """
    # The page's Markdown textarea is #note-body; its visible, enabled Comment button submits it, so the
    # button is looked up only after typing.
    if not note.strip():
        raise ValueError("gitlab_post_merge_request_comment: empty note")
    project = project.strip("/")
    url = "https://%s/%s/-/merge_requests/%s" % (host, project, iid)
    if not gitlab_goto(driver, url, timeout=timeout):
        raise RuntimeError("gitlab_post_merge_request_comment: still on the Anubis challenge page")
    if not wait_js(driver, "!!document.querySelector('#note-body')", timeout=timeout):
        raise RuntimeError("gitlab_post_merge_request_comment: comment box not found at " + driver.current_url)
    if dry_run:
        print("GITLAB_MR_COMMENT: dry_run - comment box found, nothing posted")
        return False
    if not type_verified(driver, note, selector="#note-body"):
        raise RuntimeError("gitlab_post_merge_request_comment: comment did not type back exactly")
    clicked = driver.execute_script("""
    const buttons = [...document.querySelectorAll('button')].filter(b => !b.disabled &&
      (b.innerText || '').trim() === 'Comment' && (b.offsetParent || b.getClientRects().length));
    const b = buttons.pop();
    if (b) b.click();
    return !!b;
    """)
    if not clicked:
        raise RuntimeError("gitlab_post_merge_request_comment: enabled Comment button not found")
    marker = note.strip().splitlines()[0][:80]
    _, settled = wait_value(lambda: driver.find_element("tag name", "body").text,
                            accept=lambda value: marker in value,
                            timeout=timeout,
                            tick=0.5)
    if not settled:
        raise RuntimeError("gitlab_post_merge_request_comment: comment never appeared at " + driver.current_url)
    print("GITLAB_MR_COMMENT: posted %r" % marker)
    return True
