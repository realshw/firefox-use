"""Read, edit, rename and delete a GitHub repo: its home page, README, tree, files, search results and About."""

import json
import os
import re
import time
from urllib.parse import quote
from selenium.webdriver.common.by import By

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/output.py").read())
exec(open("snippets/github/api.py").read())


def github_open_repo(driver, slug, timeout=45):
    """Load a repo home page; return {name, desc, stars, forks}."""
    goto(driver, "https://github.com/" + slug.strip("/"))
    wait_js(driver, "!!document.querySelector('[data-testid=\"repo-name-link\"]')", timeout)
    info = github_read_repo_info(driver)
    print("REPO:", info["name"], "|", info["stars"], "stars |", info["forks"], "forks |", info["desc"][:80])
    return info


def github_read_repo_info(driver):
    """Current repo page as a dict: name, desc, stars and forks; takes no slug.

    Reads the page already open, so call github_open_repo(driver, slug) first. To fetch metadata for a slug
    without opening the repo page, use github_repo_info() in snippets/github/api.py.
    """
    # Passing a slug here raises TypeError. data-testid is stable; class names are CSS modules with a
    # per-build hash. Match the module prefix with [class*=...] rather than the whole name.
    js = """
    const t = s => { const e = document.querySelector(s); return e ? e.innerText.trim() : ''; };
    const num = s => { const m = t(s).match(/\\(([^)]+)\\)/); return m ? m[1] : t(s).replace(/^\\w+/, '').trim(); };
    const link = document.querySelector('[data-testid="repo-name-link"]');
    const d = document.querySelector('p[class*="SidebarAbout-module"]');
    return {name: link ? link.innerText.trim() : '',
            desc: d ? d.innerText.trim() : '',
            stars: num('[data-testid="star-button"]'),
            forks: num('[data-testid="fork-button"]')};
    """
    return driver.execute_script(js)


def github_read_readme(driver, out_path=None, limit=6000):
    """Save the rendered README to out_path (default temp dir) and print its head."""
    if not driver.execute_script("return !!document.querySelector('article.markdown-body')"):
        print("NO README on this page")
        return ''
    text = driver.execute_script("return document.querySelector('article.markdown-body').innerText")
    out_path = save_text(text + "\n", out_path, 'github_readme.md', note='README')
    print(text[:limit])
    return text


def github_list_tree(driver, limit=80):
    """Print the entry names in the root listing (dirs and files, deduped, order kept).

    Returns the lines; the tree is plain /tree/ and /blob/ links.
    """
    # d marks a dir and f a file. Strip #fragments and ?queries before naming: README heading links point
    # at blob paths with fragments and would list files twice.
    seen = driver.execute_script("""
    const out = [], seen = new Set();
    document.querySelectorAll('a[href*="/tree/"], a[href*="/blob/"]').forEach(a => {
      const href = (a.getAttribute('href') || '').split(/[?#]/)[0];
      const name = href.split('/').slice(5).join('/');
      if (!name || seen.has(name)) return;
      seen.add(name);
      out.push((href.includes('/tree/') ? 'd ' : 'f ') + name);
    });
    return out;
    """)
    for s in seen[:limit]:
        print(s)
    return seen


def github_read_in_tab(driver, url, settle=1.2, timeout=30):
    """Load url in a tab of its own, return (body_text, content_type), then close it and switch back."""
    # File contents cannot be fetch()ed (the raw url redirects cross-origin, and an API call loses the
    # login); this *navigates* a tab and reads document.body, and Firefox renders text/plain in a <pre>.
    # The temporary tab is closed on the way back so repeated reads do not pile up tabs; if switch_to()
    # cannot return, stay on the fetched page rather than raising after a read that already succeeded.
    orig = driver.current_window_handle
    driver.switch_to.new_window('tab')
    temp = driver.current_window_handle
    try:
        driver.get(url)
        wait_js(driver, "document.readyState === 'complete'", timeout, tick=0.4)
        # The <pre> body mounts a beat after readyState; an empty file never gets there and pays `settle`.
        wait_js(driver, "!!document.body && document.body.innerText.length > 0", settle, tick=0.2)
        text = driver.find_element("tag name", "body").text
        ctype = driver.execute_script("return document.contentType || ''")
        return text, ctype
    finally:
        try:
            if switch_to(driver, orig):
                if temp != orig and switch_to(driver, temp):
                    try:
                        driver.close()
                    except Exception:
                        pass  # already gone; switch back below
                switch_to(driver, orig)
            else:
                print("READ_TAB: the tab we came from is gone; staying on the fetched page")
        except Exception:
            pass  # the session itself is gone; nothing left to switch to


