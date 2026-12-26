"""Read a file from a GitLab repo as plain text."""

import os

exec(open("snippets/gitlab/browser.py").read())
exec(open("snippets/common/output.py").read())


def gitlab_raw_url(project, path, ref="main", host=GITLAB_DEFAULT_HOST):
    """https://<host>/<group>/<project>/-/raw/<ref>/<path>; the form that serves text/plain."""
    return "https://%s/%s/-/raw/%s/%s" % (host, project.strip("/"), ref, path.lstrip("/"))


def gitlab_read_file(driver, project, path, ref="main", out_path=None, host=GITLAB_DEFAULT_HOST, preview=0):
    """Load one repo file in a tab; return its text, optionally writing it to out_path.

    Returns '' and prints NO_FILE on a non-text/plain response; the tab stays on the file.
    """
    # Raw URLs on archlinux.org sit behind an Anubis proof-of-work interstitial, which gitlab_goto() waits
    # past. The challenge page is text/html; verify the content type after it clears so a localized
    # challenge or wrong path is reported as NO_FILE instead of returning HTML as file text.
    url = gitlab_raw_url(project, path, ref, host)
    if not gitlab_goto(driver, url, timeout=90):
        print("NO_FILE:", url, "-> still on the challenge page")
        return ""
    body = driver.find_element("tag name", "body")
    text = body.text
    ctype = driver.execute_script("return document.contentType || ''")
    if ctype and not ctype.startswith("text/plain"):
        print("NO_FILE:", url, "->", ctype, "not text/plain (wrong path or ref?)")
        return ""
    if out_path:
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        save_text(text + "\n", out_path)
    print("FILE:", project.strip("/") + "/" + path + " @" + ref, "->", len(text), "chars", "(" + (ctype or "?") + ")")
    if preview:
        print(text[:preview])
    return text
