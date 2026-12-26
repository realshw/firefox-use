"""Search Toutiao and read the organic results."""

import time
from urllib.parse import parse_qs, quote_plus, urlsplit

exec(open("snippets/common/navigate.py").read())

TOUTIAO_BASE = "https://so.toutiao.com/search?keyword="

_TOUTIAO_STATE_JS = """
(() => {
  const n = document.querySelectorAll('div.result-content').length;
  if (n) return 'results:' + n;
  if (/captcha|verify/i.test(location.href) || /验证/.test(document.title || '')) return 'blocked';
  if (/未找到|没有找到/.test((document.body && document.body.innerText || '').slice(0, 2000)))
    return 'noresults';
  return null;
})()
"""

TOUTIAO_EXTRACT_JS = r"""
const clean = s => (s || '').replace(/\s+/g, ' ').trim();
const out = [];
document.querySelectorAll('div.result-content').forEach(e => {
  const a = e.querySelector('a[href]');
  if (!a) return;
  const titleEl = e.querySelector('.line-clamp-2, .l-card-title');
  const bodyEl = e.querySelector('.line-clamp-3, .l-paragraph, .l-container');
  const srcEl = e.querySelector('.l-source');
  const title = clean((titleEl || a).innerText);
  if (!title) return;
  out.push({title: title, snippet: clean(bodyEl && bodyEl.innerText), date: '',
            source: clean(srcEl && srcEl.innerText), url: a.href});
});
return out;
"""


def toutiao_goto_search(driver, query, timeout=20):
    """Load one Toutiao results page and return its settled state ('results:N', 'noresults', 'blocked', or None)."""
    goto(driver, TOUTIAO_BASE + quote_plus(query), timeout=timeout)
    state, _ = wait_value(lambda: driver.execute_script("return (%s)" % _TOUTIAO_STATE_JS),
                          timeout=timeout,
                          tick=0.5,
                          stable_ticks=2)
    print("SEARCH:", driver.title, "|", state or "unsettled")
    return state


def _toutiao_unwrap(url):
    # Result links travel through /search/jump?url= and article.zlink?h5_url= wrappers; follow only those
    # nested http targets and leave ordinary urls alone.
    for _ in range(5):
        qs = parse_qs(urlsplit(url).query)
        nested = (qs.get("url") or qs.get("h5_url") or [""])[0]
        if not nested.startswith("http") or nested == url:
            break
        url = nested
    return url


def toutiao_read_results(driver):
    """The organic cards on the current Toutiao SERP as [{title, snippet, date, source, url}].

    Unwraps /search/jump and article.zlink redirect wrappers.
    """
    # Hrefs start as so.toutiao.com/search/jump or article.zlink wrappers carrying the publisher target in
    # url/h5_url query parameters; nested http targets are unwrapped, while non-http links such as
    # Toutiao's own search links are kept as-is. The source line may fold the publish date into the same
    # text. Titles and snippets sit in line-clamp nodes shared by video and web cards, so the extractor
    # reads those before falling back to the wrapping anchor.
    rows = driver.execute_script(TOUTIAO_EXTRACT_JS) or []
    for r in rows:
        if (r["url"] or "").startswith("http"):
            r["url"] = _toutiao_unwrap(r["url"])
    return [r for r in rows if r["title"] and (r["url"] or "").startswith("http")]


def toutiao_search(driver, query, tries=3):
    """Run query on Toutiao and return [{title, snippet, date, source, url}], retrying incomplete pages.

    A captcha page returns [] with BLOCKED and is not retried; a no-results page returns [] immediately.
    """
    rows = []
    for attempt in range(tries):
        state = toutiao_goto_search(driver, query)
        rows = toutiao_read_results(driver)
        if rows:
            return rows
        if state == "blocked":
            print("BLOCKED: Toutiao served a captcha (url=%s)" % driver.current_url)
            return []
        if state == "noresults":
            print("NO RESULTS: the page reports no matches (url=%s)" % driver.current_url)
            return []
        print("NO RESULTS attempt %d (url=%s)" % (attempt + 1, driver.current_url))
        time.sleep(3)
    return rows


def toutiao_print_results(rows, n=10):
    """Print title, date, source, snippet and url for the first n rows."""
    for i, r in enumerate(rows[:n], 1):
        print("%d. %s" % (i, r["title"]))
        meta = " / ".join(x for x in (r["date"], r["source"]) if x)
        if meta:
            print("   [%s]" % meta)
        if r["snippet"]:
            print("   %s" % r["snippet"])
        if r["url"]:
            print("   -> %s" % r["url"])
    print("SHOWN: %d of %d" % (min(n, len(rows)), len(rows)))