def github_raw_url(slug, path, ref='HEAD'):
    """https://github.com/<slug>/raw/<ref>/<path>; the redirecting form is the one that works."""
    return "https://github.com/" + slug.strip("/") + "/raw/" + ref + "/" + path.lstrip("/")


def github_read_wiki(driver, slug, page="Home", timeout=30):
    """Load a repo wiki page by name and return its body text; page="Home" is the wiki landing page.

    Returns '' when the page is missing.
    """
    # GitHub renders wiki content under #wiki-body, with repository chrome around it; reading that
    # container avoids the navigation and sidebar text. Page names use quotes, spaces or slashes; they are
    # percent-encoded as one path segment.
    slug = slug.strip("/")
    url = "https://github.com/%s/wiki" % slug
    if page:
        url += "/" + quote(str(page).lstrip("/"), safe="")
    goto(driver, url)
    if not wait_js(driver, "document.readyState === 'complete' && !!document.querySelector('#wiki-body')", timeout):
        print("WIKI: no #wiki-body at %s" % driver.current_url)
        return ''
    text = driver.execute_script("return document.querySelector('#wiki-body').innerText") or ''
    print("WIKI: %s/%s (%d chars)" % (slug, page, len(text)))
    return text


def _github_fetch(driver, slug, path, ref):
    text, ctype = github_read_in_tab(driver, github_raw_url(slug, path, ref))
    if ctype and not ctype.startswith('text/plain'):
        print("NO_FILE:", slug.strip('/') + "/" + path + " @" + ref, "->", ctype, "not text/plain (wrong path or ref?)")
        return '', ctype
    return text, ctype


def github_save_file(driver, slug, path, ref='HEAD', out_path=None):
    """Download one file's text to out_path (default: the system temp dir); return the text."""
    text, ctype = _github_fetch(driver, slug, path, ref)
    if not text:
        print("SAVE_FAILED: nothing to write")
        return ''
    out_path = save_text(text, out_path, os.path.basename(path.rstrip('/')) or 'github_file', note=ctype or '?')
    return text


def github_read_file(driver, slug, path, ref='HEAD', preview=0):
    """Return a file's text and print its exact length; preview > 0 prints that many chars."""
    text, ctype = _github_fetch(driver, slug, path, ref)
    print("FILE:", slug.strip('/') + "/" + path + " @" + ref, "->", len(text), "chars", "(" + (ctype or '?') + ")")
    if preview:
        print(text[:preview])
    return text


_GITHUB_KINDS = ('repositories', 'code', 'issues', 'pullrequests', 'users', 'discussions')

# A zero-result search renders no results-list at all; its embedded route data carries result_count 0,
# and the page says "Your search did not match any ...". Waiting only on results-list burns the timeout.
_GITHUB_SEARCH_STATE_JS = """
(() => {
  if (document.querySelector('[data-testid="results-list"]')) return 'results';
  const el = document.querySelector('script[data-target="react-app.embeddedData"]');
  if (el) {
    try {
      const route = JSON.parse(el.textContent).payload.blackbirdSearchRoute;
      if (route && route.result_count === 0 && !(route.errors || []).length) return 'noresults';
    } catch (e) {}
  }
  if (/Your search did not match any/.test(document.body.innerText || '')) return 'noresults';
  return null;
})()
"""

