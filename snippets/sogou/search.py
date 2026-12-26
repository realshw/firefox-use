"""Search Sogou and read the organic results."""

import time
from urllib.parse import quote_plus

exec(open("snippets/common/navigate.py").read())

SOGOU_BASE = "https://www.sogou.com/web?query="

_SOGOU_STATE_JS = """
(() => {
  const n = [...document.querySelectorAll('div.vrwrap')].filter(e => {
    const a = e.querySelector('h3 a');
    return a && (a.innerText || '').trim();
  }).length;
  if (n) return 'results:' + n;
  if (/antispider|captcha/i.test(location.href) || /验证码/.test(document.title || '')) return 'blocked';
  if (/没有找到相关结果|未找到相关结果/.test((document.body && document.body.innerText || '').slice(0, 2000)))
    return 'noresults';
  return null;
})()
"""

SOGOU_EXTRACT_JS = r"""
const clean = s => (s || '').replace(/\s+/g, ' ').trim();
const out = [];
document.querySelectorAll('div.vrwrap').forEach(e => {
  const a = e.querySelector('h3 a');
  if (!a) return;
  const title = clean(a.innerText);
  if (!title) return;
  const sumEl = e.querySelector('.space-txt, [class*=card_normal_result__summary], .text-layout div');
  const cite = e.querySelector('.citeLinkClass, cite');
  const spans = cite ? [...cite.querySelectorAll('span')].map(s => clean(s.innerText)).filter(Boolean) : [];
  let source = '', date = '';
  if (spans.length) {
    source = spans[0];
    const last = spans[spans.length - 1];
    if (spans.length > 1 && /^\d{4}[-年]/.test(last)) date = last;
  }
  const hidden = e.querySelector('.r-sech[data-url]');
  const real = hidden && hidden.getAttribute('data-url');
  out.push({title: title, snippet: clean(sumEl && sumEl.innerText), date: date, source: source,
            url: real || a.href});
});
return out;
"""


def sogou_goto_search(driver, query, timeout=20):
    """Load one Sogou results page and return its settled state ('results:N', 'noresults', 'blocked', or None)."""
    goto(driver, SOGOU_BASE + quote_plus(query), timeout=timeout)
    state, _ = wait_value(lambda: driver.execute_script("return (%s)" % _SOGOU_STATE_JS),
                          timeout=timeout,
                          tick=0.5,
                          stable_ticks=2)
    print("SEARCH:", driver.title, "|", state or "unsettled")
    return state


def sogou_read_results(driver):
    """The organic cards on the current Sogou SERP as [{title, snippet, date, source, url}].

    A hidden sibling's data-url beats the www.sogou.com/link redirect; cite spans yield source and a
    date-shaped last span as date.
    """
    # The card's cite row lists source, display url and sometimes date as spans, so only a date-shaped last
    # span becomes date.
    rows = driver.execute_script(SOGOU_EXTRACT_JS) or []
    return [r for r in rows if r["title"] and (r["url"] or "").startswith("http")]


def sogou_search(driver, query, tries=3):
    """Run query on Sogou and return [{title, snippet, date, source, url}], retrying incomplete pages.

    A captcha page returns [] with BLOCKED and is not retried; a no-results page returns [] immediately.
    """
    rows = []
    for attempt in range(tries):
        state = sogou_goto_search(driver, query)
        rows = sogou_read_results(driver)
        if rows:
            return rows
        if state == "blocked":
            print("BLOCKED: Sogou served a captcha (url=%s)" % driver.current_url)
            return []
        if state == "noresults":
            print("NO RESULTS: the page reports no matches (url=%s)" % driver.current_url)
            return []
        print("NO RESULTS attempt %d (url=%s)" % (attempt + 1, driver.current_url))
        time.sleep(3)
    return rows


def sogou_print_results(rows, n=10):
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
