"""Read GitHub issue and PR threads; list issues and edit, comment on or close one."""

import re

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/type_verified.py").read())

_GITHUB_BODY_SEL = 'textarea[placeholder^="Type your description"]'
_GITHUB_COMMENT_SEL = 'textarea[placeholder*="Markdown"]'
_GITHUB_SAVE_BODY_JS = """
const b = [...document.querySelectorAll('button')]
  .filter(x => (x.innerText || '').trim() === 'Save' && (x.offsetParent || x.getClientRects().length));
if (b.length) b[b.length - 1].click();
return b.length;
"""
_GITHUB_SUBMIT_COMMENT_JS = """
const b = [...document.querySelectorAll('button')]
  .filter(x => (x.innerText || '').trim() === 'Comment' && !x.disabled
               && (x.offsetParent || x.getClientRects().length));
if (b.length) b[b.length - 1].click();
return b.length;
"""


def _github_wait_editor(driver, sel, timeout=60):
    el, _ = wait_value(lambda: next((e for e in driver.find_elements("css selector", sel) if e.is_displayed()), None),
                       timeout=timeout,
                       tick=0.2)
    if el is None:
        raise RuntimeError("editor never opened: %s" % sel)
    return el.get_attribute('value') or ''


def _github_build_issue_url(url_or_num, slug=None):
    if str(url_or_num).startswith('http'):
        return url_or_num
    m = _GITHUB_ISSUE_NUM.search(str(url_or_num))
    num = m.group(1) if m else str(url_or_num)
    if not slug:
        raise ValueError("an issue number needs slug='owner/repo'")
    return "https://github.com/" + slug.strip("/") + "/issues/" + num


_GITHUB_ISSUE_NUM = re.compile(r"/issues/(\d+)")

_GITHUB_THREAD_JS = """
const txt = s => { const e = document.querySelector(s); return e ? e.innerText.trim() : ''; };
const items = [];
document.querySelectorAll('[data-testid^="comment-viewer-outer-box"]').forEach(c => {
  const a = c.querySelector('a[data-testid="avatar-link"]') || c.querySelector('a[data-hovercard-type="user"]');
  const b = c.querySelector('.markdown-body');
  items.push({author: a ? a.innerText.trim() : '', text: b ? b.innerText.trim() : ''});
});
if (!items.length) {
  document.querySelectorAll('div.timeline-comment-group').forEach(c => {
    const a = c.querySelector('a.author');
    const b = c.querySelector('.comment-body');
    items.push({author: a ? a.innerText.trim() : '', text: b ? b.innerText.trim() : ''});
  });
}
// GitHub renders the PR description twice on classic PR pages, in two adjacent groups with the same
// author and text; keep the first copy so it is not reported again as a comment.
const unique = [];
for (const item of items) {
  const prev = unique[unique.length - 1];
  if (prev && prev.author === item.author && prev.text === item.text) continue;
  unique.push(item);
}
// The React body box also contains its own "Description / <author> / opened" header; read the
// .markdown-body inside it, since innerText of the box carries that header into the body text.
const box = document.querySelector('[data-testid="issue-body"]');
const md = box && box.querySelector('.markdown-body');
// PR pages have no issue-title testid; their h1 carries the title first, then a "- #123" line, as does
// a classic issue h1.
const h1 = document.querySelector('h1');
const rawTitle = txt('[data-testid="issue-title"]') || txt('h1[class*="PageHeader-Title"]')
  || (h1 ? h1.innerText : '');
const stateLabel = document.querySelector('span[class*="StateLabel"]');
return {title: rawTitle.split('\\n')[0].trim(),
        state: txt('[data-testid="header-state"]') || (stateLabel ? stateLabel.innerText.trim() : ''),
        body: md ? md.innerText.trim() : txt('[data-testid="issue-body"]'),
        items: unique};
"""