_GITHUB_ROWS_JS = """
// The result list's children include an "InfoBar" banner above the rows, and it carries a link or two of
// its own. Filter it out by class name (a string here, an SVGAnimatedString on some icons), or the first
// row of every search reads as the result count instead of a hit.
const list = document.querySelector('[data-testid="results-list"]');
if (!list) return [];
const rows = [...list.children].filter(el => !/InfoBar/i.test(typeof el.className === 'string' ? el.className : ''));
return rows.map(r => {
  const a = r.querySelector('a[data-testid="link-to-search-result"]');
  return {text: r.innerText.trim(),
          href: a ? a.getAttribute('href') : '',
          hrefs: [...r.querySelectorAll('a[href]')].map(x => x.getAttribute('href')),
          anchors: [...r.querySelectorAll('a[href]')].map(x => ({href: x.getAttribute('href'), text: x.innerText.trim()}))};
});
"""


def github_goto_search(driver, query, kind='repositories', timeout=45, page=1):
    """Load a search results page (page 1-based) and wait for results or the no-results state; return the url."""
    if kind not in _GITHUB_KINDS:
        raise ValueError("kind must be one of " + ", ".join(_GITHUB_KINDS))
    if page < 1:
        raise ValueError("page must be at least 1")
    url = "https://github.com/search?q=" + quote(query) + "&type=" + kind
    if page > 1:
        url += "&p=%d" % page
    goto(driver, url)
    state, _ = wait_value(lambda: driver.execute_script("return (%s)" % _GITHUB_SEARCH_STATE_JS),
                          timeout=timeout,
                          tick=0.5)
    print("SEARCH:", kind, "| page=%d" % page, "|", state or "unsettled", "|", (driver.title or '')[:70])
    return url


def _github_abs_url(href):
    if not href:
        return ''
    return href if href.startswith('http') else "https://github.com" + href


def _github_search_rows(driver, kind):
    rows = driver.execute_script(_GITHUB_ROWS_JS)
    out, seen = [], set()
    for r in rows or []:
        text, href = r['text'], r['href']
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        if not lines:
            continue
        if kind == 'code':
            m = re.match(r"([\w.-]+/[\w.-]+)\s*·\s*(.+)$", lines[0])
            repo, path = (m.group(1), m.group(2)) if m else ('', lines[0])
            url = _github_abs_url(href)
            title, extra = repo + "/" + path, " ".join(lines[1:])[:300]
        elif kind in ('issues', 'pullrequests'):
            hit = next((a for a in r['anchors'] if re.search(r"/(issues|pull)/\d+", a['href'] or '')), None)
            url = _github_abs_url(hit['href']) if hit else ''
            # an issue row's first line is the repo name; the title is the anchor's own text
            title = (hit['text'] if hit and hit['text'] else (lines[1] if len(lines) > 1 else lines[0]))
            extra = " ".join(lines[1:])[:200]
            if extra.startswith(title):
                extra = extra[len(title):].strip()
        else:
            name = lines[0]
            if not re.match(r"^[\w.-]+/[\w.-]+$", name):
                name = next((h.strip('/') for h in r['hrefs'] if re.match(r"^/[\w.-]+/[\w.-]+$", h or '')), lines[0])
            url = _github_abs_url("/" + name.strip('/'))
            title, extra = name, " ".join(lines[1:])[:200]
        if not url or url in seen:
            continue
        seen.add(url)
        out.append({'title': title, 'url': url, 'extra': extra})
    return out


def github_search(driver, query, kind='repositories', limit=10, timeout=45, pages=1):
    """Print and return [{title, url, extra}] for a GitHub search; kind see _GITHUB_KINDS.

    Every result kind is rows under [data-testid="results-list"]; code hits carry a link-to-search-result
    anchor. pages 1..pages are walked and deduped by url, stopping on an empty or repeated page.
    """
    # The list's first child can be a banner; filter rows by name. Code search needs the signed-in account;
    # q rides in one percent-encoded string, free text and qualifiers together: "webdriver.Firefox
    # language:Python". Other rows hold ordinary links. Paging is &p=N on the same search page.
    if pages < 1:
        raise ValueError("pages must be at least 1")
    out, seen = [], set()
    for page in range(1, pages + 1):
        github_goto_search(driver, query, kind, timeout=timeout, page=page)
        more = _github_search_rows(driver, kind)
        if not more:
            break
        new = [r for r in more if r['url'] not in seen]
        for r in new:
            seen.add(r['url'])
            out.append(r)
        if not new:
            print("PAGE: search page %d repeated earlier results; stopping" % page)
            break
    for r in out[:limit]:
        print("-", r['title'], "|", r['extra'][:120] if r['extra'] else '', "|", r['url'])
    print("RESULTS", len(out))
    return out


