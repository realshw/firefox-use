"""Search Bing (国内版 and 国际版) and read the organic results."""

import time
from urllib.parse import quote_plus

exec(open("snippets/common/navigate.py").read())

BING_BASE = "https://cn.bing.com/search?q="
BING_EDITIONS = {"cn": 0, "int": 1}
BING_EDITION_ALIASES = {"intl": "int"}

_BING_COUNT_JS = "document.querySelectorAll('#b_results > li.b_algo').length"
# Count zero is falsy; waiting on it directly burns the timeout on a no-results SERP. b_no is Bing's
# explicit no-results row.
_BING_STATE_JS = """
(() => {
  const n = document.querySelectorAll('#b_results > li.b_algo').length;
  if (n) return 'results:' + n;
  if (document.querySelector('#b_results > li.b_no')) return 'noresults';
  return null;
})()
"""

# est_cn and est_en carry est_selected on the live edition; empty when the SERP has no switch (bot page).
_BING_EDITION_JS = ("(function(){const c=document.querySelector('#est_cn'),e=document.querySelector('#est_en');"
                    "if(!c||!e||!document.querySelector('#b_results'))return '';"
                    "return /est_selected/.test(e.className)?'int':"
                    "/est_selected/.test(c.className)?'cn':'';})()")

_BING_PAGE_JS = "(document.querySelector('.sb_pagS')||{}).textContent || ''"
_BING_READY_JS = "!!document.querySelector('#b_results')"

BING_EXTRACT_JS = r"""
const clean = s => (s || '').replace(/\s+/g, ' ').trim();
const DATE = new RegExp('^(?:\\d+\\s+(?:min|hour|day|week|month|year)s?\\s+ago'
  + '|[A-Z][a-z]{2}\\s+\\d{1,2},\\s+\\d{4}|\\d{4}年\\d{1,2}月\\d{1,2}日'
  + '|\\d{1,2}\\s*(?:分钟|小时|天|周|个月|年)前)$');
const out = [];
document.querySelectorAll('#b_results > li.b_algo').forEach(li => {
  const title = li.querySelector('h2 a');
  const body = li.querySelector('.b_caption p, p.b_lineclamp2, .b_algoSlug, .b_snippet');
  const site = li.querySelector('.tptt');
  const cite = li.querySelector('cite');
  let snippet = clean(body && body.textContent);
  let date = '';
  // Bing glues the date onto the snippet as "3 days ago · rest"; cut it off only when the head before
  // the separator parses as a date. A snippet of its own may hold " · " mid-sentence.
  const cut = snippet.indexOf(' · ');
  if (cut > 0 && DATE.test(snippet.slice(0, cut))) {
    date = snippet.slice(0, cut);
    snippet = snippet.slice(cut + 3).trim();
  }
  out.push({title: clean(title && title.textContent), snippet: snippet, date: date,
            site: clean(site && site.textContent), cite: clean(cite && cite.textContent),
            url: title ? title.href : null});
});
return out;
"""


def _bing_normalize_edition(edition):
    edition = BING_EDITION_ALIASES.get(edition, edition)
    if edition not in BING_EDITIONS:
        raise ValueError("edition is 'cn', 'int' or 'intl', not %r" % (edition, ))
    return edition


def _bing_build_url(query, edition, page):
    # The param goes on every request, not only for 国际版; a bare url keeps whatever the cookie already
    # says. Asking for 国内版 after a 国际版 call would otherwise come back 国际版 again.
    url = BING_BASE + quote_plus(query) + "&ensearch=%d" % BING_EDITIONS[edition]
    if page > 1:
        url += "&first=%d" % ((page - 1) * 10 + 1)
    return url


def _bing_set_edition(driver, edition):
    driver.add_cookie({
        "name": "ENSEARCH",
        "value": "BENVER=%d" % BING_EDITIONS[edition],
        "domain": ".bing.com",
        "path": "/"
    })


