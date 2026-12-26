"""Read petition submissions from the DOM or the page's own JSON endpoint."""

exec(open("snippets/common/navigate.py").read())
exec(open("snippets/common/fetch.py").read())

OPENINTELLIGENCE_PETITION_URL = "https://openintelligence.foundation/protect-open-models/"

_OPENINTELLIGENCE_ROWS_JS = r"""
const items = [...document.querySelectorAll('.petitioner-submissions .submissions__item:not(.submissions__item--heading)')];
return items.map(it => {
  const out = {featured: it.classList.contains('submissions__item--featured')};
  for (const div of it.querySelectorAll('.submissions__item__inner')) {
    const strong = div.querySelector('strong');
    if (!strong) continue;
    out[strong.textContent.replace(':','').trim()] = div.textContent.replace(strong.textContent,'').trim();
  }
  return out;
});
"""

_OPENINTELLIGENCE_PAGE_URL_JS = r"""
const base = window.petitionerSubmissionSettings && window.petitionerSubmissionSettings.actionPath;
if (!base) return '';
const url = new URL(base, location.origin);
url.searchParams.set('form_id', String(arguments[0]));
url.searchParams.set('per_page', String(arguments[1]));
url.searchParams.set('page', String(arguments[2]));
url.searchParams.set('fields', arguments[3]);
return url.toString();
"""


def _openintelligence_rows(driver):
    return driver.execute_script(_OPENINTELLIGENCE_ROWS_JS) or []


def _openintelligence_active(driver):
    try:
        return driver.find_element("css selector", ".ptr-pagination__item.active").text.strip()
    except Exception:
        return ""


def openintelligence_read_page(driver):
    """Rows on the current petition DOM page as dicts keyed by their field labels.

    Heading rows are skipped and `featured` marks the highlighted card.
    """
    # Keys are the page's own labels, usually Name, Job Title/Position and Affiliation.
    return _openintelligence_rows(driver)


def openintelligence_read_submissions(driver, url=OPENINTELLIGENCE_PETITION_URL, max_pages=30, timeout=20):
    """All rows across the petition's DOM pages as dicts, each carrying a `page` key."""
    # Rows swap client-side, so each next click waits for the active page number to move and the first row
    # to change. Stops at max_pages or when the next page never activates.
    goto(driver, url, timeout=timeout)
    _, ready = wait_value(lambda: _openintelligence_rows(driver), timeout=timeout)
    if not ready:
        print("PETITION: no submission rows on %s" % driver.current_url)
        return []
    if _openintelligence_active(driver) != "1":
        btn = driver.find_element("css selector", '.ptr-pagination__item[data-page="1"]')
        driver.execute_script("arguments[0].click();", btn)
        wait_value(lambda: _openintelligence_active(driver) == "1" and _openintelligence_rows(driver), timeout=timeout)
    rows = []
    page = 1
    for page in range(1, max_pages + 1):
        current = _openintelligence_rows(driver)
        for row in current:
            item = dict(row)
            item['page'] = page
            rows.append(item)
        if page == max_pages:
            break
        first = current[0].get('Name', '') if current else ''
        try:
            btn = driver.find_element("css selector", ".ptr-pagination__item--next")
            driver.execute_script("arguments[0].click();", btn)
        except Exception:
            break

        def changed():
            rs = _openintelligence_rows(driver)
            return bool(rs) and _openintelligence_active(driver) == str(page + 1) and rs[0].get('Name', '') != first

        _, settled = wait_value(changed, timeout=timeout, tick=0.4)
        if not settled:
            print("PETITION: stopped at page", page, "active", _openintelligence_active(driver))
            break
    print("PETITION: %d rows across %d page(s)" % (len(rows), page))
    return rows


def openintelligence_fetch_submissions(driver,
                                       form_id=41,
                                       per_page=184,
                                       fields='name,role,affiliation',
                                       max_pages=30,
                                       timeout=60):
    """All petition submissions from the site's JSON endpoint as dicts carrying a `page` key.

    Requires the tab on the petition page; stops at `total`, an empty page, or max_pages; raises
    RuntimeError on failure.
    """
    rows = []
    total = None
    for page in range(1, max_pages + 1):
        url = driver.execute_script(_OPENINTELLIGENCE_PAGE_URL_JS, form_id, per_page, page, fields)
        if not url:
            raise RuntimeError("openintelligence_fetch_submissions: open a petition page first")
        reply = fetch_json(driver, url, timeout=timeout)
        if not reply.get('success'):
            raise RuntimeError("openintelligence_fetch_submissions: page %d failed: %r" % (page, reply))
        data = reply.get('data') or {}
        total = data.get('total', total)
        subs = data.get('submissions') or []
        if not subs:
            break
        rows.extend(dict(s, page=page) for s in subs)
        if total is not None and len(rows) >= int(total):
            break
    print("PETITIONS: %d/%s submissions" % (len(rows), total if total is not None else '?'))
    return rows