_GITHUB_BACKDROP = "[class*=Dialog-Backdrop]"
_GITHUB_DESC = 'input[placeholder="Short description of this repository"], input[maxlength="350"]'

_GITHUB_STATE_JS = """
// Sections are named by their visible label, never by checkbox id; the ids are React-generated. The
// description reads off the sidebar, not the dialog, so a caller can report what was there before.
const out = {desc: null, sections: {}};
const d = document.querySelector('p[class*=SidebarAbout-module]');
out.desc = d ? d.innerText.trim() : null;
for (const c of document.querySelectorAll('[class*=Dialog] input[type=checkbox]')) {
  const l = c.closest('label') || document.querySelector('label[for="' + c.id + '"]');
  const name = l ? l.innerText.trim() : c.id;
  out.sections[name] = c.checked;
}
return out;
"""


def _github_open_dialog(driver, timeout=15):
    # The gear toggles; clicking it on an open dialog closes the dialog, so check the backdrop first.
    if driver.execute_script("return !!document.querySelector(%r)" % _GITHUB_BACKDROP):
        return
    gear = [
        b for b in driver.find_elements(By.CSS_SELECTOR, "button")
        if (b.get_attribute("aria-label") or "") == "Edit repository metadata" and b.is_displayed()
    ]
    if not gear:
        raise RuntimeError("no About gear; logged out?")
    driver.execute_script("arguments[0].scrollIntoView({block:'center'})", gear[0])
    time.sleep(0.5)
    gear[0].click()
    if not wait_js(driver, "!!document.querySelector(%r)" % _GITHUB_BACKDROP, timeout):
        raise RuntimeError("about dialog did not open")


def _github_set_desc(driver, text):
    # React accepts the value silently and posts the old one otherwise.
    got = driver.execute_script(
        """
    const box = document.querySelector(arguments[1]);
    if (!box) return null;
    // React keeps its own copy of the value; assigning box.value leaves that copy stale and Save posts
    // the old text. The prototype setter plus input/change events is what React listens to.
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    box.focus();
    set.call(box, arguments[0]);
    for (const t of ["input", "change"]) box.dispatchEvent(new Event(t, {bubbles: true}));
    return box.value;
    """, text, _GITHUB_DESC)
    if got != text:
        raise RuntimeError("description field did not take the text: %r" % (got))


def _github_set_sections(driver, wanted):
    for name, want in wanted.items():
        state = driver.execute_script(
            """
        const l = [...document.querySelectorAll('[class*=Dialog] label')]
                    .find(e => e.innerText.trim() === arguments[0]);
        if (!l) return null;
        const c = l.querySelector('input[type=checkbox]') || document.getElementById(l.htmlFor);
        if (c.checked === arguments[1]) return c.checked;
        l.click();
        return c.checked;
        """, name, bool(want))
        if state is None:
            raise RuntimeError("no checkbox labelled %r" % (name))
        if state != bool(want):
            raise RuntimeError("checkbox %r did not flip, still %r" % (name, state))


