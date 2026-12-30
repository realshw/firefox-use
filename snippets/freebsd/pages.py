"""Read FreeBSD's releases, release notes, quarterly status reports and manual pages."""

import os
import re
import tempfile
from urllib.parse import urlencode

exec(open("snippets/common/page_sections.py").read())
exec(open("snippets/common/navigate.py").read())

FREEBSD_RELEASES_URL = "https://www.freebsd.org/releases/"
_FREEBSD_TIER = re.compile(r"(Production|Legacy|Upcoming) Release:\s*([\d.]+)")
_FREEBSD_DATED = re.compile(r"Release (\d+\.\d+) \(([^)]+)\)")
FREEBSD_MAN_BASE = "https://man.freebsd.org/cgi/man.cgi"


def freebsd_man_url(name, section=5, format="html"):
    """Build a FreeBSD man.cgi URL for manual page name in section; the query key is 'sektion'."""
    # man.cgi spells the section parameter 'sektion', not 'section'; format=html returns the full text page.
    return FREEBSD_MAN_BASE + "?" + urlencode({"query": name, "sektion": section, "format": format})


def freebsd_read_man(driver, name, section=5, timeout=30):
    """Load FreeBSD manual page name(section) and return its page text.

    Raises RuntimeError when the page does not load.
    """
    # man.cgi renders one long HTML document whose manual content is plain body text; read it with
    # page_text. The URL uses sektion, not section.
    url = freebsd_man_url(name, section)
    if not goto(driver, url, timeout=timeout):
        raise RuntimeError("freebsd_read_man: page did not load at " + driver.current_url)
    text = page_text(driver)
    print("MAN: %s(%s) -> %d chars" % (name, section, len(text)))
    return text


def freebsd_open_releases(driver, timeout=30):
    """Load the releases page and wait for the tier summary to render."""
    goto(driver, FREEBSD_RELEASES_URL)
    wait_js(driver, "!!document.body.innerText.match(/Production Release:\\s*[\\d.]+/)", timeout)
    t = driver.execute_script("return document.body.innerText")
    print("RELEASES:", re.search(r"Production Release:\s*([\d.]+)", t).group(1), "is the production release")
    return t


def freebsd_list_releases(driver):
    """{production: [...], legacy: [...], upcoming: [...], dated: [(version, date)]}

    Parses the page's own tier lines and release-with-date lines, not the markup.
    """
    # The page states its own tiers ("Production Release: <v>", ...) and then lists every release with a
    # date.
    t = driver.execute_script("return document.body.innerText")
    out = {'production': [], 'legacy': [], 'upcoming': []}
    for tier, ver in _FREEBSD_TIER.findall(t):
        out[tier.lower()].append(ver)
    out['dated'] = _FREEBSD_DATED.findall(t)
    for k in ('production', 'legacy', 'upcoming'):
        print("%-11s %s" % (k + ":", " ".join(out[k]) or "-"))
    for ver, date in out['dated'][:6]:
        print("  %-6s %s" % (ver, date))
    return out


def freebsd_read_latest_release(driver):
    """The current production version, as a string."""
    # This is what the folder's urls need; the release url takes the version with an R suffix, not a
    # three-part version.
    t = freebsd_open_releases(driver)
    return re.search(r"Production Release:\s*([\d.]+)", t).group(1)


def freebsd_open_relnotes(driver, version='15.1', timeout=30, cache=True):
    """Load one release's notes; return the page text (cached to <tempdir>/relnotes_<v>.txt).

    Returns '' when the page is a 404.
    """
    # One giant page with a TOC that repeats every heading; read it with common/page_sections.py
    # (outline(driver) then section(driver)), never a text search. The url keeps its "R"
    # (/releases/<v>R/relnotes/; a three-part version is a 404), and relnotes get edited after release;
    # check the last-modified date.
    v = version.strip().rstrip("Rr")
    url = "https://www.freebsd.org/releases/" + v + "R/relnotes/"
    goto(driver, url)
    wait_js(driver, "document.querySelectorAll('h2').length > 3", timeout)
    if driver.execute_script("return document.title").startswith("404"):
        print("NO_RELNOTES:", v, "| check the version; the url needs the R suffix")
        return ''
    print("RELNOTES:", v, "|", driver.title.replace("\n", " ")[:70])
    return page_text(driver, os.path.join(tempfile.gettempdir(), 'relnotes_' + v + '.txt') if cache else None)


FREEBSD_BASE = "https://www.freebsd.org/status/"
_FREEBSD_SLUG = re.compile(r"report-\d{4}-\d{2}-\d{4}-\d{2}")
_FREEBSD_QUARTERS = None


def freebsd_list_quarters(driver, force=False):
    """Published report slugs, newest first; navigates the tab to /status/ (cached after the first call).

    force=True rescans the page.
    """
    # Traps: the links are relative slugs shaped report-YYYY-MM-YYYY-MM/ (start + end month), and the newest
    # quarter is often announced but unpublished.
    global _FREEBSD_QUARTERS
    if _FREEBSD_QUARTERS is not None and not force:
        return _FREEBSD_QUARTERS
    goto(driver, FREEBSD_BASE)
    wait_js(driver, "document.body.innerText.length > 1500", 30)
    hrefs = driver.execute_script("return [...document.querySelectorAll('a')].map(a => a.getAttribute('href') || '')")
    slugs = []
    for h in hrefs:
        m = _FREEBSD_SLUG.search(h or '')
        if m and m.group(0) not in slugs:
            slugs.append(m.group(0))
    for s in slugs[:6]:
        print(s)
    print("REPORTS", len(slugs))
    _FREEBSD_QUARTERS = slugs
    return slugs


def freebsd_open_status(driver, report=None, timeout=30, cache=True):
    """Load one quarterly report (slug or None = newest) and return the page text."""
    # Read it with the same outline(driver) / section(driver) pair as everywhere else.
    slug = report or (freebsd_list_quarters(driver) or [''])[0]
    if not slug:
        print("NO_REPORTS")
        return ''
    goto(driver, FREEBSD_BASE + slug + "/")
    wait_js(driver, "document.querySelectorAll('h2').length > 3", timeout)
    print("STATUS:", slug, "|", driver.title.replace("\n", " ")[:70])
    return page_text(driver, os.path.join(tempfile.gettempdir(), 'fbsd_status_' + slug + '.txt') if cache else None)
