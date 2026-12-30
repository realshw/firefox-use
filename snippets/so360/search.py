"""Search 360 Search and read the organic results."""

import time
from urllib.parse import quote_plus

exec(open("snippets/common/navigate.py").read())

SO360_BASE = "https://www.so.com/s?q="

_SO360_STATE_JS = """
(() => {
  const n = [...document.querySelectorAll('li.res-list')].filter(e => {
    const a = e.querySelector('h3 a');
    return a && (a.innerText || '').trim();
  }).length;
  if (n) return 'results:' + n;
  if (/captcha|antispider/i.test(location.href) || /验证码/.test(document.title || '')) return 'blocked';
  if (/未找到相关搜索结果|没有找到/.test((document.body && document.body.innerText || '').slice(0, 2000)))
    return 'noresults';
  return null;
})()
"""

SO360_EXTRACT_JS = r"""
const clean = s => (s || '').replace(/\s+/g, ' ').trim();
const out = [];
document.querySelectorAll('li.res-list').forEach(e => {
  const a = e.querySelector('h3 a');
  if (!a) return;
  const title = clean(a.innerText);
  if (!title) return;
  const desc = e.querySelector('.res-desc');
  const timeEl = desc && desc.querySelector('.gray');
  const date = clean(timeEl && timeEl.innerText).replace(/\s*[-–—]\s*$/, '');
  const sumEl = desc && (desc.querySelector('[data-result-summary]') || desc);
  let snippet = clean(sumEl && sumEl.innerText);
  if (date && snippet.startsWith(date)) snippet = snippet.slice(date.length).replace(/^\s*[-–—]\s*/, '').trim();
  const cite = e.querySelector('.g-linkinfo cite a, .g-linkinfo-a');
  out.push({title: title, snippet: snippet, date: date, source: clean(cite && cite.innerText),
            url: a.getAttribute('data-mdurl') || a.href});
});
return out;
"""


def so360_goto_search(driver, query, timeout=20):
    """Load one 360 Search results page and return its settled state ('results:N', 'noresults', 'blocked', or None)."""
    goto(driver, SO360_BASE + quote_plus(query), timeout=timeout)
    state, _ = wait_value(lambda: driver.execute_script("return (%s)" % _SO360_STATE_JS),
                          timeout=timeout,
                          tick=0.5,
                          stable_ticks=2)
    print("SEARCH:", driver.title, "|", state or "unsettled")
    return state


def so360_read_results(driver):
    """The organic cards on the current 360 Search SERP as [{title, snippet, date, source, url}].

    The title anchor's data-mdurl holds the publisher target; href is a www.so.com/link redirect. A leading
    date in the snippet is trimmed only when it matches.
    """
    # The date span ends with a separator that the JS strips.
    rows = driver.execute_script(SO360_EXTRACT_JS) or []
    return [r for r in rows if r["title"] and (r["url"] or "").startswith("http")]


def so360_search(driver, query, tries=3):
    """Run query on 360 Search and return [{title, snippet, date, source, url}], retrying incomplete pages.

    A captcha page returns [] with BLOCKED and is not retried; a no-results page returns [] immediately.
    """
    rows = []
    for attempt in range(tries):
        state = so360_goto_search(driver, query)
        rows = so360_read_results(driver)
        if rows:
            return rows
        if state == "blocked":
            print("BLOCKED: 360 Search served a captcha (url=%s)" % driver.current_url)
            return []
        if state == "noresults":
            print("NO RESULTS: the page reports no matches (url=%s)" % driver.current_url)
            return []
        print("NO RESULTS attempt %d (url=%s)" % (attempt + 1, driver.current_url))
        time.sleep(3)
    return rows


def so360_print_results(rows, n=10):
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