def github_edit_about(driver, new_desc=None, sections=None, timeout=20):
    """Rewrite the About description and/or home-page sections; return (before, after).

    Save closes the dialog only on a server ack; the backdrop vanishing is the confirmation.
    """
    # The gear toggles; check for the dialog before clicking the gear. The description is an input with a
    # random React id; identify it by its placeholder and set it through the native value setter plus an
    # input event. Checkboxes flip through their label.
    _github_open_dialog(driver)
    before = driver.execute_script(_GITHUB_STATE_JS)
    if new_desc is not None:
        _github_set_desc(driver, new_desc)
    if sections:
        _github_set_sections(driver, sections)
    time.sleep(0.5)
    save = [
        b for b in driver.find_elements(By.CSS_SELECTOR, "button")
        if b.is_displayed() and b.text.strip() == "Save changes"
    ]
    if not save:
        raise RuntimeError("Save changes button not found")
    save[-1].click()
    if not wait_js(driver, "!document.querySelector(%r)" % _GITHUB_BACKDROP, timeout):
        raise RuntimeError("dialog stayed open after Save; check the console for a failed request")
    if new_desc is not None:
        # The backdrop goes on the server ack; the sidebar About repaints a beat later. Wait for the saved
        # text instead of a second and hope.
        wait_js(driver,
                "((document.querySelector('p[class*=SidebarAbout-module]') || {}).innerText || '')"
                ".trim() === %s" % json.dumps(new_desc.strip()),
                timeout=10)
    after = driver.execute_script(_GITHUB_STATE_JS)
    print("ABOUT:", repr(before), "->", repr(after))
    return before, after


def github_rename_repo(driver, slug, new_name, dry_run=True, timeout=45):
    """Rename slug through Settings -> General; return True once the repo URL shows new_name.

    Checks that new_name is available and stops before submitting while dry_run is True.
    """
    # The Repository name field sits inside GitHub's <auto-check> element, which rechecks the name
    # asynchronously. Selenium's clear/send_keys plus a click submitted before it settled and GitHub answered
    # "Repository name was not changed"; the native prototype setter plus input/change events starts the
    # check, and requestSubmit submits after it succeeds. Wait on the URL change, not the flash message: a
    # stale "was not changed" flash from an earlier attempt can satisfy a text wait on the old page.
    slug = slug.strip("/")
    owner, _, old_name = slug.partition("/")
    if not owner or not old_name:
        raise ValueError("slug must be owner/repo")
    new_name = new_name.strip("/")
    if not new_name or "/" in new_name:
        raise ValueError("new_name must be one repository name")
    if new_name == old_name:
        print("GITHUB_RENAME: already named", new_name)
        return True
    target = "/%s/%s" % (owner, new_name)
    goto(driver, "https://github.com/%s/settings" % slug)
    if not wait_js(driver, "!!document.querySelector('#rename-field')", timeout=timeout):
        raise RuntimeError("github_rename_repo: rename field did not load at " + driver.current_url)
    got = driver.execute_script(
        """
    const inp = document.querySelector('#rename-field');
    if (!inp) return null;
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
    inp.focus();
    set.call(inp, arguments[0]);
    for (const t of ['input', 'change']) inp.dispatchEvent(new Event(t, {bubbles: true}));
    return inp.value;
    """, new_name)
    if got != new_name:
        raise RuntimeError("github_rename_repo: name field did not take %r" % (new_name, ))
    available_js = ("(() => {"
                    "  const inp = document.querySelector('#rename-field');"
                    "  const ac = inp && inp.closest('auto-check');"
                    "  return !!inp && inp.classList.contains('is-autocheck-successful') && !!ac &&"
                    "    ac.innerText.includes(%s);"
                    "})()" % json.dumps(new_name + " is available."))
    if not wait_js(driver, available_js, timeout=timeout):
        raise RuntimeError("github_rename_repo: name %r was not accepted as available" % new_name)
    if dry_run:
        print("GITHUB_RENAME: dry_run - %s -> %s available, nothing renamed" % (slug, new_name))
        return False
    driver.execute_script("document.querySelector(\"form[action*='/settings/rename']\").requestSubmit()")
    path, settled = wait_value(lambda: driver.execute_script("return location.pathname"),
                               accept=lambda p: p.rstrip("/") == target,
                               timeout=timeout,
                               tick=0.5)
    if not settled:
        raise RuntimeError("github_rename_repo: URL did not move to %s (at %s)" % (target, driver.current_url))
    if not wait_js(driver,
                   "document.querySelector('[data-testid=\"repo-name-link\"]') &&"
                   " document.querySelector('[data-testid=\"repo-name-link\"]').innerText.trim() === %s" %
                   json.dumps(new_name),
                   timeout=timeout):
        raise RuntimeError("github_rename_repo: new repo page did not show %r at %s" % (new_name, driver.current_url))
    print("GITHUB_RENAME:", slug, "->", new_name)
    return True