def github_read_thread(driver, timeout=30):
    """Wait for the open issue/PR page; return {title, state, body, items} (body may be '').

    Reads both the React comment viewer and the classic timeline; a page picks either one.
    """
    wait_js(
        driver, "!!(document.querySelector('[data-testid=\"issue-body\"]')"
        " || document.querySelector('div.timeline-comment-group')"
        " || document.querySelector('[data-testid=\"issue-title\"]'))", timeout)
    d = driver.execute_script(_GITHUB_THREAD_JS)
    if not d['body'] and d['items']:
        d['body'], d['comments'] = d['items'][0]['text'], d['items'][1:]
    else:
        d['comments'] = d['items']
    return d


def github_list_issues(driver, slug, state='open', limit=25, timeout=30):
    """Print and return [{num, title, url, time}] for one state of a repo's issues.

    Rows are React children; the state filter goes in ?q=, not ?state=.
    """
    # data-testid issue-listitem-title-link / issue-activity-timestamp.
    goto(driver, "https://github.com/" + slug.strip("/") + "/issues?q=is%3Aissue+is%3A" + state)
    wait_js(
        driver, "!!document.querySelector('[data-testid=\"issue-listitem-title-link\"]')"
        " || /No results matched your search|There aren.t any/.test(document.body.innerText || '')", timeout)
    rows = driver.execute_script("""
    const out = [];
    document.querySelectorAll('[data-testid="issue-listitem-title-link"]').forEach(a => {
      let href = a.getAttribute('href') || '';
      const m = href.match(/\\/issues\\/(\\d+)/);
      if (!m) return;
      if (!/^https?:/.test(href)) href = 'https://github.com' + href;
      out.push({num: m[1], title: a.innerText.trim(), url: href, time: ''});
    });
    return out;
    """)
    stamps = driver.execute_script(
        "return [...document.querySelectorAll('[data-testid=\"issue-activity-timestamp\"]')].map(e => e.innerText.trim())"
    )
    for i, r in enumerate(rows):
        r['time'] = stamps[i] if i < len(stamps) else ''
    for r in rows[:limit]:
        print("#" + r['num'], "|", r['title'][:70], "|", r['time'])
    print("ISSUES", state, len(rows))
    return rows


def github_read_issue(driver, url_or_num, slug=None, body_limit=6000, comment_limit=1500):
    """Load an issue (full url, or a number when slug is given); print and return it as a dict."""
    url = url_or_num
    if not str(url_or_num).startswith('http'):
        m = _GITHUB_ISSUE_NUM.search(str(url_or_num))
        num = m.group(1) if m else str(url_or_num)
        if not slug:
            raise ValueError("read_issue(driver, num) needs slug='owner/repo'")
        url = "https://github.com/" + slug.strip("/") + "/issues/" + num
    goto(driver, url)
    d = github_read_thread(driver)
    print("ISSUE:", d['title'][:90], "|", d['state'] or '-')
    print("BODY:", d['body'][:body_limit] or "(empty)")
    for c in d['comments']:
        print("---- @" + (c['author'] or '?') + ":", c['text'][:comment_limit].replace("\n", " "))
    print("COMMENTS", len(d['comments']), "|", url)
    d['url'] = url
    return d


def github_append_body(driver, url_or_num, text, slug=None, timeout=60):
    """Append text to an issue body (kebab -> Edit), verify the saved tail, and return the new body.

    Safe to re-run; appending twice leaves a visible duplicate, not a silent one.
    """
    # The body's first icon button is the kebab holding "Edit"; the editor is the same textarea the
    # new-issue form uses, and "Save" carries no testid (the comment box's own buttons sit there too). Only
    # the tail is typed: type_verified reads the editor, sees the old body as a prefix of the wanted text,
    # and sends the remainder after moving the caret to the end.
    url = _github_build_issue_url(url_or_num, slug)
    goto(driver, url)
    github_read_thread(driver, timeout)

    driver.find_elements("css selector", '[data-testid="issue-body"] button')[0].click()
    for item in driver.find_elements("css selector", '[role="menuitem"]'):
        if (item.text or '').strip() == 'Edit':
            item.click()
            break
    else:
        raise RuntimeError("no Edit menu item; the issue body is not editable")

    old = _github_wait_editor(driver, _GITHUB_BODY_SEL, timeout)
    want = old.rstrip() + "\n\n" + text.strip()
    if not type_verified(driver, want, selector=_GITHUB_BODY_SEL, paste_over=10**9):
        raise RuntimeError("appended body did not type back exactly")
    print("SAVE_BUTTONS:", driver.execute_script(_GITHUB_SAVE_BODY_JS))
    wait_js(driver, "!document.querySelector('%s')" % _GITHUB_BODY_SEL, timeout)

    d = github_read_thread(driver, timeout)
    saved = d['body'].rstrip().endswith(text.strip())
    print("BODY_APPENDED:", saved, "| chars:", len(d['body']))
    if not saved:
        raise RuntimeError("the saved body does not end with the appended text")
    return d['body']


