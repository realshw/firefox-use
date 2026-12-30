"""Search Baidu and read the organic results."""

import time
from urllib.parse import quote_plus

exec(open("snippets/common/navigate.py").read())

BAIDU_BASE = "https://www.baidu.com/s?ie=utf-8&wd="

_BAIDU_STATE_JS = """
(() => {
  const n = [...document.querySelectorAll('div.result, div.result-op')]
    .filter(e => {
      const a = e.querySelector('h3 a');
      return a && (a.innerText || '').trim();
    }).length;
  if (n) return 'results:' + n;
  if (/bioc-static|wappass|captcha/i.test(location.href) || /安全验证|验证码/.test(document.title || ''))
    return 'blocked';
  if (document.querySelector('.nors, .no-result')) return 'noresults';
  if (/未找到|没有找到/.test((document.body && document.body.innerText || '').slice(0, 2000)))
    return 'noresults';
  return null;
})()
"""

BAIDU_EXTRACT_JS = r"""
const clean = s => (s || '').replace(/\s+/g, ' ').trim();
const out = [];
document.querySelectorAll('#content_left div.result, #content_left div.result-op').forEach(e => {
  const a = e.querySelector('h3 a');
  if (!a) return;
  const title = clean(a.innerText);
  if (!title) return;
  const dateEl = e.querySelector('[class*=prefix-time]');
  const date = clean(dateEl && dateEl.innerText);
  const sumEl = e.querySelector('[class*=summary-text], [data-module=abstract], [class*=c-abstract]');
  let snippet = clean(sumEl && sumEl.innerText);
  if (date && snippet.startsWith(date)) snippet = snippet.slice(date.length).trim();
  const srcEl = e.querySelector('[class*=source-text], [class*=site-name], .c-source');
  out.push({title: title, snippet: snippet, date: date, source: clean(srcEl && srcEl.innerText),
            url: e.getAttribute('mu') || a.href});
});
return out;
"""


def baidu_goto_search(driver, query, timeout=20):
    """Load one Baidu results page and return its settled state ('results:N', 'noresults', 'blocked', or None).

    'blocked' lets the caller stop instead of treating a captcha body as zero results.
    """
    # Baidu may answer a burst of queries with a captcha on a separate bioc-static.cdn.bcebos.com page.
    goto(driver, BAIDU_BASE + quote_plus(query), timeout=timeout)
    state, _ = wait_value(lambda: driver.execute_script("return (%s)" % _BAIDU_STATE_JS),
                          timeout=timeout,
                          tick=0.5,
                          stable_ticks=2)
    print("SEARCH:", driver.title, "|", state or "unsettled")
    return state


def baidu_read_results(driver):
    """The organic cards on the current Baidu SERP as [{title, snippet, date, source, url}].

    The container's mu attribute is the resolved target; the h3 anchor is a www.baidu.com/link redirect.
    """
    # The date span sits inside the abstract element, so the JS cuts it off the snippet's front.
    rows = driver.execute_script(BAIDU_EXTRACT_JS) or []
    return [r for r in rows if r["title"] and (r["url"] or "").startswith("http")]


def baidu_search(driver, query, tries=3):
    """Run query on Baidu and return [{title, snippet, date, source, url}], retrying incomplete pages.

    A captcha page returns [] with BLOCKED and is not retried; a no-results page returns [] immediately.
    """
    rows = []
    for attempt in range(tries):
        state = baidu_goto_search(driver, query)
        rows = baidu_read_results(driver)
        if rows:
            return rows
        if state == "blocked":
            print("BLOCKED: Baidu served a captcha (url=%s)" % driver.current_url)
            return []
        if state == "noresults":
            print("NO RESULTS: the page reports no matches (url=%s)" % driver.current_url)
            return []
        print("NO RESULTS attempt %d (url=%s)" % (attempt + 1, driver.current_url))
        time.sleep(3)
    return rows


def baidu_print_results(rows, n=10):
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
