"""Search DuckDuckGo, read the organic results, and page with the More Results button."""

import time
from urllib.parse import quote_plus

exec(open("snippets/common/navigate.py").read())

DUCKDUCKGO_BASE = "https://duckduckgo.com/?q="

_DUCKDUCKGO_COUNT_JS = "document.querySelectorAll('article[data-testid=result]').length"
# A results SERP and a no-results SERP must both end the wait; a zero count alone is falsy and would burn
# the whole timeout before every retry.
_DUCKDUCKGO_STATE_JS = """
(() => {
  const n = document.querySelectorAll('article[data-testid=result]').length;
  if (n) return 'results:' + n;
  if (document.querySelector('[data-testid=mainline] h2')) return 'noresults';
  return null;
})()
"""

DUCKDUCKGO_EXTRACT_JS = r"""
const clean = s => (s || '').replace(/\s+/g, ' ').trim();
const DATE = /^(Today|Yesterday|\d+\s+(?:min|hour|day|week|month|year)s?\s+ago|[A-Z][a-z]{2} \d{1,2}, \d{4})$/;
const out = [];
document.querySelectorAll('article[data-testid=result]').forEach(a => {
  const title = a.querySelector('a[data-testid=result-title-a]');
  const body = a.querySelector('[data-result=snippet]');
  const site = a.querySelector('[data-testid=result-extras-url-link]');
  let snippet = clean(body && body.innerText);
  let time = '';
  if (body) {
    // The date has no class of its own; it is the leaf span whose text parses as one. It also leads the
    // snippet text, so it is cut off the front or every result would start with its own date.
    const d = [...body.querySelectorAll('span')].find(e => !e.children.length && DATE.test(clean(e.textContent)));
    if (d) {
      time = clean(d.textContent);
      if (snippet.startsWith(time)) snippet = snippet.slice(time.length).trim();
    }
  }
  out.push({title: clean(title && title.innerText), snippet: snippet, time: time,
            site: clean(site && site.innerText), url: title ? title.href : null});
});
return out;
"""


def duckduckgo_goto_search(driver, query):
    """Navigate the DDG tab to the results page and return its settled state ('results:N', 'noresults', or None)."""
    goto(driver, DUCKDUCKGO_BASE + quote_plus(query) + "&ia=web")
    # Cards mount in batches; trust the count only once it has stopped growing. A no-results page has no
    # cards but an h2 in mainline, so it settles immediately. Bot-check pages settle nowhere; the caller
    # retries them.
    state, _ = wait_value(lambda: driver.execute_script("return (%s)" % _DUCKDUCKGO_STATE_JS),
                          timeout=10,
                          tick=0.4,
                          stable_ticks=2)
    print("SEARCH:", driver.title, "|", state or "unsettled")
    return state


def _duckduckgo_filter_organic(rows):
    return [r for r in rows if r["title"] and (r["url"] or "").startswith("http") and "duckduckgo.com" not in r["url"]]


def _duckduckgo_grow_results(driver):
    before = len(driver.find_elements("css selector", "article[data-testid=result]"))
    if not driver.execute_script(
            "const b = [...document.querySelectorAll('button')].find(b => /more results/i.test(b.innerText));"
            "if (!b) return false;"
            "b.scrollIntoView(); b.click();"
            "return true;"):
        return False
    return wait_js(driver, "%s > %d" % (_DUCKDUCKGO_COUNT_JS, before), 10, tick=0.4)


def duckduckgo_search(driver, query, rounds=1, tries=3):
    """Run query and return [{title, snippet, time, site, url}], retrying on bot-check pages.

    paging clicks "More Results" rounds-1 times; searching navigates this session's own tab.
    """
    # Class names are hashed per deploy; the read leans on the data-testid hooks. ?s= is ignored and
    # scrolling loads nothing; paging is the "More Results" button, and rounds=N is how many times it gets
    # clicked. Captcha pages swap the cards for a bot check and have no articles at all; the retries cover
    # them. Searching navigates this session's own tab; the page the user is reading keeps its url.
    rows = []
    for attempt in range(tries):
        state = duckduckgo_goto_search(driver, query)
        rows = _duckduckgo_filter_organic(driver.execute_script(DUCKDUCKGO_EXTRACT_JS) or [])
        if rows:
            for _ in range(max(rounds - 1, 0)):
                if not _duckduckgo_grow_results(driver):
                    break
            rows = _duckduckgo_filter_organic(driver.execute_script(DUCKDUCKGO_EXTRACT_JS) or [])
            return rows
        if state == "noresults":
            print("NO RESULTS: the page reports no matches (url=%s)" % driver.current_url)
            return []
        print("NO RESULTS attempt %d (url=%s)" % (attempt + 1, driver.current_url))
        time.sleep(3)
    return rows


def duckduckgo_print_results(rows, n=10):
    """Print title, date, site, snippet and url for the first n rows."""
    for i, r in enumerate(rows[:n], 1):
        print("%d. %s" % (i, r["title"]))
        meta = " / ".join(x for x in (r["time"], r["site"]) if x)
        if meta:
            print("   [%s]" % meta)
        if r["snippet"]:
            print("   %s" % r["snippet"])
        if r["url"]:
            print("   -> %s" % r["url"])
    print("SHOWN: %d of %d" % (min(n, len(rows)), len(rows)))