def github_post_comment(driver, url_or_num, text, slug=None, timeout=60, dry_run=False):
    """Post text as a new comment on an issue, then reload and prove it is in the thread.

    dry_run=True only checks the box is there; nothing is typed or sent. Returns the comment dict when it
    lands.
    """
    # The page's Markdown textarea is the comment box; its submit is the last enabled "Comment" button.
    url = _github_build_issue_url(url_or_num, slug)
    goto(driver, url)
    github_read_thread(driver, timeout)

    if _github_wait_editor(driver, _GITHUB_COMMENT_SEL, timeout) is None:
        raise RuntimeError("no comment box: locked or read-only issue?")
    if dry_run:
        print("DRY_RUN: comment box found, nothing typed |", url)
        return {"url": url, "dry_run": True}

    if not type_verified(driver, text, selector=_GITHUB_COMMENT_SEL):
        raise RuntimeError("comment did not type back exactly")
    print("SUBMIT_BUTTONS:", driver.execute_script(_GITHUB_SUBMIT_COMMENT_JS))
    wait_js(
        driver, "!document.querySelector('%s') || !document.querySelector('%s').value" %
        (_GITHUB_COMMENT_SEL, _GITHUB_COMMENT_SEL), timeout)

    goto(driver, url)
    d = github_read_thread(driver, timeout)
    head = text.strip().splitlines()[0][:40]
    hit = [c for c in d['comments'] if head in (c['text'] or '')]
    print("COMMENT_POSTED:", bool(hit), "| comments:", len(d['comments']))
    if not hit:
        raise RuntimeError("the comment is not in the thread after submitting")
    return hit[-1]


def github_close_issue(driver, url_or_num, slug=None, timeout=30, dry_run=False):
    """Close an issue and prove the header reads Closed; return the reloaded thread.

    Closed issues return the thread untouched with ALREADY_CLOSED; dry_run=True reports the button without
    clicking it.
    """
    # The wait checks the state label, not the button; the button is gone once the issue is closed.
    url = _github_build_issue_url(url_or_num, slug)
    goto(driver, url)
    d = github_read_thread(driver, timeout)
    if 'Closed' in (d['state'] or ''):
        print("ALREADY_CLOSED:", d['title'][:90], "|", url)
        return d

    has_button = driver.execute_script("""
    return [...document.querySelectorAll('button')].some(x =>
      (x.innerText || '').trim() === 'Close issue' && !x.disabled
      && (x.offsetParent || x.getClientRects().length));
    """)
    if not has_button:
        raise RuntimeError("no Close issue button; is the issue locked?")
    if dry_run:
        print("DRY_RUN: close button found, nothing clicked |", url)
        return {"url": url, "dry_run": True}

    # The page re-renders under the element; click through JS to keep the click off the scroll path.
    driver.execute_script("""
    const b = [...document.querySelectorAll('button')]
      .find(x => (x.innerText || '').trim() === 'Close issue' && !x.disabled
                 && (x.offsetParent || x.getClientRects().length));
    b.click();
    """)
    if not wait_js(
            driver, "(() => {const s = document.querySelector('[data-testid=\"header-state\"]');"
            " return !!s && /Closed/.test(s.innerText);})()", timeout):
        raise RuntimeError("the header never read Closed after clicking Close issue")

    goto(driver, url)
    d = github_read_thread(driver, timeout)
    print("CLOSED:", d['title'][:90], "|", d['state'] or '-')
    return d