def bing_goto_search(driver, query, edition="cn", page=1, timeout=20):
    """Load one results page in edition ("cn", "int" or alias "intl"); report what Bing served.

    Returns the page marker, never the requested page number. Writes the ENSEARCH cookie and reloads once
    when the edition switch disagrees.
    """
    # The two editions share one endpoint: cn.bing.com serves 国内版 by default and 国际版 once the ENSEARCH
    # cookie is BENVER=1. The &ensearch=0/1 param writes that cookie, so it goes on every request; a bare
    # url keeps whichever edition the jar already holds. The edition switch says which one won; when it
    # disagrees, write the cookie and load once more. www.bing.com can answer with an empty shell; 国际版
    # is cn.bing.com + ensearch=1, not www.
    edition = _bing_normalize_edition(edition)
    # #b_results, not body text: the DOM is there before layout; a cold load can leave innerText empty
    # while the results are already readable.
    goto(driver, _bing_build_url(query, edition, page), timeout=timeout, ready=_BING_READY_JS)
    # Cards mount in batches and later pages hold fewer of them; trust the count only once it stops moving.
    state, _ = wait_value(lambda: driver.execute_script("return (%s)" % _BING_STATE_JS),
                          timeout=timeout,
                          tick=0.5,
                          stable_ticks=2)
    served = driver.execute_script("return %s;" % _BING_EDITION_JS)
    if served and served != edition:
        print("EDITION: asked for %s, page says %s; re-pinning the cookie" % (edition, served))
        _bing_set_edition(driver, edition)
        goto(driver, _bing_build_url(query, edition, page), timeout=timeout, ready=_BING_READY_JS)
        state, _ = wait_value(lambda: driver.execute_script("return (%s)" % _BING_STATE_JS),
                              timeout=timeout,
                              tick=0.5,
                              stable_ticks=2)
        served = driver.execute_script("return %s;" % _BING_EDITION_JS) or served
    # A jar that has been through Bing's redirect flow answers every first= with page 1 again.
    mark = driver.execute_script("return %s;" % _BING_PAGE_JS) or "?"
    print("SEARCH: %s | edition=%s | page=%s | %s" % (driver.title, served or "?", mark, state or "unsettled"))
    return mark


def bing_read_results(driver):
    """The organic cards on the current SERP as [{title, snippet, date, site, cite, url}].

    A leading date segment in a snippet is cut out only when it parses as a date; site and display url are
    separate.
    """
    rows = driver.execute_script(BING_EXTRACT_JS) or []
    return [r for r in rows if r["title"] and (r["url"] or "").startswith("http")]


def bing_search(driver, query, edition="cn", pages=1, tries=3):
    """Run query on 国内版 ("cn") or 国际版 ("int", alias "intl"); return pages 1..pages deduped by url.

    Paging is &first= with a fixed step, walked only while the served page marker moves.
    """
    rows = []
    for attempt in range(tries):
        mark = bing_goto_search(driver, query, edition)
        rows = bing_read_results(driver)
        if not rows:
            if driver.execute_script("return !!document.querySelector('#b_results > li.b_no')"):
                print("NO RESULTS: the page reports no matches (url=%s)" % driver.current_url)
                return []
            print("NO RESULTS attempt %d (url=%s)" % (attempt + 1, driver.current_url))
            time.sleep(3)
            continue
        last = pages
        if pages > 1 and mark not in ("", "?", "1"):
            # Paging is only worth walking while the marker moves; a page-1 answer to a bare request
            # means every first= will hand the same page back.
            print("PAGE: bing served page %s for page 1; paging skipped" % mark)
            last = 1
        for page in range(2, last + 1):
            served = bing_goto_search(driver, query, edition, page)
            if served != str(page) and served != "?":
                print("PAGE: asked for page %d, bing served page %s; stopping" % (page, served))
                break
            more = bing_read_results(driver)
            if not more:
                print("PAGE: page %d came back empty" % page)
                break
            rows.extend(more)
        seen, out = set(), []
        for r in rows:
            if r["url"] not in seen:
                seen.add(r["url"])
                out.append(r)
        return out
    return rows


def bing_print_results(rows, n=10):
    """Print title, date, site, snippet and url for the first n rows."""
    for i, r in enumerate(rows[:n], 1):
        print("%d. %s" % (i, r["title"]))
        meta = " / ".join(x for x in (r["date"], r["site"]) if x)
        if meta:
            print("   [%s]" % meta)
        if r["snippet"]:
            print("   %s" % r["snippet"])
        if r["url"]:
            print("   -> %s" % r["url"])
    print("SHOWN: %d of %d" % (min(n, len(rows)), len(rows)))


def bing_search_many(driver, queries, edition="cn", pages=1, n=8):
    """Search each query in order, print a header and its top n results, and return {query: rows}.

    A query with no results returns [] without stopping the rest; edition and pages apply to every query.
    """
    out = {}
    for query in queries:
        print("\n===", query)
        rows = bing_search(driver, query, edition=edition, pages=pages)
        bing_print_results(rows, n=n)
        out[query] = rows
    return out
