"""List a page's links and find those whose text, title or href matches terms."""

_LINKS_JS = r"""
const out = [];
for (const a of document.querySelectorAll('a[href]')) {
  const href = a.href || '';
  if (!/^https?:/i.test(href)) continue;
  const text = (a.innerText || a.getAttribute('aria-label') || a.getAttribute('title') || '')
    .trim().replace(/\s+/g, ' ');
  const title = (a.getAttribute('title') || '').trim();
  if (!text && !title) continue;
  out.push({text: text || title, title: title, href: href});
}
return out;
"""


def links_list(driver):
    """Every anchor with an absolute http(s) href as [{text, title, href}].

    href is browser-resolved, so relative links arrive absolute; non-http schemes are skipped.
    """
    # The JS above falls back to aria-label or title for text and collapses whitespace.
    return driver.execute_script(_LINKS_JS) or []


def links_find(driver, terms, limit=30, show=True):
    """Print and return links whose text, title or href contains any term, case-insensitively.

    `terms` is one string or an iterable. At most `limit` print while every match returns; show=False prints
    nothing.
    """
    if isinstance(terms, str):
        terms = (terms, )
    needles = [str(term).lower() for term in terms]
    hits = [
        r for r in links_list(driver)
        if any(n in r['text'].lower() or n in r['title'].lower() or n in r['href'].lower() for n in needles)
    ]
    if show:
        for r in hits[:limit]:
            print("-", r['text'][:200], "->", r['href'][:300])
        print("LINKS", len(hits))
    return hits