def _github_delete_click_proceed(driver, timeout=20):
    button, _ = wait_value(lambda: next(
        (b for b in driver.find_elements(By.CSS_SELECTOR, "dialog[open] .js-repo-delete-proceed-button")
         if b.is_enabled()), None),
                           timeout=timeout,
                           tick=0.2)
    if button is None:
        raise RuntimeError("github_delete_repo: no enabled proceed button in the open dialog")
    driver.execute_script("arguments[0].click()", button)


def github_delete_repo(driver, slug, dry_run=True, timeout=180):
    """Delete slug through Settings -> Danger Zone; return True when api.github.com confirms 404.

    Walks all three dialogs (open, effects warning, type the full slug) and stops before the final click
    while dry_run is True.
    """
    # GitHub reuses one proceed class across the dialogs, so requery the open dialog after each click. If
    # deletion asks for sudo, click the visible "Use GitHub Mobile" button: an identical hidden button is
    # also present and a plain click raises ElementNotInteractableException. Wait for the phone approval
    # and an API 404 rather than trusting the redirect flash.
    slug = slug.strip("/")
    goto(driver, "https://github.com/%s/settings" % slug)
    if not wait_js(driver, "!!document.querySelector('#dialog-show-repo-delete-menu-dialog')", timeout=timeout):
        raise RuntimeError("github_delete_repo: delete button did not load at " + driver.current_url)
    driver.execute_script("arguments[0].click()", driver.find_element(By.ID, "dialog-show-repo-delete-menu-dialog"))
    if not wait_js(driver, "!!document.querySelector('dialog[open]')", timeout=timeout):
        raise RuntimeError("github_delete_repo: first confirmation dialog did not open")
    _github_delete_click_proceed(driver, timeout)
    if not wait_js(driver, "(() => { const d = document.querySelector('dialog[open]');"
                   " return !!d && d.innerText.includes('I have read and understand these effects'); })()",
                   timeout=timeout):
        raise RuntimeError("github_delete_repo: effects warning did not appear")
    _github_delete_click_proceed(driver, timeout)
    if not wait_js(
            driver, "!!document.querySelector('dialog[open] .js-repo-delete-proceed-confirmation')", timeout=timeout):
        raise RuntimeError("github_delete_repo: slug confirmation field did not appear")
    field = driver.find_element(By.CSS_SELECTOR, "dialog[open] .js-repo-delete-proceed-confirmation")
    field.clear()
    field.send_keys(slug)
    if field.get_attribute("value") != slug:
        raise RuntimeError("github_delete_repo: confirmation field did not take %r" % slug)
    if not wait_js(
            driver, "!document.querySelector('dialog[open] .js-repo-delete-proceed-button').disabled", timeout=timeout):
        raise RuntimeError("github_delete_repo: confirm field did not enable Delete for " + slug)
    if dry_run:
        print("GITHUB_DELETE: dry_run - %s confirmation filled, nothing deleted" % slug)
        return False
    _github_delete_click_proceed(driver, timeout)
    wait_js(driver, "location.pathname.endsWith('/settings/delete')"
            " || /Confirm access/i.test(document.body ? document.body.innerText : '')"
            " || location.pathname.indexOf('/settings') === -1",
            timeout=min(timeout, 30),
            tick=0.3)
    for button in driver.find_elements(By.XPATH, "//button[normalize-space(.)='Use GitHub Mobile']"):
        if button.is_displayed():
            driver.execute_script("arguments[0].click()", button)
            print("GITHUB_DELETE: approve the verification request in GitHub Mobile")
            break
    status, confirmed = wait_value(lambda: fetch_status(driver, github_api_url(_github_repo_path(slug)), timeout=30),
                                   accept=lambda code: code == 404,
                                   timeout=timeout,
                                   tick=1.0)
    print("GITHUB_DELETE:", slug, "->", "deleted" if confirmed else "not confirmed (status %s)" % (status, ))
    return confirmed
