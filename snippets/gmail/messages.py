"""Read a Gmail search result and open one conversation."""

import re
import time
from urllib.parse import quote

exec(open("snippets/common/navigate.py").read())

GMAIL_SEARCH_BASE = "https://mail.google.com/mail/u/%s/"

_GMAIL_ROWS_JS = """
const out = [];
document.querySelectorAll('tr.zA').forEach((tr, i) => {
  if (tr.getBoundingClientRect().height === 0) return;  // the previous list stays in the DOM, hidden
  const subject = (tr.querySelector('.y6 span') || {}).innerText || '';
  if (!subject.trim()) return;
  const sender = (tr.querySelector('.yX.xY .yW span, .bog') || {}).innerText || '';
  out.push({index: i, sender: sender.trim(), subject: subject.trim(),
            snippet: ((tr.querySelector('.y2') || {}).innerText || '').trim()});
});
return out;
"""

_GMAIL_SEARCH_STATE_JS = """
(() => {
  if ([...document.querySelectorAll('tr.zA')].some(t => t.getBoundingClientRect().height > 0)) return 'results';
  if (/No (?:messages|conversations) matched your search/.test(document.body.innerText || '')) return 'noresults';
  return null;
})()
"""


def _gmail_account(driver):
    match = re.search(r"/mail/u/(\d+)/", driver.current_url or "")
    return match.group(1) if match else "0"


def gmail_search(driver, query, timeout=25):
    """Rows of a Gmail search as {index, sender, subject, snippet}; index counts every tr.zA on the page.

    Runs in the account of the tab the session is on; returns [] when nothing matched.
    """
    # Gmail keeps the list it navigated away from in the DOM at zero height; a bare tr.zA query answers
    # with the inbox while the search result is one row among many. Rows are filtered by their rect here,
    # and the index stays a position in driver.find_elements("tr.zA") for gmail_open(). A hardcoded /u/0/
    # can read the wrong account's copy of a mail.
    goto(driver, GMAIL_SEARCH_BASE % _gmail_account(driver) + "#search/" + quote(query))
    state, _ = wait_value(lambda: driver.execute_script(_GMAIL_SEARCH_STATE_JS), timeout=timeout, tick=0.5)
    if state == "noresults":
        return []
    # The result set can be swapped in after the first rows appear; read it once it has stopped changing.
    rows, _ = wait_value(lambda: driver.execute_script(_GMAIL_ROWS_JS), timeout=3, tick=1.0, stable_ticks=2)
    return rows or []


def gmail_open(driver, index=None, subject_contains=None, timeout=25):
    """Body text of the newest message in the opened conversation; pick the row by index or by subject.

    Clicks the row through JS because WebDriver's click throws ElementNotInteractable on Gmail's rows.
    """
    rows = driver.execute_script(_GMAIL_ROWS_JS)
    pick = next((r for r in rows if subject_contains and subject_contains in r["subject"]), None)
    if pick is None and index is not None:
        pick = next((r for r in rows if r["index"] == index), None)
    if pick is None and rows:
        pick = rows[0]
    if pick is None:
        raise RuntimeError("gmail_open: no rows on the page; run gmail_search() first")
    trs = driver.find_elements("css selector", "tr.zA")
    driver.execute_script("arguments[0].click()", trs[pick["index"]])
    # The conversation opens as #<search>/<thread id>, the receipt that the right one opened.
    wait_js(driver, "document.querySelectorAll('div.a3s').length>0", timeout=timeout)
    time.sleep(1)
    bodies = driver.find_elements("css selector", "div.a3s")
    print("GMAIL_OPEN: %s | %s | %s" % (pick["subject"][:60], driver.current_url[-40:], len(bodies)))
    return bodies[-1].text if bodies else ""
